# SOLIDWORKS 自动出图与工程图审查

**简体中文**　|　[English](README.en.md)　　[下载完整项目](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [免 CAD 试用](#try) · [交给 AI 使用](#agent) · [生成第一张图](#native) · [网页操作](#web)

**把三维零件做成可继续编辑的 SOLIDWORKS 工程图，或只读检查手上的图纸。**

比如，箱体有内外两道挡肩，检具只靠内挡肩定位。你可以教 AI 用检具实际接触的面作定向基准。换一个同系列箱体，它会重新找接触面，核对基准顺序和引用这个基准的形位公差。

项目包含三套独立的 AI 制图技能、SOLIDWORKS 原生程序和一个可选的网页工作站。想看实际输出，可先在本机[生成一对关联的练习件和工程图](#native)。手边没有 CAD 时，可在[离线网页](#web)修改加工要求，观察尺寸变化并下载工单。

[![从三维板件到二维标注。五个直径 6.6 的孔合标，直径 86 的分布圆单独量取](docs/practice.svg)](#native)

[公开练习件](skills/solidworks-drawing/scripts/engine/sample_part.py)的标注示意图。运行 `start.cmd reproduce` 可以在本机生成配套的 `.SLDPRT` 和 `.SLDDRW`，打开检查五个孔和分布圆的关联。

[![Windows 安装与回归检查](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)　[基于 SOLIDWORKS 2021 x64 开发](docs/usage.md) · [MIT](LICENSE) · [作者 B 站](https://space.bilibili.com/1786140213)

## 选对出图入口

| 图种 | 从哪里开始 | 重点解决什么 |
|---|---|---|
| [设计图](skills/solidworks-drawing/SKILL.md) | 用零件和相关装配体[出新图](#agent)，或用零件和已有工程图[只读审图](#audit) | 按功能和装夹关系确定基准，核对尺寸链、配合、形位公差、孔系和粗糙度 |
| [工序图](skills/solidworks-process-drawing/SKILL.md) | 用成品模型和工程图[预检粗车](#rough)，或在[网页](#web)选粗车、板材下料 | 根据来料、路线和余量确定本序尺寸，分清哪些特征留到后序 |
| [夹具图](skills/solidworks-fixture-drawing/SKILL.md) | [网页选夹具](#web)，上传零件并核对加工配置与安装面。底板再确认孔表原点 | 底板使用原生孔表，背面沉孔保留孔向导变量。块件按统一基准排尺寸链 |

检具用来定位产品时，选**设计图**。要画检具本身时，选**夹具图**。三套 Skill 都可交给 AI 使用。

产品设计通过技能或本机命令使用。**网页只接粗车、板材下料和夹具**。按手边的环境选择入口。

| 手边有什么 | 可以完成什么 | 得到什么 |
|---|---|---|
| 浏览器 | [打开离线样件](#web)，修改要求、选面、核对尺寸 | 虚构样件的示例工单 |
| Windows 和 SOLIDWORKS | [运行原生练习](#native)，或[检查已有图](#audit) | 关联的 `.SLDPRT` 和 `.SLDDRW`，或审查报告 |
| 再装 Python 和 Node.js，启动工作站 | [预检自己的原件](#web)，核对配置、毛坯或安装面 | 已确认的工单 JSON，默认到此为止 |
| 配齐本地图框、材料库和获授权的 Codex | [开启工位](#workers)，提交已确认的工单 | 核验通过的原生图、配套模型、预览及本件输入 |

## 一次评审，怎样用到下一件？

1. **先找依据。** 首次出图时，AI 结合本件几何和装配，提出加工范围、检验基准及精度方案。你可以直接指定，也可以只给判定规则，等 AI 找到本件对应的面和孔后再确认。
2. **按实体检查。** 从三维孔口清单反查二维标注，才能发现一整组漏掉的孔。底孔、螺纹和沉孔分别判断深度，孔径与分布圆分别量取。
3. **回到图上看结果。** 程序调整尺寸链、箭头和引线，读回 SOLIDWORKS 重建后的实际标注。遇到错绑、测量值改变或新增遮挡时回退。剩余疑点带着要素和依据交给 AI 复核。
4. **把经验变成可复用的判断。** 已确认的规则按产品系列和检验方式保存在本机。新件重新识别几何。反复出现的问题可以写进[自动修正程序](skills/solidworks-drawing/scripts/engine/drawing_loop.py)和[回归用例](tests/engine)，让下一次评审少花时间。

<a id="agent"></a>
## 把出图任务交给 AI

[下载并解压仓库](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)，用 Codex 等能读取本地文件、运行命令的 AI 工具打开项目根目录。让它从 [AGENTS.md](AGENTS.md) 选择 Skill。可以直接复制下面的任务，把文件名和检验条件换成你的实际情况。

```text
请使用 $solidworks-drawing 为 Housing.SLDPRT 出设计图，装配关系见 Unit.SLDASM。
检具用安装面支承、内挡肩定向、主孔定心。先只读分析，指出对应的面和轴线，
列出基准顺序和需要我确认的精度要求。确认后出图，按实体核对孔数、通盲和分布圆。
检查重建后的关联和读图清晰度。交付配套模型与工程图，单列未解决项。
```

<details>
<summary>复制其他任务示例　只读审图、夹具底板、粗车图</summary>

```text
用 $solidworks-drawing 只读审查 Housing.SLDDRW 和 Housing.SLDPRT。
从模型孔口逐个反查图纸，检查漏标、重复、牙深、底孔通盲和分布圆。
按视图给出具体位置和依据，不修改文件。
```

```text
用 $solidworks-fixture-drawing 为 Base.SLDPRT 出夹具底板图。
按实际加工配置核对安装面与孔表原点，跳过压制孔。
用原生孔表，只在背面沉孔的大小栏内把“背面”放在沉孔符号前，保留模型变量。
```

```text
用 $solidworks-process-drawing 根据 Part.SLDPRT 和 Part.SLDDRW 准备粗车图。
先按来料、装夹和已确认的余量核对本序轮廓，列出留给后序的特征。
有歧义的尺寸指出原因，确认后生成本序模型和工程图。
```

</details>

长期安装时将 [skills](skills) 下的三个目录一起复制到工具的技能目录，保留同级关系。夹具入口会调用设计入口中的公共几何引擎。[AI 入口索引](llms.txt) · [本机规则格式](skills/solidworks-drawing/references/local-rules.md)

<a id="try"></a>
## 不装 SOLIDWORKS 也能试

- **想试操作界面**　[下载离线网页](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)，解压后打开 `index.html`。可以改余量、选安装面、下载示例工单。
- **想看程序怎么审图**　解压完整项目，在 Windows x64 上双击 `examples\Try.cmd`。首次需要联网准备独立运行环境，电脑无需预装 Python。已有 Python 3.12 的用户在项目根目录执行 `python run.py demo` 即可，只用标准库。

| 练习 | 应该看到的结果 |
|---|---|
| [三个 M5 孔，只标了两个，还写成攻通](skills/solidworks-drawing/scripts/hole_example.py) | 识别出漏掉的第三孔和两处螺纹深度错误。按独立孔清单重新分组后，三个 Φ4.2 底孔贯穿，M5 牙深仍为 8.5 mm，复核余项为 0 |
| [三段错层尺寸](skills/solidworks-drawing/scripts/loop_example.py) | 排版程序把三段尺寸接成一条链，连续接点从 0 变为 2 |

两项练习使用虚构数据，不打开 CAD。开发者可运行 `python examples/check_holes.py` 获取[结构化审图结果](examples/check_holes.py)，包括原标注问题、修正建议及复核余项。

<a id="native"></a>
## 在 SOLIDWORKS 里生成第一张图

准备 Windows x64、已授权的 SOLIDWORKS 和[完整项目](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)。在项目根目录打开 **Windows 命令提示符**。首次启动会联网下载并校验独立 Python 环境。这个练习无需网页或 AI 账号。

```bat
start.cmd doctor
start.cmd reproduce
```

`doctor` 检查程序和模板路径。`reproduce` 从零建模，生成原生工程图，保存、复开、重建并换目录核对模型引用。成功后终端显示工程图路径，默认位于 `%LOCALAPPDATA%\SolidworksDrawing\examples\Practice-…`。

练习图名为 `Practice-…_工艺待审.SLDDRW`。即使检查通过，也会保留「工艺待审」。这个练习只验证出图与关联，实际生产要求仍由工程师确认。

**打开后看三处。** 五个 Φ6.6 孔能否从同一处标注找全？Φ86 分布圆是否有独立直径尺寸？复开后视图和标注能否追溯到配套零件？[查看练习的验收条件](skills/solidworks-drawing/scripts/run.py)

原生程序基于 **SOLIDWORKS 2021 x64** 开发。设计练习使用横向 A0 第一角投影，可以使用软件随附的对应模板。其他版本可按环境调整。[安装路径、模板和英文视图名设置](docs/usage.md)

还可以试两种[原生孔系练习](skills/solidworks-drawing/references/native-practice.md)。下面两条命令会各建一套零件和工程图。

```bat
start.cmd reproduce --case flange
start.cmd reproduce --case interrupted
```

法兰练习除 8 个孔和分布圆外，还核对外径、中心孔和厚度。缺位孔练习有 6 个理论位置、5 个实孔，可检查缺位处是否被误标为均布。审图报告的 `scope.checked` 列出本次检查的范围，`sizes` 为空表示未执行该类外形尺寸检查。专项检查通过后，配合、公差和技术条件仍需按产品要求审定。

<a id="audit"></a>
### 已有工程图，只读审查

把文件名替换成实际配套的零件和图纸。命令会打印报告路径，有待处理项时返回代码 `3`。若要判断检具定位是否正确，还要给 AI 装夹条件或装配依据。

```bat
start.cmd audit "Housing.SLDPRT" "Housing.SLDDRW"
```

### 用自己的模型新建产品设计图

先查看本机规则，再只读分析。没有装配体时，省去 `--assembly` 及其后的文件名。

```bat
start.cmd rules
start.cmd inspect "Housing.SLDPRT" --assembly "Unit.SLDASM"
```

让 AI 按[首次确认流程](skills/solidworks-drawing/AGENTS.md#首次使用先确认本件方案)提出本件方案，经你确认并保存后再出图。标为「工艺待审」的结果仍需工程师确认。

```bat
start.cmd draw "Housing.SLDPRT" --assembly "Unit.SLDASM" --out "output"
```

<details>
<summary>手头只有 STEP，或只想复算一组配合？</summary>

- 安装可选的 OCP 后，运行 `python run.py step "Part.step"` [只读分析单实体 STEP](skills/solidworks-drawing/references/local-rules.md#只读预判-step)，预查孔、台阶和槽。正式出图时需用原生零件重新绑定实际几何。
- 已经指定配合代号时，可用 `python run.py fit 40 H7/g6` [复算孔轴极限尺寸和间隙](skills/solidworks-drawing/scripts/engine/fit_standard.py)。直径和代号是虚构示例，实际配合由设计要求确定。

</details>

<a id="rough"></a>
### 从成品准备粗车图

在仓库根目录用 `process.cmd` 查看工序规则、只读核对成品资料。没有本版成品图时，命令行预检可省去 `--finished` 及其后的路径。后续按[工序 Skill](skills/solidworks-process-drawing/SKILL.md)核实来料、装夹与余量。

```bat
process.cmd rules
process.cmd rough "Part.SLDPRT" --finished "Part.SLDDRW"
```

<a id="web"></a>
## 网页操作流程

**先在浏览器里试用**　[下载离线演示 ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)，解压后打开 `index.html`，或直接打开完整项目中的 `docs/index.html`。选择「粗车」，把外圆单边余量从 1.5 改成 2 mm。成品外径 Φ148 不变，粗车直径从 Φ151 变为 Φ152。「夹具」示例是一件定位块，可以改选安装面。底板的原生孔表与背面沉孔见[夹具规则](skills/solidworks-fixture-drawing/SKILL.md)。

想试分面留量，把「本件工艺要求」改为「外圆单边留2、内孔单边留1、两端面单边留0.5，粗糙度Ra≤3.2」。应用后，确认单应显示内孔 Φ36、总厚 63 和 Ra≤3.2。[另试同径凸台和通孔留后序](workstation/README.md#intent)。

[![粗车样例。左侧点选法兰外圆，右侧核对单边余量和粗车直径](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)

离线演示使用[三个虚构样件](docs/demo.mjs)。要读取自己的文件，请在装有 SOLIDWORKS 的电脑上继续下面的步骤。

### 1　安装并登录

解压[整个仓库](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip)，保留目录结构。安装 [Python 3.12](https://www.python.org/downloads/) 和 [Node.js 24](https://nodejs.org/)，双击 `workstation\install.cmd`。**记下首次显示的用户名和随机密码**。双击 `workstation\启动工作站.cmd`，打开[本机工作站](http://127.0.0.1:8787/)登录。

### 2　新建任务，拖入文件

在 **新建任务** 选择工序，按本件情况修改预填要求。**恢复默认** 可重新载入建议。粗车和板材下料每次只收一对原件，夹具可一次选择多件。

| 工序 | 每件拖入的文件 | 重点核对 |
|---|---|---|
| 粗车 | 1 个成品 `.SLDPRT` 和 1 张对应的 `.SLDDRW` | 来料、外圆和内孔的单边余量、两端面、轴向基准、后序特征 |
| 板材下料 | 1 个成品 `.SLDPRT` 和 1 张对应的 `.SLDDRW` | 材料、含调整量的成品厚度、实际板厚、切割轮廓和开口 |
| 夹具 | `.SLDPRT` 即可，每批最多 3 件，可附 `.SLDDRW` | 加工配置、安装面、接触面、定位基准，底板还要核对孔表原点 |

粗车和下料可分两次选文件。成品图和模型可以不同名，预检会读取原生引用。重复选模型、重复选工程图或引用不对应时，按页面提示替换文件。

**毛坯情况** 为必填项，初始选中 **使用默认毛坯**。有特定来料时，粗车可填写实际规格和已加工面，下料可直接填板厚。第二步单列显示采用的毛坯和依据，默认勾选 **确认毛坯**。要改时取消勾选，修改并应用，再核对结果。

粗车和下料默认取模型自定义属性「图号」。零件文件名以图号开头，追加名称时中间留一个空格。现有 W 图规则把图号首位的 0 换成 W。

夹具的 **技术要求** 每行填一条，标题自动添加。可点 **从工程图读取** 提取条目，核对后点 **设为默认**，下次新建任务沿用。未匹配到专用件型时先给通用预设。

<details>
<summary>截图　夹具上传后，工艺要求和技术条目分别预填</summary>

![夹具任务的预填内容和预检按钮](docs/web-upload.png)

</details>

### 3　预检加工面

点 **预检加工面**。拖动旋转，滚轮缩放，点 **半切** 看内部。可直接点模型表面，也可从列表选面。只改例外面，检查本序尺寸和最终要求是否一致。修改文字、材料等信息后按提示点 **应用要求** 或 **重新核对**。

**先核对这道工序实际要加工的面。** 在下料练习里填「板厚 8，四个通孔禁止切割」，确认单应为切割 0 个、留后序 4 个。换成「板厚 8，四个通孔切到位后由钳工去毛刺」，本序应切 4 个。工位按确认后的面和尺寸执行。工程师可以在这里修改，修改后重新确认毛坯即可。

网页按中文工艺规则提出建议。遇到无法确定位置或做法的面，保留原话并显示「请选择」。可以逐面选，也可以统一设置整组。轮廓放量、预孔和引孔需要先提供符合本序几何的配套文件。更多[可粘贴示例和核对方法](workstation/README.md#intent)。

以粗车预设为例，正常单边留 1.5 mm，调质件单边留 2 mm。相邻外圆直径差 4 mm，单边台阶高差为 2 mm。按本预设，单边高差不超过 2.3 mm 的小台阶留到后序，粗车沿较大外圆走直。若较大外圆单边留 1.5 mm，较小外圆处实际剩余 3.5 mm。确认单里已经计入这 2 mm，工位不再加一遍。此例只说明本项目的粗车预设，实际生产按本件工艺执行。

下面用 [原生练习件](#native) 走夹具流程。选取 `Practice-*.SLDPRT`，若图号和材料为空，练习可填 `000742` 和 `45`。选 `Z = 0 mm` 的大平面为安装面，点 **完成选面**。点右侧蓝色面名可转到该面，橙色高亮便于确认。实际工单按本件工艺确定。

![练习件安装面高亮，右侧显示安装面 Ra 3.2、其余加工面 Ra 6.3](docs/web-face.png)

### 4　逐件确认，领取结果

在最终确认窗口核对本件输入和逐面结果，有误点 **修改本件**。夹具多件时可点 **下一件**，尚未确定的可选 **本件暂不提交**。只勾选本次确认要交的工单。

- **本机预检**　点 **确认工单 → 下载确认工单**，浏览器保存 `工艺确认单.json`。这是默认模式，流程在此结束。
- **正式工位**　点 **提交出图 → 确认提交**。打开 **任务管理 → 已完成 → 查看图纸** 或 **图纸与评价**，先看预览，再下载配套零件和工程图。展开 **原始文件、工艺输入与预览** 可追溯输入。启用前请阅读[工位执行权限和资源配置](workstation/README.md#启用正式工位)。
- **中途离开**　到 **任务管理 → 待处理资料 → 继续核对** 恢复预检。未完成的任务可查看详情和原因，在可编辑时点 **修改资料**。
- **出图遇到问题**　可恢复的接口故障或可修正的图面问题，时间足够时由原工位自动处理一次，沿用原单和原截止时间。工位不会自行替换材料、毛坯或已确认的加工要求。

<details>
<summary>截图　下载前最后核对图号、版本、加工配置、安装面、基准和孔标注</summary>

<img src="docs/web-confirm.png" alt="本机确认工单的逐件核对窗口" width="550">

</details>

<a id="workers"></a>
## 启用网页派单

正式工位能以运行账号的权限执行生成的代码，并通过所配置的模型服务处理任务资料。请在获授权的专用 Windows 账号下使用。先按[模板清单](workstation/README.md#启用正式工位)配置 `workstation-data\forms.json`，接入本机模板、材料库、人员与日期预设。登录自己的 Codex，替换下面的路径并重启工作站。

```bat
.venv\Scripts\python.exe workstation\setup.py --check-forms
.venv\Scripts\python.exe workstation\setup.py --codex "C:\Tools\codex.exe" --enable-codex-workers --accept-local-execution
```

先运行第一条命令，按提示补齐缺失资源，再执行第二条。图框文件命名、属性页和人员预设见[工作站说明](workstation/README.md#启用正式工位)。公开包不带生产档案，实际来料可随单填写，也可[配置本地历史工艺卡](workstation/README.md#可选的历史工艺卡)。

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
