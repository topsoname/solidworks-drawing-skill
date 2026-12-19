# SOLIDWORKS 工程图助手

把本地三维零件转成可编辑的工程图，让 Codex 按加工和检验的顺序检查标注。适合使用 SOLIDWORKS 的机械设计人员，也可以单独运行孔系检查脚本。

[作者的 B 站主页](https://space.bilibili.com/1786140213)　·　[查看 Skill](skills/solidworks-drawing/SKILL.md)　·　[孔清单格式与读图方法](skills/solidworks-drawing/references/drawing-review.md)

> [!IMPORTANT]
> **保密说明**　训练和验证这个 Skill 所用的真实图纸、三维模型均属于公司保密资料，无法上传至 GitHub，也无法提供下载。公开版只包含通用方法、独立编写的工具和虚构数据，不含公司模板、截图、原始文件或提取数据。请勿在 Issue、讨论或 PR 中提交涉密文件。

## 能做什么

| 工作 | 公开版提供的能力 |
| --- | --- |
| 建立工程图 | 按自备模板建立第一角法或第三角法三视图，可导入模型中已标记用于工程图的尺寸。源零件保持不变。 |
| 检查孔系 | 将三维孔清单和标注清单对照，找漏项、重复、数量错误、分组错误以及底孔、螺纹、沉孔深度冲突。 |
| 改善读图 | 检查同一分布圆内不同工序的角间距，按纸面实际空间分别判断数字与箭头的位置。 |
| 复开验证 | 在原目录和临时目录分别重建，检查视图实际引用、配置、悬空、覆盖值和尺寸记录的一致性。 |

**交付边界**　基础图是可继续编辑的草稿。剖切位置、配合公差、形位公差、粗糙度和加工要求需根据授权的设计资料确认。检查工具不会自动签发生产图。

## 一分钟体验

下载仓库并解压，在仓库根目录打开终端。离线演示只需要 Python 3.10 或更高版本，不需要 SOLIDWORKS。

```powershell
python ./skills/solidworks-drawing/scripts/review_plan.py --demo
```

示例中有 3 个虚构的 M5 孔。底孔贯通，螺纹只加工到 8.5 mm。程序分别核对这两个终止条件，并从三个孔心算出直径约 76 mm 的分布圆。

| 读图问题 | 示例判断 |
| --- | --- |
| 三个孔是否均布 | 是，角间隔为 120° |
| 纸面跨距 5.25 mm 能否放下 3.4 mm 宽的数字 | 可以，数字居中 |
| 两个 3 mm 长的箭头能否同时放进去 | 空间不足，建议箭头翻到外侧 |

运行 `--example` 查看输入结构。检查自己的零件时，需分别从模型和工程图建立清单。只检查现有标注无法发现漏标的孔。

## 安装到 Codex

从仓库根目录运行以下 PowerShell 命令，将整个 Skill 目录复制到个人技能目录。如果已有同名 Skill，命令会停下，避免覆盖本地修改。

```powershell
$base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$target = Join-Path $base "skills/solidworks-drawing"
if (Test-Path -LiteralPath $target) { throw "已存在同名 Skill" }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
Copy-Item -LiteralPath ./skills/solidworks-drawing -Destination $target -Recurse
```

重新打开 Codex，在新会话中试用。

> 请用 `$solidworks-drawing` 处理我指定的本地零件和模板。先出原生三视图，再核对孔口、尺寸链和检验基准。缺少依据的配合及公差单独列出，不要猜值。

## 在 SOLIDWORKS 里出图

需要 Windows、已授权的 SOLIDWORKS、Python 及 pywin32。请使用单独的空闲进程，把示例中的 PID、零件路径和模板路径换成自己的值。输出目录必须是新目录。

```powershell
python -m pip install pywin32
Get-Process SLDWORKS | Select-Object Id, MainWindowTitle
python ./skills/solidworks-drawing/scripts/sw_drawing.py draft --pid 1234 --part ./input/Part.SLDPRT --template ./input/Sheet.drwdot --out ./new-draft --marked
```

- 脚本只连接指定 PID，不会启动、退出或接管装有其他文档的进程。当前支持无外部引用的独立零件、单一配置和单张空白模板。
- 输出为同目录的零件副本与原生工程图。默认不导出 PDF。使用 `check` 可对已有文件配对进行只读复核。
- 已用 SOLIDWORKS 2021 和一件从零构造的三孔板验证三视图、尺寸导入和换目录复开。不同版本和模板需要在自己的环境复核。

## 贡献与隐私

两个脚本均在本地运行，不包含联网或上传逻辑。使用 AI 工具时，请另行遵守所在单位对模型、图纸、提示词和日志的处理要求。反馈问题时，请用虚构坐标和最小可复现步骤，移除客户名称、账号、路径及项目标识。

```powershell
python -m unittest discover -s tests
```

如果你也在做机械制图自动化，欢迎到 [B 站主页](https://space.bilibili.com/1786140213) 交流。
