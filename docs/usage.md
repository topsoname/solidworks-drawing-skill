# 本地复现与命令

[项目首页](../README.md) · [工艺工作站](../workstation/README.md) · [制图与复核规则](../AGENTS.md)

## 从虚构件开始

Windows 命令提示符切换到完整仓库根目录。常用设计入口 `start.cmd` 会在本机账户下准备运行环境。也可使用已经装好 [requirements.txt](../requirements.txt) 的 Python 3.12，以 `python run.py` 代替 `start.cmd`。

| 目的 | 命令 |
|---|---|
| 不启动 CAD，检查错误孔标注、复核修正结果并运行尺寸链排版 | `start.cmd demo` |
| 检查安装、模板及依赖 | `start.cmd doctor` |
| 创建练习件、原生出图、复开和换目录核对 | `start.cmd reproduce` |
| 对自己的模型做只读提取 | `start.cmd inspect "零件.SLDPRT"` |
| 只读分析本件装配接口 | `start.cmd assembly "零件.SLDPRT" "装配.SLDASM"` |
| 查看已确认的规则 | `start.cmd rules` |
| 按确认方案出图 | `start.cmd draw "零件.SLDPRT" --out "输出文件夹"` |
| 只读核对自己的已有工程图 | `start.cmd audit "零件.SLDPRT" "工程图.SLDDRW"` |
| 查看工序读取、工艺规划及核对入口 | `python process.py --help` |
| 运行夹具合成用例 | `python fixture.py check` |
| 核对夹具图框与菜单资源 | `python fixture.py templates --paper 4 3` |

`start.cmd` 和 `process.cmd` 首次启动分别在本机工作区准备独立运行环境，下载失败会重试。只想试用可双击 `examples\Try.cmd`。演示会优先使用已准备好的设计环境，否则只下载校验 Python 运行包。正式的原生 CAD 命令会单独准备完整环境。未联网的电脑可以用已有环境运行 `python run.py` 和 `python process.py`。也可在联网电脑按 [设计清单](../skills/solidworks-drawing/scripts/packages.json) 和 [工序清单](../skills/solidworks-process-drawing/scripts/packages.json) 下载各自列出的三个原文件，按条目名称保存为 `python.zip`、`numpy.zip` 和 `pywin32.zip`，保留下载内容不解包。在命令提示符中用 `set "SW_DRAWING_PACKAGES=C:\Packages"` 和 `set "SW_PROCESS_PACKAGES=C:\Packages"` 指向对应目录。启动器会检查每个文件的 SHA-256。夹具完整自检、图像检查和 STEP 分析需要下方的完整依赖。

默认设计图按 A0 横向第一角投影。替换模板可运行 `start.cmd setup --template "完整路径.drwdot" --frame "完整路径.slddrt"`。切换安装位置加 `--sw "完整路径\SLDWORKS.exe"`，英文视图名加 `--language en`。设计模板与工艺模板分别配置。

设计、工序、夹具工作区可用 `SW_DRAWING_HOME`、`SW_PROCESS_HOME` 和 `SW_FIXTURE_HOME` 分别指定。夹具命令行读取自己工作区的 `process-menu.json`，示例见[菜单配置](../skills/solidworks-fixture-drawing/references/process-menu.example.json)。工作站安装器使用独立的 `forms.json`。将三个 Skill 复制到自己的工具目录时保留同级目录关系。

## 从源码检查

在仓库根目录执行。下面的检查不需要真实生产文件，也不会向工位派发生产任务。

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.venv\Scripts\python.exe run.py demo
.venv\Scripts\python.exe fixture.py check
.venv\Scripts\python.exe -m unittest discover -s tests
.venv\Scripts\python.exe -m unittest discover -s tests/process
.venv\Scripts\python.exe tools\check_distribution.py
.venv\Scripts\python.exe tools\check_workstation.py
.venv\Scripts\python.exe tools\make_demo.py --check
set "ROUGH_TEST_PYTHON=%CD%\.venv\Scripts\python.exe"
node --test "workstation/test/*.test.mjs"
```

用新版浏览器双击 [index.html](index.html) 体验。演示程序复用网页的工艺解析、三维选面、表单校核和确认窗口。几何、资料读回和下载工单使用虚构样例。修改网页代码后，运行 `python tools/make_demo.py` 更新独立 HTML 和只含该页面的离线演示包。在线检查见 [GitHub Actions](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)。

## 复现网页和原生读回

**浏览器检查**　在已安装 Microsoft Edge 的开发环境执行。它会在断网的浏览器上下文里打开独立 HTML，改动余量和安装面，读取下载的三份示例工单。接着启动临时本机服务，测试登录、配对、预填、逐件修改、管理页与退出。无需生产数据。

```bat
npm install --prefix "%TEMP%\sw-browser-check" --ignore-scripts --no-audit --no-fund playwright-core@1.62.1
set "NODE_PATH=%TEMP%\sw-browser-check\node_modules"
node tools\check_demo.cjs
.venv\Scripts\python.exe tools\check_workstation.py --browser
```

**原生检查**　在本机已装好 SOLIDWORKS、Python 依赖和 Node.js 24 后运行。此命令会启动独立 CAD 会话，全程只处理临时样件。它先生成练习件和工程图，再从工作站读回活动配置、五个 Φ6.6 通孔和一个 Φ46 中心通孔，复核模型引用、图纸预览、技术条目读取和输入文件是否保持原样。结束后清理临时样件。需要保留样件时直接用 `start.cmd reproduce`。

```bat
.venv\Scripts\python.exe tools\check_native.py
```

默认使用自动查找到的程序和模板，不读取设计工作区的已存规则。使用自定义安装位置或英文视图名时，可追加 `--cad "workstation-data\cad.json"`。这项检查不会向 AI 工位派单。

## 验收范围

GitHub 托管的 Windows 环境安装公开依赖并验证引擎、工作站及独立演示。托管环境不含商业 CAD。原生案例请用本机安装的 SOLIDWORKS 运行 `reproduce`。这条命令会创建新的零件、工程图及检查记录。真实配合、形位公差、基准和技术要求需要结合本件制造与检验依据确认。
