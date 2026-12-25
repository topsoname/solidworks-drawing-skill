# SOLIDWORKS 自动出图工作站

**从三维零件到可编辑的工程图。** 设计图、粗车图、板材下料图和工装夹具图分开处理。工作站预填工艺要求，点选三维表面即可核对余量、基准和加工范围。

[下载完整项目 ZIP](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [下载离线演示 HTML](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/index.html) · [安装工作站](workstation/README.md) · [作者 B 站](https://space.bilibili.com/1786140213) · [MIT](LICENSE)

[![Windows 安装与回归检查](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)

[![离线演示中的虚构法兰。选中外圆后，右侧显示成品直径、单边余量和粗车直径](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/index.html)

## 先动手试一下

**没有 CAD 也能试。** 下载后用新版浏览器打开 [docs/index.html](docs/index.html)。拖动法兰，点选外圆，把单边余量从 1.5 改成 2 mm，看看 Φ148 的粗车直径如何从 Φ151 更新为 Φ152。再切到「夹具」，试着改选安装面。三个虚构样件都可以导出示例工单。整个演示在浏览器内运行，不收文件、不连接服务器。

**想生成一张真正的工程图？** 在装有 SOLIDWORKS 的 Windows 电脑上解压完整仓库，打开解压目录，在命令提示符运行下面的命令。

```bat
start.cmd reproduce
```

程序使用本机 SOLIDWORKS 创建虚构零件、生成原生 `.SLDDRW`，再复开、重建、换目录复核关联。首次启动需要联网准备 Python 环境。按 **SOLIDWORKS 2021 x64** 开发，其他版本可按本机环境调整路径、模板和接口。自己的零件可拖到 `start.cmd`，或先用 `start.cmd inspect "零件.SLDPRT"` 只读查看。

## 用自己的文件

| 场景 | 准备的文件 | 入口与结果 |
|---|---|---|
| 产品设计 | 一个或多个 `.SLDPRT`，可结合装配核对 | [设计出图](skills/solidworks-drawing/SKILL.md)生成关联工程图，按实际显示复核尺寸链、孔系和标注 |
| 粗车 | 成品零件和对应工程图 | [工艺工作站](workstation/README.md)核对内外圆、两端面、留量、小台阶、锥面及后序特征 |
| 板材下料 | 成品零件和对应工程图 | [工序程序](skills/solidworks-process-drawing/SKILL.md)核对板厚、开口和切割轮廓 |
| 夹具零件 | 只需 `.SLDPRT`，可另给工程图提取技术条目 | [夹具出图](skills/solidworks-fixture-drawing/SKILL.md)识别配置与加工面，底板采用原生孔表，背面沉孔保留在表格尺寸中 |

网页端需要 **Python 3.12 和 Node.js 24**。双击 `workstation\install.cmd`，记下本机生成的账号和密码，再双击 `workstation\启动工作站.cmd`。默认只在本机预检、编辑和下载工单。要让工位执行出图，请按[正式工位配置](workstation/README.md#启用正式工位)接入自己的工艺模板、材料库和已登录的 Codex。设计入口可独立使用。

首次出图要确认加工范围、检验装夹、基准和精度要求。只给规则时，先对本件推导，再确认具体结果。同类规则保存在本机。未核准的图保留待审状态，交付生产前由工程师确认。

## 代码从哪里看

| 我想了解 | 源码 |
|---|---|
| 网页怎样预填工艺要求、识别夹具和读取图纸条目 | [网页](workstation/public) · [工艺解析](workstation/public/instructions.mjs) · [原生条目读取](workstation/cad/fixture_technical.py) |
| 怎样分配工位、调用 CAD 和复核交付 | [调度](workstation/lib/scheduler.mjs) · [独立会话](workstation/cad) · [交付检查](workstation/lib/native.mjs) |
| 怎样处理孔系、背面沉孔、对齐和避让 | [夹具引擎](skills/solidworks-fixture-drawing/scripts/engine) · [孔表原生字段](skills/solidworks-fixture-drawing/scripts/engine/factory_table_pm.py) · [排版循环](skills/solidworks-drawing/scripts/engine/drawing_loop.py) |
| 怎样把评审意见变成可复用的判断 | [工作方法](AGENTS.md) · [设计规则](skills/solidworks-drawing/AGENTS.md) · [夹具复核](skills/solidworks-fixture-drawing/references/loop.md) · [提示词](skills/solidworks-drawing/references/context-guide.md) · [图解](skills/solidworks-drawing/references/drawing-guide.docx) |
| 如何自行复现 | [安装与命令](docs/usage.md) · [Windows 检查流程](.github/workflows/clean-install.yml) · [测试](tests) |

## 数据与授权

训练和评审用的公司图纸、模型属于保密资料，无法上传。仓库也不分发企业模板、生产截图、审批记录、账号和密钥。演示中的几何由[公开代码](docs/demo.mjs)生成。安装和使用公开样例无需华途、内网共享盘或私有会话。请只使用有权处理的文件，并按所在单位要求决定是否启用联网模型服务。

代码采用 [MIT 许可证](LICENSE)。欢迎贡献能复现问题的虚构几何、预期标注和测试。请勿在 Issue、PR 或日志里提交生产数据。

Native SOLIDWORKS drawing tools for design, turning, sheet cutting and fixture parts. [Download the offline demo](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/index.html) and open it locally. Native CAD generation requires Windows and a licensed SOLIDWORKS installation.
