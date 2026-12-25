# SOLIDWORKS 自动出图与工程图审查

**简体中文**　|　[English](README.en.md)　　[下载完整项目](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [交给 AI 使用](#agent) · [生成第一张图](#native) · [网页操作](#web)

**让 AI 根据模型、装配关系和你的工程要求，生成符合设计、加工和检验需要的图纸。**

同一个箱体有两侧挡肩，检具只靠内侧定位。模型能告诉你两面在哪里，工程师知道哪一面决定精度。把这条规则告诉 AI，它就能在新零件上重新找出接触面，核对基准顺序和引用它的形位公差。换一套检具，还可以换一套规则。

项目提供三套 **AI Agent Skills**、SOLIDWORKS 原生出图程序和一个网页工作站。可以从三维转二维开始，也可以拿一张已有的工程图，先查漏标、错标和难读的地方。

[![从三维板件到二维标注。五个直径 6.6 的孔合标，直径 86 的分布圆单独量取](docs/practice.svg)](#native)

[公开练习件](skills/solidworks-drawing/scripts/engine/sample_part.py)的标注示意图。运行 `start.cmd reproduce` 可以在本机生成配套的 `.SLDPRT` 和 `.SLDDRW`，打开检查五个孔和分布圆的关联。

[![Windows 安装与回归检查](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)　[基于 SOLIDWORKS 2021 x64 开发](docs/usage.md) · [MIT](LICENSE) · [作者 B 站](https://space.bilibili.com/1786140213)

## 选对出图入口

| 交付对象 | 你提供的依据 | AI 和程序重点处理 |
|---|---|---|
| [产品设计图](skills/solidworks-drawing/SKILL.md) | 零件、可用的装配体、功能与检验要求 | 从配合和装夹关系推导基准，核对尺寸链、配合、形位公差、孔系和粗糙度 |
| [工序图](skills/solidworks-process-drawing/SKILL.md) | 来料、成品资料、工序路线与余量 | 还原本序加工后的形状和尺寸，区分本序要加工的特征和留给后序的特征 |
| [工装夹具零件图](skills/solidworks-fixture-drawing/SKILL.md) | 加工配置、安装与接触面、车间制图要求 | 识别有效孔系，按工艺选孔表或尺寸链。背面沉孔可以在原生孔表中保留孔向导变量 |

三套 Skill 可以直接交给 AI 使用。**网页目前开放粗车、板材下料和夹具**，设计出图和设计审查从设计 Skill 或命令行进入。

## 一次评审，怎样用到下一件？

1. **先找依据。** 首次出图时，AI 结合本件几何和装配，提出加工范围、检验基准及精度方案。你可以直接指定，也可以只给判定规则，等 AI 找到本件对应的面和孔后再确认。
2. **按实体检查。** 从三维孔口清单反查二维标注，才能发现一整组漏掉的孔。底孔、螺纹和沉孔分别判断深度，孔径与分布圆分别量取。
3. **回到图上看结果。** 程序调整尺寸链、箭头和引线，读回 SOLIDWORKS 重建后的实际标注。遇到错绑、测量值改变或新增遮挡时回退。剩余疑点带着要素和依据交给 AI 复核。
4. **把经验变成可复用的判断。** 已确认的规则按产品系列和检验方式保存在本机。新件重新识别几何。反复出现的问题可以写进[自动修正程序](skills/solidworks-drawing/scripts/engine/drawing_loop.py)和[回归用例](tests/engine)，让下一次评审少花时间。

<a id="agent"></a>
## 把一个设计任务交给 AI

[下载并解压仓库](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)，在能读取本地文件、运行命令的 AI 工具里打开项目根目录。让它从 [AGENTS.md](AGENTS.md) 选择 Skill。把下面的文件名和检验条件换成你的实际情况。

> 请使用 `$solidworks-drawing` 为 `Housing.SLDPRT` 出设计图，装配关系见 `Unit.SLDASM`。检具用安装面支承、内挡肩定向、主孔定心。先只读分析，指出本件对应的面和轴线，列出基准顺序和需要我确认的精度要求。确认后出图，按实体复核漏孔、通盲和分布圆，再检查重建后的关联和读图清晰度。交付配套模型与工程图，单列未解决项。

只想审图时，给出模型和已有工程图，说明「只读审查，不修改文件」。长期安装时将 [skills](skills) 下的三个目录一起复制到工具的技能目录，保留同级关系。夹具入口会调用设计入口中的公共几何引擎。[AI 入口索引](llms.txt) · [本机规则格式](skills/solidworks-drawing/references/local-rules.md)

## 没有 SOLIDWORKS，先试两个判断

在完整项目根目录用 Python 3.12 运行，无需安装第三方包。

```sh
python examples/check_holes.py
python run.py demo
```

- **这组三个孔标对了吗？** [审图示例](examples/check_holes.py)故意漏掉第三孔，还把前两个孔标成攻通。检查程序会找出漏孔与两处不符。根据独立孔清单重新分组后，三个孔的 Φ4.2 底孔贯穿，M5 牙深仍为 8.5 mm。再次检查得到 `remaining_issues: []`。
- **三段尺寸能排成一条链吗？** [排版示例](skills/solidworks-drawing/scripts/loop_example.py)把三段错层尺寸交给实际排版程序，连续接点从 0 变为 2。两个例子都在内存中运行，不写 CAD 文件。

<a id="native"></a>
## 在 SOLIDWORKS 里生成第一张图

准备 Windows x64、已授权的 SOLIDWORKS 和[完整项目](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)。在项目根目录打开 **Windows 命令提示符**。首次启动会联网下载并校验独立 Python 环境。这个练习无需网页或 AI 账号。

```bat
start.cmd doctor
start.cmd reproduce
```

`doctor` 检查程序和模板路径。`reproduce` 从零建模，生成原生工程图，保存、复开、重建并换目录核对模型引用。成功后终端显示工程图路径，默认位于 `%LOCALAPPDATA%\SolidworksDrawing\examples\Practice-…`。

**打开后看三处。** 五个 Φ6.6 孔能否从同一处标注找全？Φ86 分布圆是否有独立直径尺寸？复开后视图和标注能否追溯到配套零件？[查看练习的验收条件](skills/solidworks-drawing/scripts/run.py)

原生程序基于 **SOLIDWORKS 2021 x64** 开发。设计练习使用横向 A0 第一角投影，可以使用软件随附的对应模板。其他版本可按环境调整。[安装路径、模板和英文视图名设置](docs/usage.md)

### 换成自己的零件

先读取已有规则并只读分析。没有装配体时省去 `--assembly` 和后面的文件名。

```bat
start.cmd rules
start.cmd inspect "Housing.SLDPRT" --assembly "Unit.SLDASM"
```

按[首次确认流程](skills/solidworks-drawing/AGENTS.md#首次使用先确认本件方案)在 Skill 中确认并保存本件方案后，再执行出图。也可以单独用 `audit` 审查已有图纸。

```bat
start.cmd draw "Housing.SLDPRT" --assembly "Unit.SLDASM" --out "output"
start.cmd audit "Housing.SLDPRT" "Housing.SLDDRW"
```

`audit` 的两个路径应指向实际配套的模型和工程图。标为「工艺待审」的结果仍需工程师确认。

<a id="web"></a>
## 网页操作流程

**先在浏览器里试用**　[下载离线演示 ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)，解压后打开 `index.html`，或直接打开完整项目中的 `docs/index.html`。选择「粗车」，把外圆单边余量从 1.5 改成 2 mm。成品外径 Φ148 不变，粗车直径从 Φ151 变为 Φ152。切换到「夹具」可以改选安装面。

[![粗车样例。左侧点选法兰外圆，右侧核对单边余量和粗车直径](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)

离线演示使用[代码生成的三个样件](docs/demo.mjs)，可选面、修改要求、下载示例工单。要读取自己的文件，请继续安装本机工作站。默认模式可以下载确认工单，生成图纸需另行[启用正式工位](#workers)。

### 1　安装并登录

解压[整个仓库](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)，保留目录结构。安装 [Python 3.12](https://www.python.org/downloads/) 和 [Node.js 24](https://nodejs.org/)，双击 `workstation\install.cmd`。**记下首次显示的用户名和随机密码**。双击 `workstation\启动工作站.cmd`，打开[本机工作站](http://127.0.0.1:8787/)登录。

### 2　新建任务，拖入文件

在 **新建任务** 选择工序。预填内容可以直接修改，也可点 **恢复默认**。批量导入后点某一件的 **改要求**，只改这一件。

| 工序 | 每件拖入的文件 | 重点核对 |
|---|---|---|
| 粗车 | 成品 `.SLDPRT` 和 `.SLDDRW`，每批最多 5 件 | 外圆、内孔、两端面余量，基准端面，后序加工特征 |
| 板材下料 | 成品 `.SLDPRT` 和 `.SLDDRW`，每批最多 5 件 | 材料、可用板厚、切割轮廓、开口和保留孔 |
| 夹具 | `.SLDPRT` 即可，每批最多 3 件，可附 `.SLDDRW` | 加工配置、安装面、接触面、定位基准，底板还要核对孔表原点 |

成品图和模型可不同名。系统自动配对，有歧义时在下拉框选对应文件。点 **保留已配对项** 可以先做配齐的零件。

粗车和下料默认取模型自定义属性「图号」。零件文件名以图号开头，追加名称时中间留一个空格。现有 W 图规则把图号首位的 0 换成 W。

夹具的 **技术要求** 每行填一条，标题自动添加。可点 **从工程图读取** 提取条目，核对后点 **设为默认**，下次新建任务沿用。未匹配到专用件型时先给通用预设。

<details>
<summary>截图　夹具上传后，工艺要求和技术条目分别预填</summary>

![夹具任务的预填内容和预检按钮](docs/web-upload.png)

</details>

### 3　预检加工面

点 **预检加工面**。拖动模型旋转，滚轮缩放，点 **半切** 看内部。选择模型表面或右侧面列表，再对照该面的加工要求。修改文字、材料等信息后按页面提示点 **应用要求** 或 **重新核对**。

下面用 [原生练习件](#native) 走夹具流程。选取 `Practice-*.SLDPRT`，若图号和材料为空，练习可填 `000742` 和 `45`。选 `Z = 0 mm` 的大平面为安装面，点 **完成选面**。点右侧蓝色面名可转到该面，橙色高亮便于确认。实际工单按本件工艺确定。

![练习件安装面高亮，右侧显示安装面 Ra 3.2、其余加工面 Ra 6.3](docs/web-face.png)

### 4　逐件确认，领取结果

点 **下一件** 核对其余零件。尚未确定的可选 **本件暂不提交**。在确认窗口逐件检查实际提交内容，有错点 **修改本件**，确认无误后逐件勾选。

- **本机预检**　点 **确认工单 → 下载确认工单**，浏览器保存 `工艺确认单.json`。这是默认模式，流程在此结束。
- **正式工位**　点 **提交出图 → 确认提交**。打开 **任务管理 → 已完成 → 查看图纸** 或 **图纸与评价**，先看预览，再下载配套零件和工程图。展开 **原始文件、工艺输入与预览** 可追溯输入。启用前请阅读[工位执行权限和资源配置](workstation/README.md#启用正式工位)。
- **中途离开**　到 **任务管理 → 待处理资料 → 继续核对** 恢复预检。未完成的任务可查看详情和原因，在可编辑时点 **修改资料**。

<details>
<summary>截图　下载前最后核对图号、版本、加工配置、安装面、基准和孔标注</summary>

<img src="docs/web-confirm.png" alt="本机确认工单的逐件核对窗口" width="550">

</details>

<a id="workers"></a>
## 启用网页派单

正式工位能以运行账号的权限执行生成的代码，并通过所配置的模型服务处理任务资料。请在获授权的专用 Windows 账号下使用。先按[模板清单](workstation/README.md#启用正式工位)配置 `workstation-data\forms.json`，接入本机模板、材料库、人员与日期预设。登录自己的 Codex，替换下面的路径并重启工作站。

```bat
.venv\Scripts\python.exe workstation\setup.py --codex "C:\Tools\codex.exe" --enable-codex-workers --accept-local-execution
```

恢复本机预检时，运行 `.venv\Scripts\python.exe workstation\setup.py --prepare` 后重启。默认服务只监听本机。

## 源码与复现

| 从哪里开始 | 代码和规则 |
|---|---|
| 三套可独立调用的 Skill | [产品设计](skills/solidworks-drawing/SKILL.md) · [工序图](skills/solidworks-process-drawing/SKILL.md) · [工装夹具](skills/solidworks-fixture-drawing/SKILL.md) |
| 网页、工艺预填和三维选面 | [前端](workstation/public) · [工艺解析](workstation/public/instructions.mjs) · [夹具预设](workstation/public/fixture-profile.mjs) · [技术要求读取](workstation/cad/fixture_technical.py) |
| 原生出图和自查修复 | [排版循环](skills/solidworks-drawing/scripts/engine/drawing_loop.py) · [原生孔表](skills/solidworks-fixture-drawing/scripts/engine/factory_table_pm.py) · [夹具复核](skills/solidworks-fixture-drawing/references/loop.md) |
| 工位和交付 | [调度](workstation/lib/scheduler.mjs) · [CAD 会话](workstation/cad) · [交付校核](workstation/lib/native.mjs) · [安装与排错](workstation/README.md) |
| 开发与验证 | [工作方法](AGENTS.md) · [制图图解](skills/solidworks-drawing/references/drawing-guide.docx) · [本机复现](docs/usage.md) · [Windows 测试](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml) |

GitHub 的 Windows 测试覆盖启动、安装、登录、网页表单和离线工单下载。在已装好工作站和 SOLIDWORKS 的电脑上，运行 `.venv\Scripts\python.exe tools\check_native.py`，即可用临时样件核对出图、六个通孔、模型引用、预览和工作站读回。[复现步骤](docs/usage.md#复现网页和原生读回)

## 有哪条审图意见，你已经提了很多次？

欢迎[提交一个可复现的例子](https://github.com/topsoname/solidworks-drawing-skill/issues/new?template=drawing-case.md)。用虚构尺寸说明零件怎么装夹、图上现在怎么标、按什么条件应该换一种标法。再给一个**不该套用这条规则**的反例，就能帮助开发者把它写成可检验的改进。

本项目使用内部保密资料训练。
