# 临时测试与安装

仅适用于已经解锁 bootloader 的 PHK110 与本仓库指定固件。刷写会修改设备分区；先备份个人数据，保存对应槽位的原始 Recovery 和可返回 bootloader 的手段。以下命令由使用者手动执行，仓库脚本不会自动刷机。

## 先确认产物类型

| 产物 | 内容 | 用途 |
| --- | --- | --- |
| `*-phk110-recovery.img` | 不含内核的 100 MiB Recovery 分区镜像 | 写入对应 `recovery_a` 或 `recovery_b` |
| `*-test-boot.img` | 用户自备内核 + Recovery ramdisk | `fastboot boot` 临时测试 |

**不能将 Recovery 分区镜像直接 `fastboot boot`，也不能将临时启动镜像刷入 Recovery 分区。** 不需要因本项目去格式化 data、删除锁屏文件或修改 vbmeta。

## 1. 准备兼容的启动内核

验收使用用户本地提供的内核：

```text
5.10.236-android12-9-Mortis-g694ce6ff5393
kernel bytes: 39786060
kernel SHA-256: bca289b75623bbb2dfe026cd90ff4cf57d546919c8331164566090e049789a12
```

这些信息用于记录验证环境，仓库不分发或下载该内核。需自行提供包含兼容内核的 `boot.img`。原厂内核组合尚未单独验收；内核、vendor_boot 模块及固件接口必须兼容。

## 2. 生成临时启动镜像

使用锁定 YARP 源码树内的 AOSP mkbootimg（可以只准备源码而不编译 YARP）。将自备启动镜像放入被忽略的 `inputs/compatible-boot.img`。

```bash
python3 scripts/package-boot.py \
  --recovery out/yarp/yarp-phk110-recovery.img \
  --boot inputs/compatible-boot.img \
  --mkbootimg .work/yarp/system/tools/mkbootimg/mkbootimg.py \
  --out out/yarp/yarp-test-boot.img
```

测试 Skyward 时，将 `--recovery` 和 `--out` 换为对应路径。若只有 Skyward 源码，也可使用其已编译的打包器：

```bash
.work/skyward/target/release/skyward-pack boot \
  --kernel inputs/compatible-boot.img \
  --ramdisk out/skyward/skyward-phk110-recovery.img \
  --out out/skyward/skyward-test-boot.img
```

打包工具只从自备启动镜像取内核，不会证明该内核兼容。临时打包脚本按验收参数使用 header v4、OS version `12.0.0` 和 patch level `2026-08-01`；这里的启动头版本字段不代表 Recovery 用户空间是 Android 12。

## 3. 临时启动验收

使用最新 Android platform-tools，确认只连接目标设备。在 bootloader fastboot 模式下：

```bash
fastboot devices
fastboot getvar product
fastboot getvar current-slot
fastboot boot out/yarp/yarp-test-boot.img
```

确认 GUI 正常进入，使用自己的正确锁屏凭据解锁 data，并检查内部存储、亮度、触控、ADB。YARP 还应测试连续触摸后震动停止、熄屏再唤醒后的触控与滑动解锁。若返回 bootloader、无法解锁或触控异常，保留原分区并排查内核/固件组合。

**临时启动不会刷写 Recovery 分区，但进入 Recovery、挂载分区及解锁 data 的过程仍可能访问和修改本地状态；它不是数据只读环境。**

## 4. 持久安装（通过临时测试后）

先在可用 Recovery 的 ADB shell 中确认分区并备份。以下示例读取 a/b 两个分区，若实际设备不存在对应节点，应停止核对：

```bash
mkdir -p inputs/backup
adb shell ls -l /dev/block/by-name/recovery_a /dev/block/by-name/recovery_b
adb shell dd if=/dev/block/by-name/recovery_a of=/tmp/recovery_a.img bs=4M
adb shell dd if=/dev/block/by-name/recovery_b of=/tmp/recovery_b.img bs=4M
adb pull /tmp/recovery_a.img inputs/backup/recovery_a.img
adb pull /tmp/recovery_b.img inputs/backup/recovery_b.img
sha256sum inputs/backup/recovery_a.img inputs/backup/recovery_b.img
adb reboot bootloader
fastboot getvar current-slot
```

在 bootloader fastboot 中核对当前槽位和分区大小，例如当前槽位为 a：

```bash
fastboot getvar partition-size:recovery_a
# 确认输出为 0x6400000（104857600 字节）且当前槽位为 a 后：
fastboot flash recovery_a out/skyward/skyward-phk110-recovery.img
fastboot reboot recovery
```

当前槽位为 b 时，使用 `recovery_b`。安装 YARP 时只替换镜像路径。无需同时覆盖两个槽位；若确需对另一个槽位安装，应独立确认该槽位固件与内核也相容并保留备份。普通 bootloader fastboot 与 fastbootd 不同，刷写前确认所处模式。

恢复时在 bootloader 中，将所修改槽位的备份写回同一分区，例如：

```bash
fastboot flash recovery_a inputs/backup/recovery_a.img
fastboot reboot recovery
```

不要刷入别人的分区备份。OTA 更新可能替换 Recovery，升级固件后也应重新核对适配范围。
