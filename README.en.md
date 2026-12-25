# SOLIDWORKS drawing automation and design review

[简体中文](README.md)　|　**English**　　[Download the project](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip) · [Use with an AI agent](#agent) · [Generate a drawing](#native) · [Web workflow](#web)

**Give an AI agent your model, assembly context and engineering requirements. Generate and review drawings for the people who will build and inspect the part.**

A housing has two shoulders. The inspection fixture locates against the inner one. The model shows both, but the inspection setup tells you which one matters. Teach the agent that rule once. On the next housing, it can identify the contact face again and check the datum order and the geometric tolerances that reference it.

This open-source project combines three **AI agent skills**, a native SOLIDWORKS drawing engine and a web workstation. Start with 3D-to-2D drafting and automatic dimensioning, or review an existing drawing for missing features, incorrect callouts and hard-to-read dimensions.

[![A plate in 3D and its annotated front view. Five 6.6 mm holes share a callout and the 86 mm pitch circle has its own dimension.](docs/practice.svg)](#native)

Selected dimensions of the [public practice part](skills/solidworks-drawing/scripts/engine/sample_part.py), illustrated. Run `start.cmd reproduce` to generate the actual `.SLDPRT` and `.SLDDRW` locally and inspect the references yourself.

[![Windows install and regression tests](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml/badge.svg?branch=main)](https://github.com/topsoname/solidworks-drawing-skill/actions/workflows/clean-install.yml)　[Developed with SOLIDWORKS 2021 x64](docs/usage.md) · [MIT](LICENSE) · [Author on Bilibili](https://space.bilibili.com/1786140213)

## Choose the drawing you need

| Deliverable | What you supply | What the skill handles |
|---|---|---|
| [Product design drawing](skills/solidworks-drawing/SKILL.md) | Part, assembly if available, functional and inspection requirements | Datum selection, dimension chains, fits, GD&T, hole patterns and surface finish |
| [Machining operation drawing](skills/solidworks-process-drawing/SKILL.md) | Incoming stock, finished part information, operation sequence and allowances | Geometry and dimensions at this stage, including what to leave for later operations |
| [Jig and fixture component drawing](skills/solidworks-fixture-drawing/SKILL.md) | Active machining configuration, mounting and contact faces, shop rules | Hole tables or dimension chains, including back-side counterbores with live Hole Wizard variables in the table |

All three skills work with an AI agent. **The web interface currently covers rough turning, plate cutting and fixture components.** Use the design skill or command line for product drawings and design review.

## How one review helps with the next part

1. **Establish design intent.** For a new part family, the agent combines the geometry, assembly and inspection method into a proposed machining scope, datum order and precision requirements. Supply exact decisions or a rule. Review the proposed application of a new rule before annotation.
2. **Check the drawing against the solid.** A list of physical openings can expose an entire missing pattern. The checker treats pilot, thread and counterbore depths independently. Hole diameter and pitch circle diameter are measured separately.
3. **Read back the result.** The layout engine adjusts chains, arrows and leaders, then checks what SOLIDWORKS actually displays after a rebuild. It rolls back changes that alter a measurement, break a reference or introduce an obstruction. Remaining questions go to the agent with evidence.
4. **Reuse the decision.** Confirmed rules stay local to a part family and inspection setup. The next part gets a fresh geometry analysis. A recurring issue can become a change to the [repair loop](skills/solidworks-drawing/scripts/engine/drawing_loop.py) and a [regression case](tests/engine).

<a id="agent"></a>
## Give an AI agent a real task

[Download and extract the repository](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip). Open its root in an agent that can read local files and run commands. Ask it to start with [AGENTS.md](AGENTS.md). Adapt the filenames and inspection setup in this example.

> Use `$solidworks-drawing` to create a design drawing for `Housing.SLDPRT` in `Unit.SLDASM`. The fixture supports the mounting face, locates against the inner shoulder and centers on the main bore. Inspect first without editing. Identify the faces and axis, propose the datum order and flag precision decisions I need to make. After confirmation, create the drawing. Check for missing holes, through versus blind features and pitch circle dimensions. Verify references and readability after rebuilding. Return the part, drawing and any unresolved items.

For a read-only review, supply the part and its existing drawing and ask the agent to leave both untouched. To install the skills permanently, copy all three folders in [skills](skills) into your agent's skills directory as siblings. The fixture skill shares the design skill's geometry engine. [Agent index](llms.txt) · [Local rule format](skills/solidworks-drawing/references/local-rules.md)

## Try two checks without SOLIDWORKS

Run these commands in the project root with Python 3.12. Both use only the standard library.

```sh
python examples/check_holes.py
python run.py demo
```

- **Are all three tapped holes called out correctly?** The [review example](examples/check_holes.py) omits the third hole and calls the other two tapped through. The checker flags both mismatches and the missing hole. The revised proposal groups three Ø4.2 through pilots with M5 threads only 8.5 mm deep. A second check returns `remaining_issues: []`.
- **Can three dimensions share one chain?** The [layout example](skills/solidworks-drawing/scripts/loop_example.py) passes three staggered dimensions to the production layout algorithm. The number of connected endpoints goes from 0 to 2. Neither exercise writes a CAD file.

<a id="native"></a>
## Generate your first SOLIDWORKS drawing

Use Windows x64, a licensed installation of SOLIDWORKS and the [complete project](https://github.com/topsoname/solidworks-drawing-skill/archive/refs/heads/main.zip). Open **Command Prompt** at the project root. The first launch downloads and verifies a separate Python runtime. The exercise runs without a web server or an AI account.

```bat
start.cmd doctor
start.cmd reproduce
```

`doctor` checks executable and template paths. `reproduce` creates the practice part and its drawing, then saves, reopens, rebuilds and checks the references in a different folder. The terminal prints the output path under `%LOCALAPPDATA%\SolidworksDrawing\examples\Practice-…` by default.

**Open the result.** Can you identify all five Ø6.6 holes from one callout? Does the Ø86 pitch circle have a separate diameter dimension? Do the views and annotations still reference the supplied part after reopening? [See what the exercise checks](skills/solidworks-drawing/scripts/run.py).

The native workflow was developed with **SOLIDWORKS 2021 x64**. The exercise uses a landscape A0 first-angle template. For English view names, run `start.cmd setup --language en` before generating the drawing. Other releases may require configuration or code changes. [Template and path settings](docs/usage.md)

### Use your own design part

Read the local rules and inspect without editing. Omit `--assembly` and its argument for a standalone part.

```bat
start.cmd rules
start.cmd inspect "Housing.SLDPRT" --assembly "Unit.SLDASM"
```

Use the [design skill](skills/solidworks-drawing/SKILL.md) to confirm and save the part-specific decisions before running `draw`. To review an existing drawing, run `audit` separately with the actual paths to its matching part and drawing.

```bat
start.cmd draw "Housing.SLDPRT" --assembly "Unit.SLDASM" --out "output"
start.cmd audit "Housing.SLDPRT" "Housing.SLDDRW"
```

A result marked 工艺待审 still requires engineering review.

<a id="web"></a>
## Web workflow

**Try it offline first.** [Download the demo ZIP](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip), extract it and open `index.html`, or open `docs/index.html` in the project. Choose 粗车 (rough turning), expand 外圆 (outside diameter) and change the allowance per side from 1.5 to 2 mm. The finished diameter stays at Ø148 while the rough diameter changes from Ø151 to Ø152. Switch to 夹具 (fixture) and pick a mounting face.

[![Select a flange face on the left and check the radial allowance and rough diameter on the right](docs/workstation-preview.png)](https://github.com/topsoname/solidworks-drawing-skill/raw/refs/heads/main/docs/offline-demo.zip)

The demo uses [three synthetic parts](docs/demo.mjs) for face selection, editing and sample order downloads. Install the local workstation below to inspect your own CAD files. It downloads confirmed orders by default. [Enable workers](#workers) for drawing jobs.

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

## Which drawing correction do you keep making?

[Share a reproducible case](https://github.com/topsoname/solidworks-drawing-skill/issues/new?template=drawing-case.md). Use synthetic dimensions to explain the setup, the current annotation and the intended result. One example where your rule **should not apply** helps turn that correction into a useful regression test.

Training used confidential internal materials.
