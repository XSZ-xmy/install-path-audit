# install-path-audit

检查 PI-Desktop 的 **Skill、MCP 配置和插件** 在安装、更新或迁移后是否仍引用旧路径。适用于更换数据盘、迁移用户目录，或遇到组件找不到配置、程序及会话文件的情况。

检查结果提供文件名、行号和匹配类型，帮助定位写死的盘符、用户目录和旧数据目录。每处命中都需要结合用途确认。例如，文档中的示例路径、浏览器的备用安装路径和运行时必需的数据路径，需要分别判断。

## 安装

需要 Python 3.10 或更高版本。克隆仓库，或下载 ZIP 并解压。使用 PI-Desktop 当前用户的 Skill 目录时，将包含 `SKILL.md` 和 `scripts/` 的整个 `install-path-audit` 文件夹放到 `$env:USERPROFILE\.agents\skills` 下。也可以在解压或克隆后的仓库根目录直接运行下面的命令。

## 安装后检查

用 PowerShell 将命令中的示例路径替换成实际安装位置。

```powershell
# 检查刚安装的 Skill
python -B scripts/path_audit.py post-install 'D:\Skills\example-skill'

# 检查 MCP 配置文件
python -B scripts/path_audit.py post-install 'D:\PI-Desktop\data\agent-capabilities\mcp.json'

# 检查刚安装或更新的插件
python -B scripts/path_audit.py post-install 'D:\PI-Desktop\data\plugins\installed\example.plugin'
```

`post-install` 默认只读。安装器可以在安装成功后调用它。自动修复需要显式传入 `--fix-known`，并匹配已有的组件和版本规则。遇到其他组件的候选路径，先确认它实际读取或写入的目录，再优先修改组件提供的配置项。

## 后台检查

`scripts/watch_installs.py` 每次启动时比较当前登记信息与上次快照，扫描发生变化的目标。它检查 PI-Desktop 登记的已安装插件、指定目录下带 `SKILL.md` 的用户 Skill，以及 `agent-capabilities/mcp.json`。

```powershell
$piData = 'D:\PI-Desktop\data'
$skills = Join-Path $env:USERPROFILE '.agents\skills'
$state = Join-Path $piData 'plugins\data\install-path-audit'
python -B scripts/watch_installs.py --data-root $piData --skills $skills --state $state
```

首次运行会检查当前目标，并在 `$state` 下生成 `snapshot.json` 和 `report.json`。如需定期检查，可在 Windows 任务计划程序中安排上面的 Python 命令，并将起始目录设为仓库或 Skill 根目录。后台任务只记录检查结果，修复由用户显式执行。

## 已验证的修复案例

**微信 Bot 1.4.0** 在 PI-Desktop 使用自定义数据目录时，可能仍从用户主目录下的 `.pi-desktop/sessions` 枚举和监听会话。如果该旧目录缺失，Bot 可能收到微信消息却无法回传 AI 回复。

```powershell
python -B scripts/path_audit.py wechat check --data-root $piData
python -B scripts/path_audit.py wechat apply --data-root $piData
python -B scripts/path_audit.py wechat rollback --data-root $piData --backup '<apply 输出的备份目录>'
```

修复规则核对插件 ID、版本、会话目录和两处源码后备份再修改。补丁覆盖会话枚举与回复监听，插件更新或重新安装后需要复查。相比之下，前面的通用扫描可用于其他组件，无需为每个组件预先编写修复规则。

完整工作流程见 [SKILL.md](SKILL.md)。
