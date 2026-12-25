# SOLIDWORKS 自动出图工作站

**简体中文**　|　[English](README.en.md)　　[下载完整项目](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [离线演示 ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip) · [网页操作](#web) · [原生出图](#native) · [作者 B 站](https://space.bilibili.com/1786140213)

[![Windows 安装与回归检查](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)　[SOLIDWORKS 2021 x64](docs/usage.md) · [MIT](LICENSE)

**把三维零件做成工程师能继续修改的 SOLIDWORKS 工程图。** 程序读取模型和加工配置，按工序预填要求。工程师核对加工面、基准和例外项，程序创建原生视图与标注，重建后再检查实际关联和排版。

- **按用途出图。** 产品设计保留功能尺寸与检验关系。粗车考虑余量和后序特征，板材下料考虑厚度和切割轮廓。夹具按加工配置选面，区分底板孔表和块件尺寸链。
- **让标注跟着模型走。** 孔径、分布圆、中心线和尺寸关联真实几何。背面沉孔在原生孔表的大小格内表达，保留孔向导变量。
- **能修的自动修。** 检查孔系是否漏标、底孔是否贯穿、尺寸链是否错层，以及窄段箭头和数字是否拥挤。可判定的项目自动调整并读回，缺少工艺依据的项目留给工程师确认。

[![粗车样例。左侧点选法兰外圆，右侧核对单边余量和粗车直径](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)

## 先选一种试法

| 想做什么 | 需要准备 | 可以看到什么 |
|---|---|---|
| [直接体验网页](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip) | 解压演示包，用新版浏览器打开 `index.html` | 三种虚构件，可旋转、选面、改要求、下载示例工单 |
| [生成第一张工程图](#native) | 完整项目、Windows x64、已授权的 SOLIDWORKS | 自动建练习件，得到原生 `.SLDPRT` 和 `.SLDDRW` |
| [用自己的文件做预检](#web) | 再装 Python 3.12、Node.js 24 | 登录工作站，读模型、核对工艺、下载确认单 |
| [网页派单出图](#workers) | 配置自己的工艺模板、材料库、签署信息和已登录的 Codex | 分配工位，验收后从任务管理下载模型、工程图和预览 |

**离线试一遍**　打开演示包里的 `index.html` 或完整项目里的 `docs/index.html`，选择「粗车」，展开外圆，把单边余量从 1.5 改成 2 mm。成品外径 Φ148，粗车直径随之从 Φ151 变成 Φ152。切换到「夹具」试着改选安装面。离线版从选面开始，使用[代码生成的样件](docs/demo.mjs)。

<a id="web"></a>
## 网页操作流程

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

<a id="native"></a>
## 用 SOLIDWORKS 生成第一张工程图

在完整项目根目录打开 **Windows 命令提示符**。首次启动会联网下载并校验独立 Python 环境。无需先安装网页或登录 AI 账号。

```bat
start.cmd doctor
start.cmd reproduce
```

`doctor` 检查程序和模板路径。`reproduce` 从零建立带有中心孔和一圈等分孔的虚构零件，检查孔数、孔径、分布圆和排版，保存后复开、重建、换目录复查。成功后终端会显示工程图路径，默认位于 `%LOCALAPPDATA%\SolidworksDrawing\examples\Practice-…`。

开发基于 **SOLIDWORKS 2021 x64**。设计示例使用横向 A0 第一角投影，可用随软件安装的对应模板。其他版本和英文视图名见[路径、模板和语言设置](docs/usage.md)。没有 CAD 时可运行 `start.cmd demo` 试尺寸链排版。

### 换成自己的设计件

```bat
start.cmd inspect "part.SLDPRT"
start.cmd rules
start.cmd draw "part.SLDPRT" --out "output"
```

先只读分析，再按[首次确认流程](skills/solidworks-drawing/AGENTS.md#首次使用先确认本件方案)明确加工范围、检验装夹、基准和精度。规则保存在本机。同类件重新识别实际要素，遇到例外再核对。标有「工艺待审」的文件须经工程师复核。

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

欢迎用虚构件提交可复现的问题或改进。

本项目使用内部保密资料训练。
