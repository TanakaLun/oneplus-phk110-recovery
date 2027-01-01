#!/usr/bin/env bash
set -euo pipefail
port_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source_dir="${SKYWARD_SOURCE:-$port_root/.work/skyward}"
stock="${STOCK_RECOVERY:-$port_root/.work/firmware/recovery.img}"
output="${OUTPUT_DIR:-$port_root/out/skyward}"
python3 "$port_root/scripts/prepare-source.py" skyward --source "$source_dir"
python3 - "$port_root" "$stock" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + '/scripts')
from phk110lib import check_image
check_image(sys.argv[2], 'recovery')
PY
mkdir -p -- "$output"
output="$(realpath -- "$output")"
stock="$(realpath -- "$stock")"
cd -- "$source_dir"
cargo ndk -t arm64-v8a --platform 30 build --locked --release \
    -p skyward -p skyward-icu --target-dir target/android
RUSTFLAGS="-C target-feature=+crt-static" cargo ndk -t arm64-v8a --platform 30 \
    build --locked --release -p skyward-system-init --target-dir target/system-init
cargo build --locked --release -p skyward-pack
if [[ -n "${LIBSEPOL_PREFIX:-}" ]]; then
    "${CC:-cc}" -O2 -Wall -Wextra -Werror -I"$LIBSEPOL_PREFIX/include" \
        "$port_root/scripts/phk110-sepolicy.c" "$LIBSEPOL_PREFIX/lib/x86_64-linux-gnu/libsepol.a" \
        -o "$output/phk110-sepolicy"
else
    "${CC:-cc}" -O2 -Wall -Wextra -Werror "$port_root/scripts/phk110-sepolicy.c" \
        -Wl,-Bstatic -lsepol -Wl,-Bdynamic -o "$output/phk110-sepolicy"
fi
target/release/skyward-pack cat "$stock" sepolicy > "$output/sepolicy-stock.bin"
"$output/phk110-sepolicy" "$output/sepolicy-stock.bin" "$output/sepolicy.bin" \
    "$output/sepolicy-before.conf" "$output/sepolicy-after.conf"
python3 - "$output" <<'PY'
import difflib, sys
from pathlib import Path
out = Path(sys.argv[1])
diff = list(difflib.unified_diff((out/'sepolicy-before.conf').read_text().splitlines(True),
                               (out/'sepolicy-after.conf').read_text().splitlines(True)))
added = [s.strip() for s in diff if s.startswith('+') and not s.startswith('+++')]
removed = [s for s in diff if s.startswith('-') and not s.startswith('---')]
if added != ['+allow kernel recovery:fd { use };'] or removed:
    raise SystemExit('Unexpected SELinux change')
(out/'sepolicy.diff').write_text(''.join(diff))
PY
target/release/skyward-pack recovery \
    --stock "$stock" --binary target/android/aarch64-linux-android/release/skyward \
    --system-init target/system-init/aarch64-linux-android/release/system-init \
    --icu target/android/aarch64-linux-android/release/libicu.so \
    --config devices/udon.toml --font resources/fonts/MiSansVF.ttf \
    --mono resources/fonts/KirkMono-Regular.ttf --mono-license resources/fonts/KirkMono-OFL.txt \
    --link mnt/vendor/my_manifest=/my_manifest --link mnt/vendor/my_product=/my_product \
    --sepolicy "$output/sepolicy.bin" --out "$output/skyward-phk110-recovery.img"
python3 "$port_root/scripts/verify-image.py" skyward --image "$output/skyward-phk110-recovery.img" \
    --stock "$stock" --source "$source_dir" --out "$output/verification.json"
python3 "$port_root/scripts/checksums.py" "$output"
