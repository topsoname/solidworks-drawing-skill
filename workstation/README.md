# 工艺出图工作站

[返回项目](../README.md) · [离线演示 ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip) · [本地资源清单](resources/forms.example.json)

| 想做什么 | 所需环境 |
|---|---|
| 旋转虚构样件、选面、修改要求、下载示例工单 | 下载并打开 `docs/index.html`，无需安装 |
| 安装网页、登录、管理账号和个人预设 | Windows x64、Python 3.12、Node.js 24 |
| 读取实际零件、识别配置、查看三维和配套图、提取技术条目、下载确认工单 | 再加可正常使用的 SOLIDWORKS 2021 |
| 网页提交工单让程序执行出图 | 再加自己的原生工艺图框、属性页、材料库及单独授权的 Codex 工位 |
| 直接试原生出图 | 仓库根目录运行 `start.cmd reproduce`，可使用 SOLIDWORKS 随附的国标模板，独立于网页 |

## 安装和登录

1. 解压完整仓库到可写的本地目录。保留 `skills`、`tools` 和 `workstation` 的相对位置。
2. 安装 [Python](https://www.python.org/downloads/) 和 [Node.js](https://nodejs.org/)，重新打开终端。双击 `workstation\install.cmd`。安装器创建独立 Python 环境，运行时从本仓库源码建立工作副本。
3. 首次安装只显示一次随机密码。记下本机管理员名和密码。双击 `workstation\启动工作站.cmd`，或在仓库根目录运行 `node workstation/server.mjs`。默认访问 [本机工作站](http://127.0.0.1:8787/)。
4. 初始模式全天开放本机预检。工单确认后下载 JSON，网页不派单。运行服务器的终端可用 Ctrl+C 停止服务。重新安装前先等工单结束并停服。

也可以从仓库根目录的命令提示符手动安装。Python 入口使用运行安装器的同一个解释器。

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.venv\Scripts\python.exe -B -X utf8 workstation\setup.py --admin operator --port 8787
node workstation\server.mjs
```

添加普通用户用 `.venv\Scripts\python.exe workstation\setup.py --add-user "operator2"`。重跑安装保留账号、规则、端口、工位编号及本机配置。切勿向他人发送 `accounts.json`。默认只监听本机，安装器不会自动打开防火墙或绑定公网。

## 交一份工单

- **粗车或板材下料**　每件一份成品零件和对应工程图，最多五件。原生引用用于核对配对关系。预填要求可改，面有例外时在三维预览上点选该面。粗车逐一确认单边留量，板材下料确认板厚与轮廓。
- **夹具**　最多三件。只交零件即可预检，配置有歧义时核实具体工序。识别出块件、墩子和底板时按各自规则填入建议，其他件仍有可编辑的通用预设。
- **夹具技术要求**　只填条目，图上标题由程序统一添加。允许另选关联工程图，程序只读提取原生属性及技术注释。不同来源相互冲突或图号配对不唯一时，核对受影响的一件。图片中的文字不作为已确认条款。
- **核对**　在预览上旋转、半切、修改加工面或基准，保存后检查每件确认单。用自己的工艺范围和模板预设替换样例值。

## 本机目录

第一次启动会在仓库根目录创建 `workstation-data`。可在安装和运行前设置相同的 `DRAWING_PORTAL_HOME` 绝对路径以隔离数据。源代码旁的 `workstation/frozen` 存放安装快照，`workstation/jobs` 存放单件工作区，`workstation/references` 可放自己有权使用的同类异件参考。不要将这些目录或账号、日志、任务数据库提交到 Git。

- `cad.json` 默认为 `{}`，自动查找 SOLIDWORKS 2021。多版本环境按需填写 `solidworks`、`template`、`part_template`、`frame`、`standard` 的绝对路径。英文视图填写 `"language": "en"`。这些字段只作用于工作站的 CAD 会话。
- `forms.json` 在本机保存材料和模板配置。首次生成自 [forms.example.json](resources/forms.example.json)。安装器重新运行时会更新模板引用。请使用本地可直接读取、有权使用的资源。
- `output/工艺图`、`output/夹具图` 是默认输出位置。每件独立存放。未通过检查的工单可能留有输入与失败说明，只有通过核验的输出可按完成件领取。

## 启用正式工位

**仅在受控的专用 Windows 账号下启用。** 工位会通过已登录的 Codex 处理工单、预览和任务资料，且能够在该账号权限下执行生成的本机代码，无逐次审批。先取得处理资料的许可，确认模型服务、网络与数据保留符合单位要求。安装网页不会自动启用此模式。无需填写 DeepSeek 密钥或提供原作者的账号与对话。

按 `forms.json` 中的 `root` 组织资源。默认名称如下。其他命名可改 `pattern`，其中 `{size}` 对应 A 后的数字。

```text
C:/CAD/forms/
  文件模板/     A4ME.drwdot    A3ME.drwdot    零件.prtdot
  图纸格式/     A4ME.slddrt    A3ME.slddrt
  文档属性/     drawing.sldstd
  自定义属性/   工程图属性.drwprp
  materials.sldmat
```

如使用独立菜单目录，将 `menu` 指向该目录，放置 `工艺图纸`、`图纸格式` 和 `自定义属性/工艺图属性.drwprp`。标准、零件模板和材料库按真实文件名配置。需要更大图幅时补相应文件。用原生属性链接维护图号、版本、名称、比例、图类、设计、工艺、标准化、批准人员与对应日期，夹具还要核实材质。人员优先取明确配置，再读取属性页默认值，日期使用同一新建日。图签字段名和检查条件见 [交付校核](lib/native.mjs) 与 [夹具校核](lib/fixture-verify.mjs)。

先登录自己的 Codex，并把命令中的路径改为本机可执行文件。下面两条命令分别用于显式启用和恢复预检模式。更改后重启服务器。

```bat
.venv\Scripts\python.exe workstation\setup.py --codex "C:\Tools\codex.exe" --enable-codex-workers --accept-local-execution
```

```bat
.venv\Scripts\python.exe workstation\setup.py --prepare
```

五个工序工位和三个夹具工位按类型隔离。公开版为每份工单建立新会话，工作资料来自本次工单和随安装创建的代码快照。工位数量与同时运行的 CAD 实例数分别控制。正式派单按北京时间的班次和额度运行，默认时段可在 [store.mjs](lib/store.mjs) 中查看。原生预检、出图、复开验证分开记录。一小时上限从开始出图计算。

## 排查

| 现象 | 首先检查 |
|---|---|
| 浏览器显示空白 | 完整版从本机服务打开。直接双击只适用于 `docs/index.html` |
| 登录成功，实际模型读不到 | 用 `start.cmd doctor` 检查设计入口，另查工作站的 `cad.json`、本机 SOLIDWORKS 版本、授权、模型配置及引用 |
| 已导出确认单但没有工程图 | 预检模式只导出确认单。正式派单须先完成上面的工位配置 |
| 标题栏或孔表未通过 | 核实原生链接、图框名和人员预设。背面沉孔在原生大小格中保留参数与“背面”前缀 |
| 升级后网页仍使用旧程序 | 停服后重跑 `setup.py` 重新建立工作副本。不要修改运行中的快照 |

[无 CAD 安装自检](../tools/check_workstation.py)在临时目录验证安装、重复安装、本机登录、工位分组和技术要求预设。真实模型、模板、CAD 授权与模型服务需在使用方环境验收。
