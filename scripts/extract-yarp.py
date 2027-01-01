#!/usr/bin/env python3
"""Populate the recovery overlay from the locally supplied PHK110 firmware.

Run from any directory. No network downloads or connected-device writes.
"""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess
import tempfile
import zipfile

import argparse
import os
import shutil
from phk110lib import ROOT, boot_parts, check_image, recovery_entries

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--firmware', type=Path, default=ROOT / '.work/firmware')
parser.add_argument('--device', type=Path, required=True, help='generated device/oneplus/udon directory')
parser.add_argument('--kernel-boot', type=Path, help='optional user-supplied boot image for kernel input')
args = parser.parse_args()
DEVICE = args.device.resolve()
FIRMWARE = args.firmware.resolve()
OVERLAY = DEVICE / 'recovery/root'
readelf = shutil.which('llvm-readelf') or shutil.which('readelf')
ndk = os.environ.get('ANDROID_NDK_HOME') or os.environ.get('ANDROID_NDK_ROOT')
if ndk:
    readelf = str(Path(ndk) / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf')
if not readelf:
    raise SystemExit('install binutils or set ANDROID_NDK_HOME')
READELF = Path(readelf)
check_image(FIRMWARE / 'recovery.img', 'recovery')
recovery = recovery_entries(FIRMWARE / 'recovery.img')
records = {}
vndk_dir = FIRMWARE / '.cache/vndk32'
vndk_dir.parent.mkdir(parents=True, exist_ok=True)
if not (vndk_dir / "lib64").is_dir():
    payload = vndk_dir.parent / "vndk32.img"
    with zipfile.ZipFile(FIRMWARE / "files/system_ext/apex/com.android.vndk.v32.apex") as z:
        payload.write_bytes(z.read("apex_payload.img"))
    subprocess.run(["fsck.erofs",
                    "--extract=" + str(vndk_dir), str(payload)], check=True)


def install(name, content, source, executable=False):
    dest = OVERLAY / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    dest.chmod(0o755 if executable else 0o644)
    records[name] = {"source": source, "sha256": hashlib.sha256(content).hexdigest()}


def needed(content):
    with tempfile.NamedTemporaryFile() as f:
        f.write(content)
        f.flush()
        text = subprocess.check_output([str(READELF), "-d", f.name], text=True)
    return re.findall(r"\(NEEDED\).*?\[(.*?)\]", text)


def library(name):
    # Keep vendor ABI libraries private to the stock HAL processes. Never
    # overwrite TWRP's own system libraries with the OEM versions.
    # Recovery's networking libraries are dlopened by the vendor security
    # stack and use the current libc++ ABI. It also supports the older HALs.
    if name == "libc++.so":
        source = FIRMWARE / "files/system/system/lib64" / name
        return source.read_bytes(), str(source.relative_to(FIRMWARE))
    vendor = FIRMWARE / "files/vendor/lib64" / name
    if vendor.is_file():
        return vendor.read_bytes(), str(vendor.relative_to(FIRMWARE))
    if name in {"libbinder.so", "libbinder_ndk.so"}:
        entry = "system/lib64/" + name
        return recovery[entry][1], "recovery.img:" + entry
    vndk = vndk_dir / "lib64" / name
    if vndk.is_file():
        return vndk.read_bytes(), "com.android.vndk.v32.apex:lib64/" + name
    entry = "system/lib64/" + name
    if entry in recovery:
        return recovery[entry][1], "recovery.img:" + entry
    for base in ("system/lib64", "system/system/lib64", "system_ext/lib64"):
        path = FIRMWARE / "files" / base / name
        if path.is_file():
            return path.read_bytes(), str(path.relative_to(FIRMWARE))
    raise FileNotFoundError(name)


queue = []
# These listeners are loaded with dlopen rather than DT_NEEDED.
queue += [name for name in (
    "libspl.so", "libssd.so", "libdrmfs.so", "libdrmtime.so", "libsecureui.so",
    "libops.so", "librpmb.so", "libGPreqcancel.so", "libqisl.so",
) if (FIRMWARE / "files/vendor/lib64" / name).is_file()]
for binary in (
    "bin/qseecomd", "bin/ssgtzd",
    "bin/hw/android.hardware.security.keymint-service-qti",
    "bin/hw/android.hardware.gatekeeper@1.0-service-qti",
):
    source = FIRMWARE / "files/vendor" / binary
    content = source.read_bytes()
    install("vendor/" + binary, content, str(source.relative_to(FIRMWARE)), True)
    queue += needed(content)

# Gatekeeper's HIDL service loads its implementation from the hw namespace via
# dlopen; it is not listed in the service ELF's DT_NEEDED entries.
for source in sorted((FIRMWARE / "files/vendor/lib64/hw").glob("*gatekeeper*.so")):
    install("vendor/lib64/hw/" + source.name, source.read_bytes(),
            str(source.relative_to(FIRMWARE)))
    queue += needed(source.read_bytes())

content = recovery["system/bin/touchDaemon"][1]
install("vendor/bin/touchDaemon", content, "recovery.img:system/bin/touchDaemon", True)
queue += needed(content)

# touchDaemon loads the device plugin dynamically from the stock ODM layout.
touch_dir = FIRMWARE / "files/odm/firmware/tp/22803"
for source in sorted(touch_dir.iterdir()):
    if source.is_file():
        content = source.read_bytes()
        install("odm/firmware/tp/22803/" + source.name, content,
                str(source.relative_to(FIRMWARE)))
        if source.suffix == ".so":
            queue += needed(content)
seen = {"libc.so", "libm.so", "libdl.so"}
while queue:
    name = queue.pop(0)
    if name in seen:
        continue
    seen.add(name)
    content, source = library(name)
    install("vendor/lib64/" + name, content, source)
    queue += needed(content)

# The stock uevent rules contain device ownership for qseecom, ION and touch.
install("vendor/etc/ueventd.rc", (FIRMWARE / "files/vendor/etc/ueventd.rc").read_bytes(),
        "files/vendor/etc/ueventd.rc")

# Bundle the known touch/project modules and their dependency closure as a
# fallback for recovery kernels that do not merge vendor_boot's ramdisk.
module_root = FIRMWARE / "files/vendor_boot/lib/modules"
deps = {}
for line in (module_root / "modules.dep").read_text().splitlines():
    name, _, requirements = line.partition(":")
    deps[Path(name).name] = [Path(n).name for n in requirements.split()]
pending = ["simcardnum.ko", "buildvariant.ko", "smem.ko", "oplusboot.ko", "oplus_project.ko",
           "device_info.ko", "oplus_bsp_fw_update.ko", "oplus_bsp_tp_custom.ko",
           "oplus_bsp_tp_notify.ko", "panel_event_notifier.ko", "olc.ko", "synaptics_tcm2.ko"]
selected = set()
while pending:
    name = pending.pop()
    if name in selected:
        continue
    selected.add(name)
    pending += deps.get(name, [])
    install("vendor/lib/modules/1.1/" + name, (module_root / name).read_bytes(),
            "files/vendor_boot/lib/modules/" + name)
for name in ("modules.alias", "modules.softdep"):
    install("vendor/lib/modules/1.1/" + name, (module_root / name).read_bytes(),
            "files/vendor_boot/lib/modules/" + name)
install("vendor/lib/modules/1.1/modules.dep",
        "".join(n + ": " + " ".join(deps.get(n, [])) + "\n" for n in sorted(selected)).encode(),
        "generated from files/vendor_boot/lib/modules/modules.dep")

(DEVICE / "proprietary-files.json").write_text(json.dumps(records, indent=2) + "\n")
print(f"Extracted {len(records)} files ({sum((OVERLAY / n).stat().st_size for n in records) / 1048576:.1f} MiB)")

# The kernel is a local build prerequisite, excluded from recovery.img. Never
# distribute it with this repository. A temporary boot uses an explicit boot.
kernel = boot_parts(args.kernel_boot or FIRMWARE / 'boot.img')[1]
if not kernel:
    raise ValueError('kernel input is empty')
(DEVICE / 'prebuilt').mkdir(exist_ok=True)
(DEVICE / 'prebuilt/kernel').write_bytes(kernel)
expected = json.loads((ROOT / 'devices/yarp/expected-proprietary-files.json').read_text())
if records.keys() != expected.keys():
    raise ValueError('blob list changed; use the pinned firmware')
for name, record in records.items():
    if record['sha256'] != expected[name]['sha256']:
        raise ValueError('blob hash mismatch: ' + name)
print('Every extracted payload matches the accepted firmware manifest.')
