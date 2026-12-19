# 制图项目

现行制图原则统一维护在 [Skill 的 AGENTS.md](skills/solidworks-drawing/AGENTS.md)。运行入口为 [start.cmd](start.cmd)，原生循环在 [drawing_loop.py](skills/solidworks-drawing/scripts/engine/drawing_loop.py)，可复用的读回、判定、换方案及回退逻辑在 [quality_loop.py](skills/solidworks-drawing/scripts/engine/quality_loop.py)。

用户反馈先转成适用条件、反例和可测量的通过条件。能自动处理的直接接入程序。将仍有效的条款合并维护，避免给每个零件追加一份固定做法。代码和测试只使用虚构数据，真实图纸、三维模型、截图及本地工作记录不得公开。
