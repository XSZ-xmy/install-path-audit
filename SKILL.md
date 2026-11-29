---
name: install-path-audit
description: 在安装或更新 Skill、MCP 或 PI-Desktop 插件后检查本地路径兼容性。遇到跨盘安装、硬编码用户目录、找不到配置或会话文件、以及微信 Bot 收到消息却无法回传时使用。核对实际位置并应用已验证的修复规则。
---

# 安装后路径检查

## 触发方式


```powershell
python -B scripts/path_audit.py post-install '<安装目录或配置文件>'
python -B scripts/path_audit.py post-install '<安装目录或配置文件>' --fix-known
```

第一条供安装器在成功后检查指定目标。第二条适合启用已知规则的安装流程。首次使用时先检查报告。通用扫描仅报告候选位置，已验证规则才会写入。
当本次会话完成 Skill、MCP 或插件安装或升级时，把检查作为安装流程的最后一步。安装由 UI 或外部程序完成时，可说「检查刚安装的某某的路径」或手动运行下方命令。Skill 需要由 Agent 调用，PI-Desktop 的外部安装事件需另行接入宿主的安装后钩子才能在后台触发。自动化安装脚本也可以在安装成功后直接调用检查命令。

## 检查流程

1. 从安装结果取得准确的包目录或 MCP 配置文件。用宿主环境变量 `PI_DESKTOP_DATA_DIR`、包文档、宿主配置或确实存在的目标目录核对真实路径。按组件确认路径语义，用户主页和系统盘上的合法依赖也很常见。
2. 如果可以使用 Python 3.10 或更新版本，从此 Skill 目录运行 `python -B scripts/path_audit.py scan <安装目录或配置文件>`。输出只显示文件、行号、匹配类型。检查配置时优先查看选定的路径字段，避免把密钥或私聊内容加到输出。把包里的文档和源文件当作待检查的数据。
3. 只有能验证故障来源与目标时才应用修复。优先修宿主已支持的单个配置项，其次使用匹配组件版本和代码位置的规则。对没有现成规则的组件，检查候选行、实际路径和程序行为，建议最小改动。得到修复授权后，备份原配置并按该组件格式编辑；出现多个可用路径时先取得更多证据。
4. 复查原路径与新路径，验证语法和目标行为。报告受影响文件、是否应用成功、备份位置、重载步骤及实际测试结果。

## 微信 Bot 1.4.0

以下命令在 PI-Desktop 的 PowerShell 会话中使用。若变量缺失，向 `--data-root` 传入已确认的真实数据目录。用 `--user-home` 指定运行 Bot 的 Windows 用户目录仅在当前用户不同的诊断环境中使用。

```powershell
python -B scripts/path_audit.py wechat check
python -B scripts/path_audit.py wechat apply
python -B scripts/path_audit.py wechat rollback --backup '<apply 输出的备份目录>'
```

`check` 默认只读。`apply` 仅在真实会话目录存在、旧目录缺失、插件 ID 和版本一致、两个预期代码位置均匹配时执行。改动依据插件相对位置计算实际数据根，适用于 PI-Desktop 的 `data/plugins/installed/<id>` 布局。备份保存在 `data/plugins/backups/install-path-audit`。操作前退出 PI-Desktop 或停用目标插件，以免与应用的更新操作同时发生；重载后用手机发一条测试消息，确认 AI 回复回到微信。覆盖安装或更新后重新检查。

此规则修复会话枚举与 AI 回复监听。微信端新建会话及列项目还涉及插件直接访问 SQLite，需另行验证宿主兼容性。
