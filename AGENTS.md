# 制图项目

首次使用先读 [首次确认流程](skills/solidworks-drawing/AGENTS.md#首次使用先确认本件方案)。先确认标注是否受加工内容影响，有关时确认具体关系和加工面、重要面的识别依据。用户只给判定规则或精度范围时，先推导本件答案并取得认可，随后才可创建标注。用户已确认的同类规则保存在本地并优先使用。

现行制图原则统一维护在 [Skill 的 AGENTS.md](skills/solidworks-drawing/AGENTS.md)。运行入口为 [start.cmd](start.cmd)，原生循环在 [drawing_loop.py](skills/solidworks-drawing/scripts/engine/drawing_loop.py)，可复用的读回、判定、换方案及回退逻辑在 [quality_loop.py](skills/solidworks-drawing/scripts/engine/quality_loop.py)。

用户反馈先转成适用条件、反例和可测量的通过条件。能自动处理的直接接入程序。将仍有效的条款合并维护，避免给每个零件追加一份固定做法。代码和测试只使用虚构数据，真实图纸、三维模型、截图及本地工作记录不得公开。
