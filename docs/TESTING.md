# 验收记录与验证边界

用户于 **2027-01-01** 在 OnePlus Ace 2 PHK110 上确认 Skyward 与 YARP 适配验收通过。为保护隐私，本仓库只公开结论、版本和必要哈希，不上传手机原始日志、用户数据或验收镜像。

## 实机环境

- PHK110 / udon / project 22803。
- `PHK110_16.0.5.1201(CN01)`，Android 16，安全补丁 `2026-08-01`。
- 已解锁 bootloader；用户本地兼容 Mortis 内核，版本与哈希见[安装文档](INSTALLING.md)。
- Skyward 通过持久安装验收；YARP 最终修复版通过临时启动验收。

| 项目 | Skyward | YARP |
| --- | --- | --- |
| GUI 启动 | 通过 | 通过 |
| 屏幕亮度与触摸 | 通过 | 通过 |
| 所有者凭据解锁 data | 通过 | 通过（user 0） |
| 解锁后的内部存储 | 通过 | 通过 |
| ADB | 通过 | 通过 |
| 持续震动修复 | 未配置该功能 | 通过，短时反馈后停止 |
| 熄屏再唤醒触控 | 未单独记录回归 | 通过，包含锁屏滑动 |
| 持久写入 Recovery | 通过 | 未单独验收 |
| Wi-Fi / 在线更新 | 未配置 | 未完整测试 |
| 完整备份与恢复、刷包、fastbootd | 未穷尽验证 | 未穷尽验证 |
| 桌面 MTP 文件浏览 | 未单独验收 | 未单独验收 |

这些结论针对当时设备状态，不能外推到所有凭据类型、多用户、其他 ROM 或固件版本。

## 验收产物指纹

下列哈希标识本地验收产物，**不是下载地址，也不是要求每次复建字节相同**。构建时间、环境和工具差异可能改变镜像哈希；新构建需检查自己的 verification.json 并重新实机验收。

| 产物 | SHA-256 |
| --- | --- |
| Skyward v0.7.0 Recovery 分区镜像 | `c19702e411bb7b52968b23173ce7d2ec90a3cfcb0ec7e58895ad1133f28b7192` |
| YARP 最终 Recovery 分区镜像 | `98b8fb99afec7978468c8fe14b97c35d125cedef079962ce7d398459e852c61a` |
| YARP haptic-wake-v2 临时启动镜像 | `9be7082b2894a1f68fe8536f85856967dc54bea3a80a4b8a84228bc98023a15a` |
| YARP 最终 libtwrpminui.so | `3397a6f0ff23696db3ae5294fcfc4c13ab5b576d143024c85a46c2f07afef4f9` |

## 修复要点

YARP 初期的 loading 阻塞、凭据状态获取、触控依赖已随设备树与 Binder/HAL 兼容配置修复。持续震动需要同时修正 force-feedback 生命周期与增量打包依赖：只修改源码，可能仍把旧库装入 ramdisk，因此校验器会比对 ramdisk 与当前编译输出中的 minui 字节。

唤醒触控问题来自 Synaptics HBP 的 early-suspend 状态。`postscreenunblank.sh` 对指定设备节点顺序写入 `suspend`、`resume`，使状态机完成恢复。该处理是 PHK110 的设备适配，不应直接推广到其他驱动。

Skyward 保留原厂 ramdisk 所需结构，调整 Binder header、正常亮度上限 3516 和电源节点处理；SELinux 策略只增加 `allow kernel recovery:fd use;`。源码与镜像校验不会将策略改为全局 permissive。

## 自动检查与人工测试的区别

公开 CI 只检查源文件、脚本语法、合成数据测试和发布文件审计，不持有固件，不生成可刷写镜像。`verify-image.py` 检查镜像大小、启动头、AVB 哈希、预期输入与关键修复；其输出始终标记 `hardware_tested_by_this_script: false`。功能验收必须由设备使用者完成。

## 发布前复建流程检查

2027-01-01 在本地 Linux x86_64 / WSL2 环境中，对本仓库脚本进行了以下检查：

- 从指定七个原始分区镜像运行 `prepare-firmware.py --images`，完成全量哈希验证与文件系统提取。
- 使用新建的锁定 Skyward 源码工作树应用补丁，复用本机编译缓存，运行完整构建和镜像校验；得到的分区镜像哈希与原验收镜像一致。
- 对已有 YARP 源码树核验 395 个项目的 commit，应用公开配置和补丁，重新提取并比对 110 项依赖，运行增量 Recovery 构建和镜像校验；minui、唤醒 hook 与模块依赖检查通过。
- 运行本地临时启动打包，确认输出中的内核和 ramdisk 与指定输入一致；没有为发布工作再次启动或刷写手机。
- 合成输入测试覆盖 newc 目录穿越、截断数据、boot/vendor_boot 边界及 manifest 固定版本；公开文件审计和 Python/Bash 语法检查通过。

本次发布没有重新从网络全量同步并从空缓存编译整个 YARP，也没有重新验证 OTA ZIP 提取入口或全新 Ubuntu 主机安装。文档中的 Ubuntu 包列表是环境准备参考；公开 CI 不覆盖固件相关构建。
