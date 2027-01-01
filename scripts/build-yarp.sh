#!/usr/bin/env bash
set -euo pipefail
port_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source_dir="${YARP_SOURCE:-$port_root/.work/yarp}"
firmware="${FIRMWARE_DIR:-$port_root/.work/firmware}"
output="${OUTPUT_DIR:-$port_root/out/yarp}"
prepare_args=(yarp --source "$source_dir" --firmware "$firmware")
if [[ -n "${KERNEL_BOOT:-}" ]]; then prepare_args+=(--kernel-boot "$KERNEL_BOOT"); fi
python3 "$port_root/scripts/prepare-source.py" "${prepare_args[@]}"
mkdir -p -- "$output"
output="$(realpath -- "$output")"
source_dir="$(realpath -- "$source_dir")"
cd -- "$source_dir"
export ALLOW_MISSING_DEPENDENCIES=true
export SOONG_GOMEMLIMIT="${SOONG_GOMEMLIMIT:-10GiB}"
export GOMAXPROCS="${GOMAXPROCS:-8}"
# AOSP environment scripts reference unset shell variables.
set +u
source build/envsetup.sh
lunch twrp_udon
mka -j"${JOBS:-8}" recoveryimage
set -u
cp out/target/product/udon/recovery.img "$output/yarp-phk110-recovery.img"
python3 "$port_root/scripts/verify-image.py" yarp --image "$output/yarp-phk110-recovery.img" \
    --source "$source_dir" --out "$output/verification.json"
python3 "$port_root/scripts/checksums.py" "$output"
