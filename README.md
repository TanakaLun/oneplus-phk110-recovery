# OnePlus PHK110 Recovery — Skyward / YARP

[English](docs/README.en.md) · [编译指南](docs/BUILDING.md) · [测试与安装](docs/INSTALLING.md) · [验收记录](docs/TESTING.md)

OnePlus Ace 2 **PHK110（udon / project 22803）** 的非官方 Skyward 与 TWRP-Test/YARP Recovery 适配，维护者 [TanakaLun / Morizeth](https://github.com/TanakaLun)。两套适配已于 **2027-01-01** 在实机完成用户验收。

本仓库提供设备配置、公开源码补丁、固定版本清单，以及从用户自备原厂固件提取依赖、编译和校验的脚本。**不发布厂商私有文件、内核、Recovery 镜像或包含这些内容的 Release 附件。** 构建时提取的文件仅保存在本地忽略目录内。

## 支持范围

| 项目 | 已验证配置 |
| --- | --- |
| 设备 | OnePlus Ace 2，PHK110，udon，project 22803 |
| 固件 | `PHK110_16.0.5.1201(CN01)`，Android 16，安全补丁 `2026-08-01` |
| Skyward | v0.7.0，`5a2e966b7be83ec82bda3d902cd0c0ef1ebc4f1e` |
| YARP | TWRP-Test `twrp-16.0` / Android 16，完整项目版本由 manifest 固定 |
| 分区镜像 | 100 MiB，Android boot header v4，不含内核 |
| 验收内核 | 用户本地提供的 Mortis `5.10.236-android12-9-Mortis-g694ce6ff5393` |

OnePlus 11R 的其他型号、其他固件和原厂内核组合**尚未独立验证**。同为 udon 不等于兼容。不得通过跳过哈希检查将本仓库当作通用移植包。

## 如何开始

准备 Linux x86_64 构建环境、本文指定固件的本地完整 OTA 或七个原始分区镜像，以及临时启动测试所需的兼容 `boot.img`。详细依赖与版本见[编译指南](docs/BUILDING.md)。

```bash
git clone https://github.com/TanakaLun/oneplus-phk110-recovery.git
cd oneplus-phk110-recovery

# 在 inputs/firmware/ 放入七个原始 .img；该目录不会进入 Git。
python3 scripts/prepare-firmware.py --images inputs/firmware

# 二选一；首次准备源码需要联网。
python3 scripts/prepare-source.py skyward --sync
bash scripts/build-skyward.sh

# YARP 需要额外准备 repo / AOSP 构建依赖。
python3 scripts/prepare-source.py yarp --sync --jobs 4
bash scripts/build-yarp.sh
```

产物分别位于 `out/skyward/`、`out/yarp/`，附带 `verification.json` 与 `SHA256SUMS`。这些分区镜像**不能直接用于 `fastboot boot`**；请先阅读[临时启动和安装步骤](docs/INSTALLING.md)。脚本不会自动操作设备或写入分区。

## 适配内容

- Skyward：PHK110 配置、亮度上限、Binder `SYST` 兼容、电源节点兼容、网络组权限、打包符号链接和单条 SELinux 权限补充。
- YARP：设备树、USB FunctionFS 初始化、VINTF 与本地 HAL 依赖组织、凭据解锁兼容、触控依赖、唤醒触控恢复。
- YARP 震动：有限时长的 force-feedback effect、显式停止和删除、替换与退出时清理，以及增量打包依赖修复，防止旧 minui 被重新装入镜像。
- 复建：原厂镜像大小与 SHA-256 锁定、110 项本地提取文件哈希比对、镜像结构与内容校验。

解锁功能使用设备所有者的正确锁屏凭据。仓库不提供绕过凭据或破解加密的功能。

## 仓库布局

| 路径 | 用途 |
| --- | --- |
| `sources.lock.json` | 固件、工具链和上游版本记录 |
| `devices/skyward/` | Skyward PHK110 配置 |
| `devices/yarp/` | YARP 配置和私有文件名称/哈希清单（不含文件内容） |
| `patches/` | 公开上游源码补丁 |
| `manifests/yarp-pinned.xml` | YARP 全部项目的 commit 固定清单 |
| `scripts/` | 本地提取、源码准备、编译、打包与校验工具 |
| `docs/` | 编译、安装、验证范围与贡献说明 |
| `.work/`、`inputs/`、`out/` | 本地工作目录，被 Git 忽略 |

## 反馈与许可证

提交问题前请阅读[贡献与隐私说明](docs/CONTRIBUTING.md)，附型号、固件、仓库 commit、构建校验结果和脱敏后的相关日志。请勿上传原始完整日志、序列号、锁屏凭据、用户数据或厂商文件。

新增脚本与文档默认采用 Apache-2.0；Skyward 补丁保留 AGPL-3.0-or-later，上游 TWRP/YARP、Binder 与 init 文件各自保留原许可证，见 [NOTICE](NOTICE)、[LICENSE](LICENSE) 和 [LICENSES](LICENSES)。本项目不隶属于 OnePlus、OPlus、Team Win、TWRP-Test 或 Skyward。
