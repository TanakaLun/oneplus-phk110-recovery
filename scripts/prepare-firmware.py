#!/usr/bin/env python3
"""Verify and unpack user-supplied local full-OTA images. No downloads."""
import argparse
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile
from phk110lib import ROOT, LOCK, check_image, cpio_entries, decompress, run, vendor_ramdisks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--images", type=Path, help="directory with extracted, raw partition images")
    group.add_argument("--ota", type=Path, help="local full OTA ZIP; requires payload-dumper-go in PATH")
    parser.add_argument("--out", type=Path, default=ROOT / ".work/firmware")
    args = parser.parse_args()
    output = args.out.resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit("output directory must be empty; choose a new --out to preserve existing inputs")
    output.mkdir(parents=True, exist_ok=True)
    if args.ota:
        images = output / "images"
        images.mkdir()
        with tempfile.TemporaryDirectory(prefix="phk110-payload-", dir=output) as temporary:
            payload = Path(temporary) / "payload.bin"
            with zipfile.ZipFile(args.ota) as archive, archive.open("payload.bin") as source, payload.open("wb") as target:
                shutil.copyfileobj(source, target, 8 * 1024 * 1024)
            run(["payload-dumper-go", "-p", ",".join(LOCK["firmware_images"]), "-o", images, payload])
    else:
        images = args.images.resolve()
    # Verify every partition before unpacking any filesystem or executing the
    # extractor. A different full OTA is a porting task, not a build option.
    for name in LOCK["firmware_images"]:
        check_image(images / f"{name}.img", name)
        print(f"verified {name}", flush=True)
    shutil.copyfile(images / "recovery.img", output / "recovery.img")
    shutil.copyfile(images / "boot.img", output / "boot.img")
    files = output / "files"
    for name in ("vendor", "odm", "system", "system_ext"):
        destination = files / name
        destination.mkdir(parents=True)
        image = images / f"{name}.img"
        with image.open("rb") as stream:
            stream.seek(1024)
            magic = stream.read(58)
        if magic[:4] == struct.pack("<I", 0xE0F5E1E2):
            run(["fsck.erofs", f"--extract={destination}", image])
        elif magic[56:58] == b"\x53\xef":
            run(["debugfs", "-R", "rdump / .", image], cwd=destination)
        else:
            raise ValueError(f"{name}: expected raw EROFS or ext4, not a sparse image")
    # Only modules are needed from vendor_boot. Never recreate firmware
    # symlinks, special nodes, ownership or executable files on the host.
    for fragment in vendor_ramdisks(images / "vendor_boot.img"):
        for name, (mode, data) in cpio_entries(decompress(fragment)).items():
            if name.startswith("lib/modules/") and mode & 0o170000 == 0o100000:
                dest = files / "vendor_boot" / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    if not (files / "vendor_boot/lib/modules/modules.dep").is_file():
        raise ValueError("vendor_boot did not provide lib/modules/modules.dep")
    (output / "firmware-verified.json").write_text((ROOT / "sources.lock.json").read_text())
    print(f"Local firmware prepared in {output}")


if __name__ == "__main__":
    main()
