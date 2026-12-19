---
name: solidworks-drawing
description: 将本地 SLDPRT 零件转换为可编辑的 SOLIDWORKS 工程图，分析装配定位与孔系，循环改进原生标注、尺寸链、箭头、粗糙度及读图清晰度。也用于复核和修订已有 SLDDRW。
---

# SOLIDWORKS 工程图

把本目录完整放入 Codex 的 skills 目录。以本文件所在目录为起点运行命令。当前实现按 SOLIDWORKS 2021 开发，其他版本可以配置和修改。

## 收到零件就执行

1. 读取 [AGENTS.md](AGENTS.md) 中适用于本件的规则。根据用户给的零件、装配、模板和检验依据，按依赖关系建立待办项。每项含目标、依据、通过条件。保留已确认的工艺，独立新件不查看同号旧图。
2. 新件直接运行 `start.cmd draw "零件.SLDPRT"`。也可用 `python scripts/run.py draw "零件.SLDPRT"`。首次启动会准备本地环境。用户给了装配时，先用 `start.cmd assembly "零件.SLDPRT" "装配.SLDASM"` 读出接触、定向和定心证据。已有图的复核使用 `start.cmd audit "零件.SLDPRT" "工程图.SLDDRW"`。
3. 使用 [drawing_loop.py](scripts/engine/drawing_loop.py) 的原生循环。每次读取当前实际标注，从几何、工序、投影和可用空间提出候选，比较真实读回。发生错绑、改变实测量或出现新遮挡时回退，改用下一种方案。按读回缺口决定下一轮，不重复相同尝试。
4. 对运行目录的 `plan.json`、`generated.json`、`saved.json`、`portable.json` 做差异定位。按影响范围修复。保留本件已通过的视图和标注，优先批量拖动。只有重新投影、引用变化或必要的重建才重新获取边。重复问题应改通用判断和合成用例，再把受影响项放回待办。禁止把某个零件的图号、面序号、孔数、尺寸或版面位置写成通用规则。
5. 无安全替代方案或缺设计依据时，单独保留待审项并继续其余工作。存在未解决问题时明确说明。交付原生工程图和配套零件，默认不导 PDF。用户只要结果时，直接给出路径和实际影响使用的例外。

[quality_loop.py](scripts/engine/quality_loop.py) 可复用于其他工作项。提供读取、判定、候选修改和恢复函数，按当前证据收敛。需要具体示例时再查 [提示词](references/context-guide.md)、[Word 图解](references/drawing-guide.docx) 和 [孔系复核](references/drawing-review.md)。

**保密说明**　训练所用真实图纸和模型属于公司保密资料，无法上传。不要外传用户模型、工程图、原图截图、模板、工艺数据、装配信息、日志和路径。公开演示使用程序生成的虚构零件。
