#!/usr/bin/env python3
"""Make a LOCAL temporary-boot image; does not invoke adb or fastboot."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from phk110lib import boot_parts, run, sha256

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--recovery", type=Path, required=True, help="locally built, kernel-free recovery.img")
parser.add_argument("--boot", type=Path, required=True, help="user-provided compatible boot.img supplying the kernel")
parser.add_argument("--mkbootimg", type=Path, required=True, help="path to pinned AOSP mkbootimg.py")
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
_, existing_kernel, ramdisk = boot_parts(args.recovery)
_, kernel, _ = boot_parts(args.boot)
if existing_kernel or not kernel or not ramdisk:
    raise ValueError("expected a kernel-free recovery and a nonempty boot kernel")
args.out.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix="phk110-boot-") as temporary:
    directory = Path(temporary)
    (directory / "kernel").write_bytes(kernel)
    (directory / "ramdisk").write_bytes(ramdisk)
    run([sys.executable, args.mkbootimg, "--kernel", directory / "kernel",
         "--ramdisk", directory / "ramdisk", "--header_version", "4",
         "--os_version", "12.0.0", "--os_patch_level", "2026-08-01", "--output", args.out])
report = {"image": args.out.name, "sha256": sha256(args.out),
          "boot_input_sha256": sha256(args.boot), "kernel_bytes": len(kernel),
          "ramdisk_bytes": len(ramdisk), "partition_writes": False,
          "note": "Temporary boot image; user must supply and validate a compatible kernel."}
args.out.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
