# 贡献与问题反馈

请通过 GitHub issue 或 pull request 提交可公开的复现信息。维护者无法从“不能解锁”判断固件、内核、凭据界面或存储挂载中的具体问题；请给出出错阶段、预期结果和实际结果。

问题反馈应包含：设备型号与固件版本、使用的 Recovery、仓库 commit、工具链版本、`verification.json` 的相关字段，以及已脱敏的最小日志片段。不要提供锁屏凭据或要求他人处理真实密钥。

原始日志可能含序列号、用户文件名、分区标识和其他隐私；请先本地审阅，仅贴相关错误。不要在 issue、PR、Actions artifact 或 Release 中上传厂商库、触控固件、模块、内核、镜像、完整 OTA、完整提取目录或个人备份。

## 提交检查

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/*.py
bash -n scripts/build-skyward.sh scripts/build-yarp.sh
git add README.md docs scripts devices patches manifests sources.lock.json \
  LICENSE LICENSES NOTICE .gitignore .github tests
python3 scripts/audit-public.py
git diff --cached --stat
```

审计检查 Git index 中的实际待提交字节，拒绝常见二进制、生成目录、私有路径和凭据特征；它不能证明每一行文字的来源，仍需人工检查许可证和内容。不要通过更改白名单来提交私有文件。

变更固件输入、设备 HAL 依赖、触控、电源、解锁或镜像布局时，应更新固定清单、补丁、测试范围与文档，并在目标设备重新验收。不要仅修改 hash 来让不同固件通过。新增脚本不应自动刷写设备。

提交补丁表示你有权按相应文件的许可证贡献该改动。请保留上游版权信息，并在涉及其他公开设备树时注明来源。
