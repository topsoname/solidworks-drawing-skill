# SOLIDWORKS 设计工程图与工序图

| 模块 | 入口 | 当前用途 |
|---|---|---|
| [设计](skills/solidworks-drawing/SKILL.md) | `start.cmd` 或 `python run.py` | 从三维零件生成并复核原生设计工程图 |
| [工艺](skills/solidworks-process-drawing/SKILL.md) | `process.cmd` 或 `python process.py` | 按装夹和工步规划受控内容，核对前后模型，生成未标注的工序工作图 |

## 工艺模块

工艺从本仓库的设计引擎完整复制后独立演进。设计入口、规则和缓存保持独立。两个 Skill 可以单独安装。使用时将相应的完整目录放入本机 skills 目录。

1. 先根据来料、加工顺序、夹具和检验依据列工序。用 `python process.py review route.json` 检查要素是否已存在、孔的各层终点、余量和工序尺寸链。该步骤使用 Python 3.10+，无需 CAD。
2. 用 `process.cmd inspect` 只读提取相邻工序模型，确认坐标系一致后用 `stage` 将本序计划与两份读回逐项核对。完整路线可用 `sequence` 依次传入来料与每道工序的模型读回，连续核对交接状态和实测余量。已有成品模型无法唯一确定毛坯、装夹和中间状态。
3. 用 `views` 建本序原生投影，保存后在原目录和异目录重新打开。已验证的范围包括简单板件、直套、直肩阶梯轴和带单一原有直通孔的阶梯轴套。可选核对圆周分度、孔心坐标、钻通越程及整面周铣。原生视图仍为未标注的待审工作副本。

详见[工序输入与命令](skills/solidworks-process-drawing/references/operation-input.md)、[适用范围与验证依据](skills/solidworks-process-drawing/references/evidence.md)。实际路线、图纸与日志保存在本机。默认工艺目录为 `%LOCALAPPDATA%\SolidworksProcessDrawing`。

回归验证在仓库根目录分两次运行，两个进程分别加载各自的制图引擎。

```text
python -m unittest discover -s tests
python -m unittest discover -s tests/process
```

## 设计模块

**[下载主分支程序](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)**　·　[制图引擎源码](skills/solidworks-drawing/scripts/engine)　·　[作者 B 站](https://space.bilibili.com/1786140213)

解压后，把一个或多个 `.SLDPRT` 拖到 **`start.cmd`** 上。也可以直接双击它选择零件。首件先确认标注是否随加工内容变化、检验基准和精度。有关时再确认影响范围、加工内容和重要加工面的识别方法。可以直接给本件答案，也可让 Skill 根据你的规则推导后交你确认。同类规则保存在本地。完成后会打开结果目录。原件保留，输出可编辑的 `.SLDDRW`、配套零件和压缩包。

- 使用已安装并可正常运行的 Windows x64 SOLIDWORKS。按 **SOLIDWORKS 2021** 开发，其他版本可调整路径、模板和接口。默认使用 A0 横向第一角投影。
- 首次启动在当前账户下准备 [Python](https://www.python.org/downloads/release/python-31210/)、[NumPy](https://pypi.org/project/numpy/2.2.6/) 和 [pywin32](https://pypi.org/project/pywin32/311/)。文件保存在 `%LOCALAPPDATA%\SolidworksDrawing`。已有 Python 3.10+ 的用户也可运行 `python -m pip install -r requirements.txt`，再运行 `python run.py`。
- 用自己的模板时运行 `start.cmd setup --template "完整路径.drwdot" --frame "完整路径.slddrt"`。切换版本可加 `--sw "完整路径\SLDWORKS.exe"`。英文视图名加 `--language en`。

| 想做什么 | 在解压目录运行 |
|---|---|
| 先看循环如何调整尺寸链，无需 CAD | `start.cmd demo` |
| 用程序从零生成虚构零件并实际出图 | `start.cmd reproduce` |
| 标注前只读识别本件结构 | `start.cmd inspect "零件.SLDPRT"` |
| 查看本机确认的规则 | `start.cmd rules` |
| 按已确认的本件方案出图 | `start.cmd draw "零件.SLDPRT" --out "输出文件夹"` |
| 只读分析装配关系 | `start.cmd assembly "零件.SLDPRT" "装配.SLDASM"` |
| 复核已有图 | `start.cmd audit "零件.SLDPRT" "工程图.SLDDRW"` |

程序从本件的实体和孔向导读取几何，建立关联视图、孔径、分布圆及定位尺寸。排版循环读取实际显示，比较调整前后的压字、孔位追踪、窄段、接链和引线，保留有改善的变化。工艺依据不足时会明确标为**工艺待审**。本地新件仍需机械工程师确认配合、形位公差和工艺要求。

**保密说明**　训练和评审使用的真实图纸、模型属于公司保密资料，无法上传。公司模板、截图和原始提取数据也不随仓库分发。请用自己的本地文件，避免在 Issue、PR 中提交涉密资料。

[安装为 Skill](skills/solidworks-drawing/SKILL.md) · [规则](skills/solidworks-drawing/AGENTS.md) · [提示词与工作方法](skills/solidworks-drawing/references/context-guide.md) · [Word 图解](skills/solidworks-drawing/references/drawing-guide.docx) · [MIT 许可](LICENSE)
