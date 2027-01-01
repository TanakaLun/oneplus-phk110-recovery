# OnePlus PHK110 Recovery ports

[中文首页](../README.md)

Source-only build integration for **Skyward v0.7.0** and **TWRP-Test/YARP (Android 16)** on the OnePlus Ace 2 **PHK110 / udon / project 22803**. Both ports were accepted by the device owner on **2027-01-01**.

The tested firmware is **PHK110_16.0.5.1201(CN01)**, security patch **2026-08-01**. Other OnePlus 11R models, firmware versions, and stock-kernel combinations have not been independently validated. Testing used a locally supplied compatible Mortis kernel; see [installation notes](INSTALLING.md) for its version and fingerprint.

This repository contains public-source patches, device configuration, pinned source revisions, extraction/build tools, and documentation. **It distributes no OEM binaries, firmware, kernel images, recovery images, or binary release assets.** Users must supply their own exact local firmware. Image sizes and SHA-256 values are locked in [`sources.lock.json`](../sources.lock.json).

## Build outline

Use Linux x86_64, Python 3.11+, and the dependencies in the [build guide](BUILDING.md). Skyward requires Rust 1.100.0, cargo-ndk 4.1.2, and NDK r29. YARP requires repo and AOSP host dependencies.

```bash
git clone https://github.com/TanakaLun/oneplus-phk110-recovery.git
cd oneplus-phk110-recovery

# Supply raw boot, recovery, vendor_boot, vendor, odm, system, system_ext images.
python3 scripts/prepare-firmware.py --images inputs/firmware

# Choose either or both targets.
python3 scripts/prepare-source.py skyward --sync
bash scripts/build-skyward.sh

python3 scripts/prepare-source.py yarp --sync --jobs 4
bash scripts/build-yarp.sh
```

Private inputs, extracted dependencies, upstream checkouts, and outputs remain in ignored local directories. Each build produces a recovery partition image, a verification report, and checksums. Revision locks support rebuilding the port; byte-for-byte output reproducibility across hosts is not claimed.

## Testing and installation

**The 100 MiB recovery partition images contain no kernel and cannot be passed directly to `fastboot boot`.** Build a separate temporary boot image with a locally supplied compatible kernel, as described in the [installation guide](INSTALLING.md). Test startup, owner-credential data unlock, storage, brightness, touch, ADB, and YARP haptic/wake behavior before considering a persistent installation. Back up the relevant recovery partitions first.

Skyward was accepted with persistent installation; final YARP was accepted through temporary boot. Optional features such as full backup/restore workflows, package flashing, desktop MTP browsing, Wi-Fi, and fastbootd have not all been exhaustively tested. See the [test matrix](TESTING.md).

Scripts do not contact the phone or write partitions. Credential support uses the owner's correct credential; it does not bypass encryption.

## Contributions and licensing

Use sanitized logs and include model, firmware, port commit, and verification results in issues. Never upload credentials, identifiers, user data, raw logs, OEM payloads, or images. See [contribution notes](CONTRIBUTING.md).

New work defaults to Apache-2.0. Skyward patches retain AGPL-3.0-or-later; TWRP/YARP, Binder, and init modifications retain their respective upstream licenses. See [NOTICE](../NOTICE). This is an unofficial port and is not endorsed by the upstream projects or device vendors.
