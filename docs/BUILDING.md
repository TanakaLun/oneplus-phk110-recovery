# 编译指南

所有命令均在本仓库根目录运行。首次拉取公开源码与工具需要联网；固件从用户提供的本地文件读取，脚本不下载固件、不访问手机。这里的复建是固定输入和源码下的可重复构建流程，不承诺不同时间、主机和构建环境生成逐字节相同的镜像。

## 1. 主机与工具

使用 Linux x86_64；WSL2 请将源码放在 Linux 文件系统内。建议至少 16 GiB 内存并配置 swap；YARP 建议预留 300 GiB 以上可用空间，具体取决于 repo 缓存和编译输出。Skyward 的需求小得多。内存不足时降低 `JOBS`、`GOMAXPROCS`。

以下包名以 Ubuntu 24.04 为例，其他发行版需安装对应版本：

```bash
sudo apt-get update
sudo apt-get install git git-lfs curl ca-certificates build-essential \
  python3 python3-protobuf bc bison flex gperf zip unzip rsync cpio \
  lz4 erofs-utils e2fsprogs libssl-dev libelf-dev libsepol-dev \
  libncurses-dev libncurses6 libgl1-mesa-dev libxml2-utils xsltproc \
  fontconfig zlib1g-dev
git lfs install
```

脚本使用 Python **3.11+**（`hashlib.file_digest`）。Ubuntu 22.04 的默认 Python 3.10 需另外配置，不能直接照用默认 `python3`。主机需能运行 AOSP 预编译 x86_64 工具。使用已有工具环境时，可以自行设置 PATH，无需重复安装。

Skyward 的固定工具链：

- Rust **1.100.0**，含 `aarch64-linux-android` target；用 rustup 安装，并在本仓库设置 `rustup override set 1.100.0`。
- Android NDK **r29**，`ANDROID_NDK_HOME` 指向解压目录；通过 Android 官方渠道获取。
- `cargo-ndk` **4.1.2**：`cargo install cargo-ndk --version 4.1.2 --locked`。
- `cc`、静态 `libsepol.a` 和开发头文件。非标准安装路径可设置 `LIBSEPOL_PREFIX`，脚本按该目录下 `include/` 与 `lib/x86_64-linux-gnu/libsepol.a` 查找。

```bash
rustup toolchain install 1.100.0
rustup override set 1.100.0
rustup target add aarch64-linux-android
export ANDROID_NDK_HOME="$HOME/Android/Sdk/ndk/29.0.14206865"
cargo install cargo-ndk --version 4.1.2 --locked
```

NDK 路径仅为示例，以本机实际安装路径为准。YARP 使用 manifest 内的 AOSP 工具链与 JDK，不需要把系统 JDK 改成其他版本；另需 Google 的 [repo 工具](https://gerrit.googlesource.com/git-repo/)。提取 YARP 依赖需 `readelf`，可使用系统 binutils，或设置 NDK 环境变量。

## 2. 准备合法取得的本地原厂固件

只接受 **PHK110_16.0.5.1201(CN01)** 的完整固件。七个镜像的大小和 SHA-256 见 [`sources.lock.json`](../sources.lock.json)。不接受增量 OTA、其他区域版本或 Android sparse 镜像；不同固件需要重新适配和验收。

方式 A：将原始镜像放入 `inputs/firmware/`：

```text
inputs/firmware/
  boot.img
  recovery.img
  vendor_boot.img
  vendor.img
  odm.img
  system.img
  system_ext.img
```

```bash
python3 scripts/prepare-firmware.py --images inputs/firmware
```

方式 B：提供本地完整 OTA ZIP，根目录须有 `payload.bin`；安装 [payload-dumper-go](https://github.com/ssut/payload-dumper-go)，其 CLI 须支持 `-p` 与 `-o`，然后运行：

```bash
# 可选固定版本安装示例，需要可用的 Go 工具链。
go install github.com/ssut/payload-dumper-go@c3a50ba8d784764c06143c1f82971cd81a77f9d6
export PATH="$(go env GOPATH)/bin:$PATH"
python3 scripts/prepare-firmware.py --ota inputs/PHK110-full-ota.zip
```

方式 A 已在发布前完整验证；方式 B 为方便本地提取提供，尚未在本次发布中重新完整运行。输出统一为 `.work/firmware/`。脚本先验证七个镜像，再解包文件系统；现有非空输出目录会被拒绝。出错后保留输入，改用新的 `--out` 目录排查。

不要将提取结果复制到仓库的公开设备树。厂商文件仅在 `.work/` 下生成。

## 3. Skyward

```bash
python3 scripts/prepare-source.py skyward --sync
bash scripts/build-skyward.sh
```

脚本固定上游 commit，幂等应用补丁和 PHK110 配置，使用 Cargo.lock 编译，从本地原厂 Recovery 重新打包，并校验仅增加 `allow kernel recovery:fd use;` 这一条 SELinux 权限。任何额外策略变化均会使构建失败。

输出：`out/skyward/skyward-phk110-recovery.img`、`verification.json`、`SHA256SUMS`，以及本地策略检查中间文件。这些文件含有或来自厂商输入，只能留在本地，不属于本仓库分发范围。

可选环境变量：`SKYWARD_SOURCE`、`STOCK_RECOVERY`、`OUTPUT_DIR`、`LIBSEPOL_PREFIX`、`CARGO_BUILD_JOBS`。例如复用已有源码时，必须仍处于锁定 commit，且补丁能应用或已经应用。

## 4. YARP / TWRP-Test

```bash
python3 scripts/prepare-source.py yarp --sync --jobs 4
bash scripts/build-yarp.sh
```

准备脚本把本仓库当前 commit 作为本地 manifest 来源，以 [`yarp-pinned.xml`](../manifests/yarp-pinned.xml) 同步公开项目；请使用真实 Git 克隆，不要使用 GitHub 的源码 ZIP。首次准备可能较慢。每个项目均检查实际 HEAD，然后应用补丁并安装设备配置，从本地固件提取 110 项依赖且比对哈希。

原厂 `boot.img` 中的内核仅用作本地构建先决输入，`BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE` 保证分区产物不含内核。也可在源码准备和编译时提供 `--kernel-boot` / `KERNEL_BOOT`；这并不代表任意内核都可用于启动。

```bash
# 较低内存主机的例子
JOBS=4 GOMAXPROCS=4 SOONG_GOMEMLIMIT=8GiB bash scripts/build-yarp.sh
```

输出：`out/yarp/yarp-phk110-recovery.img`、`verification.json` 与 `SHA256SUMS`。

可选环境变量：`YARP_SOURCE`、`FIRMWARE_DIR`、`OUTPUT_DIR`、`KERNEL_BOOT`、`JOBS`、`GOMAXPROCS`、`SOONG_GOMEMLIMIT`。手动准备源码时 `--firmware` 应与构建的 `FIRMWARE_DIR` 一致。

默认保护已有的非脚本管理设备树；仅当确认可覆盖该树时，才手动运行 `prepare-source.py yarp --source <目录> --reuse-device`。不要对存在其他修改的工作树直接覆盖。

## 5. 校验与故障处理

构建脚本会自动校验。也可手动复核：

```bash
python3 scripts/verify-image.py skyward \
  --image out/skyward/skyward-phk110-recovery.img \
  --source .work/skyward --stock .work/firmware/recovery.img \
  --out out/skyward/verification.json

python3 scripts/verify-image.py yarp \
  --image out/yarp/yarp-phk110-recovery.img \
  --source .work/yarp --out out/yarp/verification.json
```

Skyward 校验还需要同次构建输出目录内的策略文件；YARP 校验需要对应源码树的当前编译输出与 `depmod`。校验器检查结构、内容和构建输入，不能替代实机验收。

| 现象 | 处理 |
| --- | --- |
| 原厂镜像/依赖哈希不符 | 核对版本和原始镜像，不要删除校验或更新锁文件强行通过 |
| 补丁不能应用 | 核对 HEAD，使用新的锁定源码树，保留自己的修改 |
| Soong 被杀或内存耗尽 | 配置 swap，降低并行度 |
| 新 minui 未进入 ramdisk | 检查增量打包补丁和校验结果；校验器会比较当前库字节 |
| 本机已生成 `.work`，但 GitHub 看不到依赖 | 这是预期行为；每位使用者都必须自己提供固件并提取 |

随后按照[测试与安装](INSTALLING.md)进行临时启动，核对功能后再考虑写入 Recovery 分区。
