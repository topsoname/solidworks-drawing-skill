# SOLIDWORKS Drawing Workstation

[简体中文](README.md)　|　**English**　　[Download ZIP](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [Offline demo ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip) · [Web workflow](#web) · [Generate a drawing](#native) · [Author on Bilibili](https://space.bilibili.com/1786140213)

[![Windows install and regression tests](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)　[SOLIDWORKS 2021 x64](docs/usage.md) · [MIT](LICENSE)

**Turn a 3D part into a native SOLIDWORKS drawing that an engineer can keep editing.** The software reads the model and its configurations, then proposes machining requirements. An engineer reviews the faces, datums and exceptions. The drawing engine creates views and annotations, rebuilds the drawing and checks the resulting geometry references and layout.

- **Plan for the operation.** Design drawings capture functional dimensions and inspection references. Rough turning accounts for stock allowances and deferred features. Plate cutting focuses on thickness and cut profiles. Fixture drawings use the selected configuration, with hole tables for base plates and dimension chains for blocks.
- **Keep annotations linked to the model.** Hole diameters, pitch circles, centerlines and dimensions reference geometry. A back-side counterbore stays in the native hole table's size cell with its Hole Wizard variables.
- **Correct what can be verified.** The engine checks hole coverage, through versus blind pilot holes, broken dimension chains and crowded arrowheads. It adjusts the layout, reads it back and flags unresolved manufacturing decisions for review.

[![Select a flange face on the left and check the radial allowance and rough diameter on the right](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)

## Choose a starting point

| Goal | Requirements | Result |
|---|---|---|
| [Try the interface](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip) | Extract the demo ZIP and open `index.html` in a modern browser | Rotate three synthetic parts, pick faces, change settings and download sample orders |
| [Make a native drawing](#native) | Complete ZIP, Windows x64 and a licensed SOLIDWORKS installation | A locally generated practice part and associated `.SLDDRW` |
| [Review your own parts locally](#web) | Also install Python 3.12 and Node.js 24 | Read CAD files, review machining decisions and download a confirmed order |
| [Dispatch a drawing job](#workers) | Your templates, material database, sign-off metadata and a signed-in Codex installation | Download the verified part, drawing and preview from the job list |

**Try the offline demo.** Open `index.html` from the demo ZIP or `docs/index.html` in the full project, choose 粗车 (rough turning), expand 外圆 (outside diameter) and change the allowance per side from 1.5 to 2 mm. The finished diameter stays at Ø148 while the rough diameter changes from Ø151 to Ø152. Switch to 夹具 (fixture) and pick a mounting face. The demo starts at face review and uses [synthetic geometry](docs/demo.mjs).

<a id="web"></a>
## Web workflow

The web interface currently uses Chinese. The button labels below match the screen.

### 1　Install and sign in

Extract the [complete project](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip). Keep the folders together. Install [Python 3.12](https://www.python.org/downloads/) and [Node.js 24](https://nodejs.org/), then double-click `workstation\install.cmd`. **Save the initial username and random password.** The installer displays the password once. Double-click `workstation\启动工作站.cmd` and sign in to the [local workstation](http://127.0.0.1:8787/).

### 2　Create a job and add files

Open **新建任务** (new job) and select the operation. Edit the proposed instructions or use **恢复默认** (restore defaults). In a batch, select **改要求** to change one part at a time.

| Operation | Files per part | What to check |
|---|---|---|
| 粗车 · Rough turning | Finished `.SLDPRT` and `.SLDDRW`, up to 5 pairs | Allowances on the outside, bore and end faces, axial datum and deferred features |
| 板材下料 · Plate cutting | Finished `.SLDPRT` and `.SLDDRW`, up to 5 pairs | Material, available thickness, profile, openings and which holes to cut |
| 夹具 · Fixture | `.SLDPRT`, optional `.SLDDRW`, up to 3 parts | Machining configuration, mounting and contact faces, datums and base plate hole table origin |

Names can differ. Choose the matching file when the pairing dialog is ambiguous. The machining presets expect a finished part number in the 图号 custom property, starting with 0. Begin the filename with that number, followed by a space if you add a description. The default W-series drawing number replaces that first 0 with W. **保留已配对项** keeps the pairs that are ready.

For fixtures, enter one technical requirement per line under **技术要求**. The drawing gets its heading automatically. Use **从工程图读取** to extract entries from a drawing, then **设为默认** to reuse the reviewed entries for your account. Parts without a recognized subtype receive an editable general preset.

<details>
<summary>Screenshot · Machining instructions and technical notes after adding a fixture</summary>

![Fixture upload form with suggested instructions](docs/web-upload.png)

</details>

### 3　Review the faces

Click **预检加工面** (preflight). Drag to rotate, scroll to zoom and use **半切** for a section view. Click a face or choose it from the list. After changing the material or instructions, click **应用要求** (apply) or **重新核对** (recheck) as prompted.

To reproduce this example, add the `Practice-*.SLDPRT` from the [native exercise](#native) as a fixture. If the drawing number and material are blank, use `000742` and `45` for this exercise. Choose the large plane at `Z = 0 mm` as the mounting face and click **完成选面**. Click the blue face name to turn the model toward the selected face. Check the orange highlight. For a real part, use its approved manufacturing requirements.

![The selected mounting face in orange, with Ra 3.2 on that face and Ra 6.3 elsewhere](docs/web-face.png)

### 4　Confirm and retrieve the results

Use **下一件** for the next part or **本件暂不提交** to hold one back. Check the final values for every part, use **修改本件** to revise one and tick each confirmation box.

- **Local review** is the default. Click **确认工单 → 下载确认工单**. Your browser saves `工艺确认单.json`. No drawing job is dispatched.
- **Enabled workers** use **提交出图 → 确认提交**. Open **任务管理 → 已完成** (jobs → completed), then **查看图纸** or **图纸与评价**. Review the preview and download the matching model and drawing. Expand **原始文件、工艺输入与预览** to retrieve the inputs.
- **Resume later** via **任务管理 → 待处理资料 → 继续核对**. For an incomplete job, open its details to see the reason. Use **修改资料** when available.

<details>
<summary>Screenshot · Final check of the number, revision, configuration, mounting face, datum and hole callouts</summary>

<img src="docs/web-confirm.png" alt="Per-part checklist before downloading the order" width="550">

</details>

<a id="native"></a>
## Generate a native drawing

Open **Windows Command Prompt** at the extracted project root. The first launch downloads and verifies a separate Python runtime. The native exercise runs independently of the web server and AI services.

```bat
start.cmd doctor
start.cmd reproduce
```

`doctor` checks the executable and template paths. `reproduce` builds a synthetic part with a central bore and a bolt circle. It checks hole count, diameters, pitch circle and layout, saves the drawing, reopens it and checks the references again in a different directory. The terminal prints the resulting path under `%LOCALAPPDATA%\SolidworksDrawing\examples\Practice-…` by default.

Developed with **SOLIDWORKS 2021 x64**. The design example expects a landscape A0 first-angle template. For English SOLIDWORKS view names, run `start.cmd setup --language en`. Set the paths with `start.cmd setup --sw "C:\...\SLDWORKS.exe" --template "C:\...\sheet.drwdot" --part-template "C:\...\part.prtdot"` if discovery fails. Without CAD, try `start.cmd demo` to run the dimension layout loop.

### Use a design part of your own

```bat
start.cmd inspect "part.SLDPRT"
start.cmd rules
start.cmd draw "part.SLDPRT" --out "output"
```

Inspect first. Confirm which faces are machined, how the part is held for inspection, the datum order and the precision requirements. The local profile retains these rules. Each new part still needs its geometry identified. Files marked 工艺待审 require engineering review.

<a id="workers"></a>
## Enable drawing workers

Use a dedicated, trusted Windows account. Workers can execute generated code with that account's permissions and process job data through the configured model service. Enable them only for approved data and systems.

After installing the workstation, configure `workstation-data\forms.json` using [the example](workstation/resources/forms.example.json). Supply your drawing templates, sheet formats, drafting standard, property tab, part template, materials and sign-off fields. The [workstation guide](workstation/README.md#启用正式工位) lists the exact folder names. Sign in to your own Codex installation, substitute its actual path below, then restart the server.

```bat
.venv\Scripts\python.exe workstation\setup.py --codex "C:\Tools\codex.exe" --enable-codex-workers --accept-local-execution
```

To restore local review mode, run `.venv\Scripts\python.exe workstation\setup.py --prepare` and restart. The default server listens on the loopback address.

## Code and verification

| Area | Source and guidance |
|---|---|
| Three separate skills | [Product design](skills/solidworks-drawing/SKILL.md) · [Manufacturing operations](skills/solidworks-process-drawing/SKILL.md) · [Fixtures](skills/solidworks-fixture-drawing/SKILL.md) |
| Web and machining inputs | [Frontend](workstation/public) · [Instruction parser](workstation/public/instructions.mjs) · [Fixture presets](workstation/public/fixture-profile.mjs) · [Technical note reader](workstation/cad/fixture_technical.py) |
| Drafting and correction | [Layout loop](skills/solidworks-drawing/scripts/engine/drawing_loop.py) · [Native hole table](skills/solidworks-fixture-drawing/scripts/engine/factory_table_pm.py) · [Fixture review](skills/solidworks-fixture-drawing/references/loop.md) |
| Dispatch and delivery | [Scheduler](workstation/lib/scheduler.mjs) · [CAD sessions](workstation/cad) · [Delivery checks](workstation/lib/native.mjs) · [Setup and troubleshooting](workstation/README.md) |
| Development | [Working method](AGENTS.md) · [Illustrated guide](skills/solidworks-drawing/references/drawing-guide.docx) · [Local commands](docs/usage.md) · [Windows tests](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml) |

GitHub-hosted Windows tests cover public dependencies, rule checks, installation, browser interactions and sample downloads. After installing the workstation and SOLIDWORKS, run `.venv\Scripts\python.exe tools\check_native.py`. This local check creates a temporary drawing and verifies six through holes, model references, the preview and the workstation readers. It does not dispatch a job.

Contributions with reproducible synthetic examples are welcome.

Training used confidential internal materials.
