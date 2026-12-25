# 工艺工作目录

使用 `SW_PROCESS_HOME`，默认为 `%LOCALAPPDATA%\SolidworksProcessDrawing`。与设计目录、Skill 源码分开。依赖缓存变量为 `SW_PROCESS_PACKAGES`。不从设计侧复制本地确认、历史模型、模板路径或读回报告。

| 文件或目录 | 用途 |
|---|---|
| `settings.json` | `setup` 配置本机程序、模板、图纸格式、语言和文档属性 |
| `rules.json` | 工艺范围内已经确认的规则。先读取原有内容和 `rules` 命令返回的范围。工序路线由助手另行整理，不把分析结论自动写成批准 |
| `reports` | 每次提取的模型摘要、配置、几何证据及每次工作图的核对结果 |
| `work` | 新建的待审工作目录，每次使用独立目录，保留指定阶段的 SLDPRT 和未标注 SLDDRW |

使用者给出实际工艺资料，助手负责识别、整理和核对。只在明确授权后记录适用范围与例外。现有 `rules` 命令只读，路线文件和工单没有授权标注或生产的作用。读回中的 `example_fixture_candidate` 来自原设计侧的候选分析，不能直接代替工序装夹。检查 `report.config` 和模型内容摘要，配置或几何变更必须重新提取。
