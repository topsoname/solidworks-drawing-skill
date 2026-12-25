---
name: solidworks-drawing
description: SOLIDWORKS 产品设计出图与审图，三维转二维、零件图、装配配合、检验基准、原生标注和机械制图练习。Use for product drawings from SLDPRT, assembly analysis, automatic dimensioning, GD&T, hole callouts and SLDDRW review. Use this for a product located by an inspection fixture. For the fixture itself use solidworks-fixture-drawing.
---

# SOLIDWORKS 设计工程图

把本目录完整放入 Codex 的 skills 目录。以本文件所在目录为起点运行命令。当前实现按 SOLIDWORKS 2021 开发，其他版本可以配置和修改。

若只有单实体 STEP，可按[只读预判](references/local-rules.md#只读预判-step)先批量识别通孔、台肩、横孔和槽列。槽底、肋板、悬臂或多层孔口的归属有疑点时，用 [分层与线型复算](references/local-rules.md#可见性与分层) 查实材料区间及遮挡。遇到共用加工符号和多面棱台时，按[实际面核对范围](references/local-rules.md#确认加工面覆盖范围)。STEP 面号仅供分析。正式出图使用本件原生模型重新取面并核实工艺。

出图对象为本厂工艺工装或夹具零件时，转用 `$solidworks-fixture-drawing` 及其独立规则库。产品图涉及夹具定位或检验时仍使用设计规则。排版用 [实际笔画检查](scripts/engine/native_readability.py) 的 `review`、`extract` 和 `station` 复核粗糙度、尺寸、剖切和索引字母等。外接框允许交叠，笔画不得相碰，避开小数点，保持必要的符号接点。

## 习题与改进

先隔离题面和解答。开卷前用 [probe](references/local-rules.md#首答与解析分开) 按文件内容跳过已做过的试卷，再核对转载、近似题和同族变体。独立作图或列出可复算的几何结果，留存首稿后才看解析。按任务只读需要的条目。

| 任务 | 先做什么 | 再查什么 |
|---|---|---|
| 识图和量图 | [投影制式](references/local-rules.md#核对投影法和识别标记)、[题图标记和视向](references/local-rules.md#从题图读投影标记和视图方向)、[半视图](references/local-rules.md#半视图保留哪一侧)、[旋转剖和转正视图](references/local-rules.md#旋转剖和转正视图) | 只在题目明示[量图](references/local-rules.md#练习题量图)时校准缩印，量值不进生产 |
| 投影作图与配对 | [最短距离](references/local-rules.md#两点两段或点到直线的最短距离)、[线面夹角和反射](references/local-rules.md#按线面夹角补投影或在有限平面上作反射) | [三组选项配对](references/local-rules.md#多个主视图与侧视俯视选项一一配对)、[六面视图补虚线](references/local-rules.md#六面视图配准和补虚线)。保留满足已知投影和结构条件的不同解 |
| 补第三视图 | [从线段或两、三视图还原候选](references/local-rules.md#从直棱视图还原候选)，先核对视向与共用视图，多题共用的投影用 `--match` 的 `shared` 逐题带入，再试截面和斜棱。有整圆时按纵向各层或相交圆柱试建，逐段核对遮挡。题解有争议时单独用 `--options` 构造实体 | [分段修订练习稿](references/local-rules.md#按图面线段自动修订练习稿)、[自动找出能区分方案的线段](references/local-rules.md#自动定位能区分候选结构的线段)，用 `scans` 对照两壁线型。仅一侧或空白段保留待核。补查[中心线](references/local-rules.md#补画中心线)，[画出对齐的练习视图](references/local-rules.md#绘制基本投影练习图) |
| 斜面与展开 | [斜板倾角与多解](references/local-rules.md#按投影边长反求板面倾角)、[复原同名点和实长](references/local-rules.md#由两向投影复原真实长度和斜面)，[核对斜视投向和真实孔口](references/local-rules.md#核对斜视图) | [母线、端面、开口与展开接缝](references/local-rules.md#从实长核对展开图) |
| 轴测和剖切 | [由对应角点复核槽底和错位](references/local-rules.md#从轴测角点判断槽底与开口)，[由正投影画斜二或正等轴测图](references/local-rules.md#由正投影画斜二或正等轴测图)、[消隐和双面剖切](references/local-rules.md#画正等轴测练习图) | [重取截面与母图标记](references/local-rules.md#从实体截取剖面与断口)，先查箭头、半剖折向和断口。用 `linework` 比对剖后可见棱和多余线。直棱轴测图用 `draft` 检查两接点之间的漏线 |
| 装配 | [止挡与轴向接触](references/assembly-sections.md#先算轴向位置)、[总长范围](references/assembly-sections.md#总长能不能唯一确定)、[端部承压和旋合](references/assembly-sections.md#识别外端承压面)、[比例草图](references/assembly-sections.md#比例草图的依据)、[铆接剖视练习](references/assembly-sections.md#铆接练习与剖切路径)、[螺钉穿入侧](references/assembly-sections.md#螺钉从哪一侧穿入)、[定位约束](references/assembly-sections.md#按工序判断定位是否充分)、[定位极差](references/assembly-sections.md#从实际接触求定位极差)、[V 形座](references/assembly-sections.md#圆柱在-v-形座上的位置)、[配对锥面](references/assembly-sections.md#从配对锥面确定轴向位置)、[多段锥销](references/assembly-sections.md#锥销小端朝向和多段接触)、[叉耳和凸台](references/assembly-sections.md#叉耳与凸台是否装得进) | [端盖与箱体](references/assembly-sections.md#端盖和箱体的孔心与止口)、[多件孔轴](references/assembly-sections.md#孔系穿过多件时的配准)、[齿轮啮合](references/assembly-sections.md#标准直齿轮外啮合)、[接口定位](references/assembly-sections.md#连接口的端面和轴线)、[开口与行程](references/assembly-sections.md#直移机构的工作范围)、[齿条行程](references/assembly-sections.md#齿条的行程与装夹位置)、[槽杆与滚套](references/assembly-sections.md#槽杆极位与滚套朝向)、[沉槽内六角头](references/assembly-sections.md#六角头在沉槽内能移动多远)、[整圈净距](references/assembly-sections.md#旋转件与固定件的整段净距)、[平键顶隙](references/assembly-sections.md#普通平键的径向位置)、[楔键贴合](references/assembly-sections.md#楔键工作面与圆头槽)、[骑缝孔](references/assembly-sections.md#轴和轮毂共用的骑缝孔)、[轴承剖面线](references/assembly-sections.md#滚动轴承的剖面线)、[剖后投影清单](references/assembly-sections.md#直线全剖保留哪些实例)、[逐实例剖切与局部剖界](references/assembly-sections.md)、[分解练习图](references/assembly-sections.md#从同一装配位置画分解练习图)、[多轴与标题栏避让](references/assembly-sections.md#多个装配方向)、[立体半剖](references/assembly-sections.md#在装配位置画立体半剖) |
| 孔槽和轴 | [重合孔壁](references/local-rules.md#从重合投影分辨圆孔和直槽)、[大小与定位](references/local-rules.md#区分孔槽大小与定位)、[沿轴找出口和孔底](references/local-rules.md#分开核对孔标注的各层) | 分开螺纹、沉孔、锪平与埋头。横孔优先比较 `solid_bore.local_section` 和整剖，铣扁用 `shaft_flat` 量剩余高度或对边距 |
| 尺寸与精度 | [公称尺寸、弦高与孔距](references/local-rules.md#复核题面公称值与解答)、[工序尺寸反算和配合比较](references/local-rules.md#工序尺寸与配合比较)、[套圈载荷与配合](references/local-rules.md#轴承座孔与轴颈)、[成品反算](references/local-rules.md#从成品要求反算加工公差带)、[从箭尖查起算面与角域](references/local-rules.md#从箭尖追到起算面) | [定位与独立尺寸](references/local-rules.md#核对定位与独立尺寸)、[逐行复算包容和实体要求](references/local-rules.md#核对包容要求和实体要求) |
| 机构运动 | [机构、凸轮与螺旋面](references/motion.md) | 分清随转点、从动件位移和实际轮廓，螺旋面按视向与遮挡分段 |

先用 [standard_checks](references/local-rules.md#核对标准) 筛出旧版、未实施和缺版次的引用，再查适用范围及现行条文。只有查明版本差异且首稿符合现行要求才记合格并注明版本。错解、条件不足或证据冲突单列。按[首答与解析分开](references/local-rules.md#首答与解析分开)先存首稿，去重并隔离矛盾答案。完整工程图、补画视图和单项题分别保留分母和未决数。返工、同族变体、查表和程序回归另计。

将错误转成通用判断和虚构回归用例，再换未见题复查。练习数据与用户工艺规则分开，不能把习题答案写进生产配置。[引线模型训练与复现](references/leader-training.md)仅在对应任务中使用。

## 首次使用先确认，确认后再标注

先读 [首次确认流程](AGENTS.md#首次使用先确认本件方案) 和本机 `rules.json`。用户本次明确要求优先，其次用同一适用范围内已确认的规则。文档中的装夹示例不能强制套用。

首次只问缺项。确认标注是否随加工内容变化。有关时再问哪些标注受影响、怎样变化、如何区分加工与未加工内容，以及怎样认定重要加工面。无关时跳过这些追问。检具如何支承、定向和定心，配合、形位公差、孔位置度和粗糙度的范围仍需确认。

每一项都可以给规则或直接给本件答案。提问时结合本件证据，现场拟一份简短的参考答复供用户直接认可或修改。没有依据的部分单独问。不要写死参考答案，也不要把建议当成用户确认。

**只给规则或范围时，先查三维和装配，自己推导答案。把本件加工范围、重要面及对标注的影响（有关时）、实际基准、精度取值和依据一次发给用户确认。未获确认前只读分析，禁止启动出图或改标注。** 已直接给出的本件答案无需重复追问。确认可复用的规则后写入本地，同类件按规则重新识别要素。单件例外不推广。用户更改规则时替换对应内容，不能与原示例叠加。

## 让程序记住确认结果

以下操作由助手完成。用户只需确认适用的加工、检验和精度要求，不要求用户写文件。

1. 运行 `start.cmd rules` 找到适用范围。结合企业、系列和检验方式选择范围，不能按目录或近似外形猜。用 `start.cmd rules --scope "适用范围" --model "零件.SLDPRT"` 读取已确认规则及本件例外。
2. 有装配先执行 `start.cmd inspect "零件.SLDPRT" --assembly "装配.SLDASM"`，有重复实例加 `--instance "实例名"`。同装配多件用一条 `inspect` 或 `draw`，连续列出目标，按顺序重复 `--instance`，唯一实例可填 `-`，全部唯一时省略。一次获取 `evidence.part`、`analysis` 及 `brief` 内的面键、孔口和疑点。单零件用 `start.cmd inspect "零件.SLDPRT"`。同时查无向导孔 `solid_profiles`、槽列 `slot_rows` 和剖法候选 `section_candidates`。已确认的槽宽、光孔、止口或沉孔优先用 `span`、`solid_bore` 自动选视图和量取，避免为每条尺寸手填边号、坐标。装配分析也只能读。原程序的内挡肩候选仅供参考。状态为 `ask_first` 时执行首次确认，`derive_from_rules` 时根据已确认规则推导新件具体结果，`resolved` 时核实文件、配置、检具和本次要求仍适用。
3. 由助手按 [本地规则格式](references/local-rules.md) 写入当前工作目录以外的本地输入。针对用户明确指定或已认可的方案使用 `start.cmd rules --scope "适用范围" --model "零件.SLDPRT" --input "本地方案.json" --approved`。只有已确认规则能唯一决定新件结果时才用 `--derived`。证据不足时回到用户确认。禁止助手自行接受首次推断。
4. 完成上述处理后运行 `start.cmd draw "零件.SLDPRT" --scope "适用范围"`。如有装配可加 `--assembly "装配.SLDASM"`。未解决的工艺决策不得标为已完成。

## 执行与循环

1. 读取 [AGENTS.md](AGENTS.md) 中适用于本件的规则。根据用户给的零件、装配、模板和检验依据，按依赖关系建立待办项。每项含目标、依据、通过条件。保留已确认的工艺，独立新件不查看同号旧图。
2. 完成上述确认后，新件运行 `start.cmd draw "零件.SLDPRT"`。也可用 `python scripts/run.py draw "零件.SLDPRT"`。首次启动会准备本地环境。出图沿用前一步的装配和实例参数。只读分析按模型、装配、引用文件、实例和程序内容复用，不重复启动 CAD。怀疑外部输入未刷新时可对 `inspect` 加 `--fresh`。已有图的复核使用 `start.cmd audit "零件.SLDPRT" "工程图.SLDDRW"`。
3. 使用 [drawing_loop.py](scripts/engine/drawing_loop.py) 的原生循环。每次读取当前实际标注，从几何、工序、投影和可用空间提出候选，比较真实读回。发生错绑、改变实测量或出现新遮挡时回退，改用下一种方案。按读回缺口决定下一轮，不重复相同尝试。
4. AI 主动读取只读分析的 `ai_review` 和出图运行目录的 `review.json`。先按 `tasks` 中的要素、视图、原因和 `context` 批量核对。用 `guidance` 定位所需证据，必要时再查 `part.json`、`plan.json`、`generated.json`、`saved.json`、`portable.json`。AI 用本件证据消除疑点，不能把队列清空当作验收。按影响范围修复并用实际读回关闭问题。保留本件已通过的视图和标注，优先批量拖动。只有重新投影、引用变化或必要的重建才重新获取边。重复问题应改通用判断和合成用例，再把受影响项放回待办。禁止把某个零件的图号、面序号、孔数、尺寸或版面位置写成通用规则。
5. 已确认范围内的几何或排版问题由程序和 AI 先解决。缺设计依据时，单独保留待审项并继续其余工作。存在未解决问题时明确说明。交付原生工程图和配套零件，默认不导 PDF。用户只要结果时，直接给出路径和实际影响使用的例外。

[quality_loop.py](scripts/engine/quality_loop.py) 可复用于其他工作项。提供读取、判定、候选修改和恢复函数，按当前证据收敛。需要具体示例时再查 [提示词](references/context-guide.md)、[Word 图解](references/drawing-guide.docx) 和 [孔系复核](references/drawing-review.md)。

**保密说明**　训练所用真实图纸和模型属于公司保密资料，无法上传。不要外传用户模型、工程图、原图截图、模板、工艺数据、装配信息、日志和路径。公开演示使用程序生成的虚构零件。
