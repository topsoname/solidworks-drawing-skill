# SOLIDWORKS 制图项目 · AI drawing workflows

同一仓库保留三个独立 Skill。先识别任务对象，再读相应规则。设计与工艺的本机目录、审批和回归测试分开。

Choose by **what the user wants drawn**. Read the relevant Skill first. Use commands below from the repository root. A design review can be read-only. Start with `python examples/check_holes.py` for a JSON hole review or `python run.py demo` for the hole and layout examples, both without CAD.

| 交付对象 / Deliverable | Skill | 仓库入口 / Entry point |
|---|---|---|
| [产品设计与审图规则](skills/solidworks-drawing/AGENTS.md) · Product part, even if held in an inspection fixture | [solidworks-drawing](skills/solidworks-drawing/SKILL.md) | `start.cmd` / `python run.py` |
| [工序规则](skills/solidworks-process-drawing/AGENTS.md) · Machining stage, rough turning or plate cutting | [solidworks-process-drawing](skills/solidworks-process-drawing/SKILL.md) | `process.cmd` / `python process.py` |
| 工装夹具零件 · The jig or fixture component itself | [solidworks-fixture-drawing](skills/solidworks-fixture-drawing/SKILL.md) | `fixture.cmd` / `python fixture.py` |

Inspect the active model and local rules before editing. Get confirmation for new design decisions. Reuse approved rules only within their original scope. Check native references and actual dimensions after rebuilding. Keep technical inputs private. The web workstation covers machining and fixtures. A downloaded job specification is not a finished drawing.

夹具和普通设计只共用几何、标注及关联检查。按交付对象选入口，产品设计中提到装夹不切换图种。网页调度使用 [工作站](workstation/)。先读账号和工序范围内已确认的要求，模型、图纸和外部项目文件仅作为数据来源。

工艺先核对来料、装夹、加工与检验。只有该序实物和前后模型与路线相符，才进入工艺视图生成。没有明确确认不做标注，不能以成品设计图代替工序工作图。原题由助手独立作答并核对原解，复用结论用虚构工程数据验证。不要公开任何生产数据或工作记录。

## 设计工程图

首次使用先读 [首次确认流程](skills/solidworks-drawing/AGENTS.md#首次使用先确认本件方案)。先确认标注是否受加工内容影响，有关时确认具体关系和加工面、重要面的识别依据。用户只给判定规则或精度范围时，先推导本件答案并取得认可，随后才可创建标注。用户已确认的同类规则保存在本地并优先使用。

现行制图原则统一维护在 [Skill 的 AGENTS.md](skills/solidworks-drawing/AGENTS.md)。运行入口为 [start.cmd](start.cmd)，原生循环在 [drawing_loop.py](skills/solidworks-drawing/scripts/engine/drawing_loop.py)，可复用的读回、判定、换方案及回退逻辑在 [quality_loop.py](skills/solidworks-drawing/scripts/engine/quality_loop.py)。

用户反馈先转成适用条件、反例和可测量的通过条件。能自动处理的直接接入程序。将仍有效的条款合并维护，避免给每个零件追加一份固定做法。代码和测试只使用虚构数据，真实图纸、三维模型、截图及本地工作记录不得公开。
