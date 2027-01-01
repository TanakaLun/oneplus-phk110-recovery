#!/usr/bin/env python3
"""Verify a local recovery image against its source and local firmware inputs."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
from phk110lib import ROOT, boot_parts, check_image, recovery_entries, sha256


def avb(data):
    if data[-64:-60] != b"AVBf":
        raise ValueError("missing AVB footer")
    original, offset, size = struct.unpack_from(">3Q", data, len(data) - 52)
    metadata = data[offset:offset + size]
    if metadata[:4] != b"AVB0" or struct.unpack_from(">I", metadata, 28)[0] != 0:
        raise ValueError("expected AVB hash footer without signing key")
    rollback = struct.unpack_from(">Q", metadata, 112)[0]
    if rollback != 1:
        raise ValueError("unexpected rollback index")
    start = 256 + struct.unpack_from(">Q", metadata, 12)[0] + struct.unpack_from(">Q", metadata, 96)[0]
    descriptor = metadata[start:]
    if struct.unpack_from(">Q", descriptor)[0] != 2 or struct.unpack_from(">Q", descriptor, 16)[0] != original:
        raise ValueError("invalid AVB hash descriptor")
    if descriptor[24:56].rstrip(b"\0") != b"sha256":
        raise ValueError("unexpected AVB hash algorithm")
    n, s, d = struct.unpack_from(">3I", descriptor, 56)
    if descriptor[132:132 + n] != b"recovery":
        raise ValueError("wrong AVB partition name")
    salt = descriptor[132 + n:132 + n + s]
    digest = descriptor[132 + n + s:132 + n + s + d]
    if hashlib.sha256(salt + data[:original]).digest() != digest:
        raise ValueError("AVB hash does not match image contents")
    return rollback


def verify_yarp(entries, source):
    product = source / "out/target/product/udon"
    device = source / "device/oneplus/udon"
    manifest = json.loads((ROOT / "devices/yarp/expected-proprietary-files.json").read_text())
    generated = {f"vendor/lib/modules/1.1/{n}" for n in ("modules.alias", "modules.dep", "modules.softdep")}
    for name, record in manifest.items():
        if name not in generated and hashlib.sha256(entries[name][1]).hexdigest() != record["sha256"]:
            raise ValueError(f"payload hash mismatch: {name}")
    for name in ("system/bin/recovery", "system/etc/vintf/manifest.xml", "system/etc/vintf/manifest/udon.xml",
                 "vendor/etc/vintf/manifest.xml", "init.recovery.udon.rc", "init.recovery.usb.rc"):
        if not entries[name][1]:
            raise ValueError(f"missing recovery component: {name}")
    hook = "system/bin/postscreenunblank.sh"
    if not entries[hook][0] & 0o111 or entries[hook][1] != (device / "recovery/root" / hook).read_bytes():
        raise ValueError("wake hook content or executable mode is wrong")
    minui = "system/lib64/libtwrpminui.so"
    if entries[minui][1] != (product / minui).read_bytes():
        raise ValueError("stale minui in ramdisk: check the relink_libraries patch")
    if b"Unable to stop/erase force-feedback effect" not in entries[minui][1]:
        raise ValueError("haptics cleanup is missing from minui")
    # depmod may reorder its output. Regenerate from the same modules and
    # compare dependency sets rather than byte order.
    with tempfile.TemporaryDirectory(prefix="phk110-depmod-") as temporary:
        base = Path(temporary)
        modules = base / "lib/modules/1.1"
        modules.mkdir(parents=True)
        for name, (_, content) in entries.items():
            if name.startswith("vendor/lib/modules/1.1/") and name.endswith(".ko"):
                (modules / Path(name).name).write_bytes(content)
        subprocess.run([str(source / "out/host/linux-x86/bin/depmod"), "-b", str(base), "1.1"],
                       check=True, capture_output=True)
        def semantics(text, name):
            lines = [s.strip() for s in text.splitlines() if s.strip() and not s.startswith("#")]
            if name.endswith("modules.dep"):
                return {k: frozenset(v.split()) for k, v in (s.split(":", 1) for s in lines)}
            return set(lines)
        for name in generated:
            if semantics(entries[name][1].decode(), name) != semantics((modules / Path(name).name).read_text(), name):
                raise ValueError(f"module metadata mismatch: {name}")
    fstab = entries["system/etc/recovery.fstab"][1]
    if b"wrappedkey_v0" not in fstab or b"/abootbak" in fstab:
        raise ValueError("wrong device fstab")
    return {"local_payload_hashes_verified": True, "module_metadata_verified": True,
            "current_minui_verified": True, "wake_hook_verified": True}


def verify_skyward(entries, source, stock, output):
    check_image(stock, "recovery")
    before = recovery_entries(stock)
    if not before.keys() <= entries.keys():
        raise ValueError("stock ramdisk entries were removed")
    changed = {name for name in before if entries[name] != before[name]}
    if changed != {"prop.default", "sepolicy", "system/bin/recovery", "system/bin/unzip"}:
        raise ValueError(f"unexpected stock ramdisk changes: {changed}")
    required = {
        "system/bin/recovery": source / "target/android/aarch64-linux-android/release/skyward",
        "system/lib64/libicu.so": source / "target/android/aarch64-linux-android/release/libicu.so",
        "skyward/system-init": source / "target/system-init/aarch64-linux-android/release/skyward-system-init",
        "skyward/device.toml": ROOT / "devices/skyward/udon.toml",
        "sepolicy": output / "sepolicy.bin",
    }
    # The package's binary target is named system-init upstream.
    if not required["skyward/system-init"].is_file():
        required["skyward/system-init"] = source / "target/system-init/aarch64-linux-android/release/system-init"
    for name, path in required.items():
        if entries[name][1] != path.read_bytes():
            raise ValueError(f"packed file differs from build input: {name}")
    if b"ro.skyward.binder_header=SYST" not in entries["prop.default"][1].splitlines():
        raise ValueError("missing PHK110 Binder header property")
    diff = list(difflib.unified_diff((output / "sepolicy-before.conf").read_text().splitlines(True),
                                   (output / "sepolicy-after.conf").read_text().splitlines(True)))
    added = [s.strip() for s in diff if s.startswith("+") and not s.startswith("+++")]
    removed = [s for s in diff if s.startswith("-") and not s.startswith("---")]
    if added != ["+allow kernel recovery:fd { use };"] or removed:
        raise ValueError("unexpected SELinux policy difference")
    return {"stock_entries_preserved": True, "built_inputs_verified": True, "single_policy_permission_verified": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("skyward", "yarp"))
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stock", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data, kernel, _ = boot_parts(args.image)
    if len(data) != 104857600 or kernel or struct.unpack_from("<I", data, 40)[0] != 4:
        raise ValueError("expected 100 MiB, header-v4, kernel-free recovery image")
    entries = recovery_entries(args.image)
    report = {"target": args.target, "image": args.image.name, "bytes": len(data),
              "sha256": sha256(args.image), "avb_rollback_index": avb(data), "avb_hash_verified": True,
              "hardware_tested_by_this_script": False, "partition_writes": False}
    if args.target == "yarp":
        report.update(verify_yarp(entries, args.source.resolve()))
    else:
        if not args.stock:
            parser.error("Skyward verification requires --stock")
        report.update(verify_skyward(entries, args.source.resolve(), args.stock, args.image.resolve().parent))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
