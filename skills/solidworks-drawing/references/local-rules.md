# 本地规则与单件答案

`rules.json` 保存在 `SW_DRAWING_HOME`，默认位于 `%LOCALAPPDATA%\SolidworksDrawing`。不随 GitHub 仓库同步。规则按范围存储，答案按零件内容摘要和配置关联。原始面序号不跨零件复用。

由助手在本地准备以下字段。使用实际确认内容，不能把字段说明原样提交。

| 字段 | 填写内容 |
|---|---|
| `config` | 来自 inspect 的当前配置 |
| `rules` | 用户同意沿用的通用规则。只给本件答案时省略 |
| `answer` | 本件各项明确答案，必填 |
| `rule_key` | 续用范围内的规则推导新件时填入当前 rules 输出的键。首次不可用推导模式 |
| `targets` | 与本件绑定的实体、顺序和操作，不能复制到其他型号 |

`rules` 和 `answer` 使用相同的分类。先记录加工与标注的关系，再补相关字段。除布尔值外，各项用简短文本说明依据，数值带单位。

- `machining_link` 必填布尔值，记录标注是否取决于加工内容。为假时省略下面三个加工字段，仍保留基准和精度。未回答不能视作无关。
- `machining_effect` 标注受加工影响的范围、处理方式和例外。
- `machining_basis` 加工内容与未加工区域的判定依据。本件答案写明具体归属。
- `important_basis` 重要加工面的判定依据。本件答案指出实际重要面及其功能。

- `datum` 写支承、定向、定心和基准引用顺序。
- 角度文字默认遵循 [GB/T 4458.4-2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7A185D3A7E05397BE0A0AB82A) 第 4.3.3 条。需要使用其他制式的原模板时，把 `rules.angle_standard` 设为 `template`。单件例外写入 `answer.angle_standard`。允许值为 `GB/T 4458.4-2003` 和 `template`。只设新建的原生角度尺寸，不改模板、系统选项或既有标注。
- 按实际项目要求选表面结构标准。确认采用 [GB/T 131-2006](https://std.samr.gov.cn/gb/search/gbDetailed?id=d4TgI8ZvHQA%3D&mode=p) 时，可设 `targets.surface_standard` 为 `GB/T 131-2006`。只在新建、无原表面符号的图中启用 [SOLIDWORKS 2002 显示](https://help.solidworks.com/2021/english/SolidWorks/sldworks/c_surface_finish_symbols.htm)，保留已有模板、用户设置和原图。未指定时沿用文档当前制式。已有数值符号的模板切换时可能隐藏原值，先确认模板与加工要求的适配性。[GB/T 48124.1-2026](https://std.samr.gov.cn/gb/search/gbDetailed?id=CQwm3mw74ac%3D&mode=p) 自 2027 年 1 月 1 日实施，使用前重新核实适用条文。本程序未实现该版专用表示法。
- 轮廓或其延长线上的符号要从材料外指向表面。以真实面法向为准，内孔的外侧朝孔轴。按 GB/T 131-2006 第 11.2 条，先找同一受控面的清晰投影。翻转后单独核对符号指向和文字读向。对已确认的单面、单值 Ra，方向错且原位有空间时自动转正，保留原边和工艺。空间不足或归属不明时保留原项并标出疑点。用原生重建读数核对，不能凭显示的数值判断方向。
- 在 `finish` 动作中，`ra` 用 μm。启用 2002 显示后可单独给 `process.rz_um`，或同时给 Ra 和 Rz，分别写入原生行，不按倍数互换。明确采用最大规则时，在 `process` 中只为相关参数给 `"ra_rule":"max"` 或 `"rz_rule":"max"`，分别核对每一行。复合要求拆入 `process` 对象，`removal` 选 `required`、`basic` 或 `prohibited`，`method` 为加工或处理方法，`allowance_mm` 为加工余量，`sampling_mm` 为取样长度。`lay` 可用 `parallel`、`perpendicular`、`cross`、`multidirectional`、`circular`、`radial`、`particulate`，也可依次使用 `=`、`⊥`、`X`、`M`、`C`、`R`、`P`。没有依据的可选字段省略。单独指定禁止去除材料可省略 `ra`。仅用于已批准的实际符号，毛坯分色本身不产生符号。
- 规则里的 `fit` 写各功能配合面的精度等级、配合与偏差要求。落实到 `size.spec` 时，`fit` 只填当前单件的公差带代号。按内尺寸大写或外尺寸小写写入对应栏，搭配经确认的 `limits`。不可把装配图的孔轴组合代号写到一个零件上。
- `limits` 依次填下偏差、上偏差，保留正负号，长度用 mm。单件配合自动取 `tol=8`，双向偏差用 `tol=2`，对称偏差用 `tol=4`。理论正确尺寸用 `tol=1`，不带偏差。仅改小数位时只填 `precision`，显式 `tol=0` 才清除原公差。先确认标准和代号。客户自定偏差须保留原值，不套用其他标准。
- 拆画时可在 `size`、`solid_bore`、`journal` 或 `span` 的 `spec` 中提供 `pair`。其中 `nominal` 为已核实的共同公称尺寸，`hole`、`shaft` 各有 `fit` 和 `limits`。程序先校核双方数据，再按圆柱面内外或两相对壁的方向选择本件公差带。与外层 `fit`、`tol`、`limits` 互斥。孔距、台阶深度和沉孔不能用它。装配配合关系仍须由本件证据和用户的规则确定。
- 已确认采用 [GB/T 1800.2-2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A47A713B760C14ABE05397BE0A0ABB25) 时，在 `spec` 或键槽的相应子项内给 `"standard": "GB/T 1800.2-2020"`。此时可省略 `limits`，成对配合的两侧也可各自省略，保留 `nominal` 和各自 `fit`。给定数值不符时先处理冲突。程序可用 `start.cmd fit 25 H7/g6 JS7` 一次复算多个已选代号，不启动 CAD。支持大于 1 至 500 mm 的常用公差带，代号范围见 [fit_standard.py](../scripts/engine/fit_standard.py) 的 `GRADES`、`SUBGRADES` 和 `_CLEAR_GRADES`。已给的 A、B、C 及小写轴可核对 IT5 至 IT11，CD、EF、FG 及小写轴仅核对到 50 mm。未直接列出的组合按第 1 部分的基本偏差和 IT 宽度复算，带 `calculated_from`，这些新增位置不进入配合选型搜索。R、S、T、U 及相应轴按基本偏差的小尺寸段查值，IT 宽度用主段。已给的 T/t 在 24 mm 及以下不自动替换。已指定的 G9、G10、g9、g10 在 50 mm 以上按第 6.1 条用第 1 部分计算，并在复算结果标出 `calculated_from`。超范围或其他标准按适用版本另查，禁止就近取代。
- 有同一基本尺寸的配对偏差时，用 `size_limits.fit_interval(孔偏差, 轴偏差)` 分别求孔下偏差减轴上偏差、孔上偏差减轴下偏差。按带符号间隙复核工作要求后再定配合。
- `geometry` 写被测要素、形位公差范围或具体值及引用基准。
- `position` 写关键安装孔组、位置度和检验基准。
- `roughness` 写表面类别和适用的粗糙度参数及单位。

规则可另外写 `scope_note` 和 `exceptions`。范围内未确认的字段留空，不自动按示例补齐。单件答案中只有确实没有该项要求时才写“不适用”。只更新用户改动的字段。写入 `null` 删除该项规则，旧范围下已失效的答案不再复用。

老版本的本件记录若缺少加工决定，`pending` 保留原答案和目标，`answer_missing` 列出缺项。核实仍适用后合并补齐，只确认变化部分。把加工关联改为无关时，移除不再适用的加工分类并复查相关操作。

## 核对标准

把题目中引用的标准作为 `{"standard_checks":["GB/T 6414-2017","GB/T 131-2006"]}` 交给 `python scripts/review_plan.py --input input.json --details`。无需三维或 CAD。也会检查输入中工艺与公差字段的显式引用。同一版次只报一次，模型分析时将疑点交给 `ai_review` 的 `standard` 项。

`standards` 给出本地核对日期、实施日期、可能涉及的后续分册和[全国标准信息公共服务平台](https://std.samr.gov.cn/)记录链接。数据库只覆盖部分标准，状态限于所列日期。判题和改图前核对当日状态、具体条文和项目约定。标准号已换、拆分或合并时按实际涉及的条款追溯。缺年号、未收录和未实施的引用留待查明。保留用户已经确认的版本，不自动将项目套用到其他版次。

### 首答与解析分开

先遮住答案和解析，给同一题组内的重复题、同族变体标明来源。资料、题图、首答及对照都保留在本地练习区。对照文件只在首答写好后制作。

```json
[{"id":"p1","kind":"item","mode":"unseen","question":"孔的下偏差为零，是否足以认定具体等级","answer":false}]
```

```text
python scripts/practice_review.py remember old.pdf --history seen
python scripts/practice_review.py probe paper.pdf --history seen
python scripts/practice_review.py first input.json first.json --source paper.pdf --history seen
python scripts/practice_review.py score first.json --keys keys.json --out review.json
```

- `seen` 是本机已见题面指纹目录。首次没有旧题可建空目录，旧题面用 `remember` 补登记。按独立题组登记，合订本有部分未见时先分组。只登记题面，绝不为去重读答案。开卷前运行 `probe`，`known` 跳过，`same_batch` 只留首份，`check_content` 仍需对照题干和图形。首答带 `--source` 和 `--history` 时会把已见文件的 `unseen` 降为 `repeat`，成功写入才登记新文件。事后发现同题，在对应解答加 `prior` 填写原题来源，不修改已封存记录。
- 公告明确多个单选答案分别给分时，用 `{"accepted":["A","B"],"publication":"公告来源及题号"}`。多选必须一起选中时用 `{"answer":["A","B"]}`。全体给分列为 `hold`。
- `keys.json` 例如 `{"p1":{"answer":false}}`。多批次按先后顺序把首答文件并列传入，编号跨批次唯一。首答保存题目指纹、作答、分类及自选的配对投影坐标，复跑不能覆盖已有文件。按选项原文、符号、单位和已知条件整理题干。多选按同一顺序填写。数值的单位和舍入须先独立核实，图形题先核实投影、特征与遮挡，再把作图结果编成可逐项对比的值。
- `kind` 取 `item`、`view`、`drawing`，分别统计单项、补图和完整工程图。涉及图形时用 `figure` 指明原题图指纹或唯一图号。给定的标准版本或装夹条件用 `context` 区分。相同题型换数、换视向等变体共用稳定的 `family`。同一个家族首次出现已被提示时，以后也不计新题。
- 只有确实没见过的用 `mode=unseen`。已见提示、变体、重做、返工、回填旧记录分别用 `hint`、`variant`、`repeat`、`rework`、`archive`。按时间先后检查共同题干和同族题。精确指纹只发现规范化后相同的题，近似题仍需主动标同族。
- 先处理 `review`。同题答案相反时整组暂挂。遇到缺图、错解或多种合理设计，在答案旁加 `hold` 写明原因。确认为版次变更时，保留原解，在 `edition` 给出已核实的 `old`、`current` 标准号、`old_clause`、`current_clause` 条款、`reason` 差异和按新版独立复核的 `answer`。工具只筛查已收录的替代关系，条文与适用性须逐条确认。按 `fresh`、`scored`、`correct`、`unresolved` 一起报告，未决题多时不拿已判题的正确率概括全部新题。

### 复核题面、公称值与解答

同一输入可给 `evidence_checks`。先按原题或实物确定端点、轴向和对象，再将答案放入 `compare`。不用答案选择弧段、推断均布或覆盖设计值。示例均为虚拟尺寸，单位 mm。

```json
{"evidence_checks":[
  {"id":"seat","kind":"nominal","sources":{"bore":36,"pilot":36},"compare":38},
  {"id":"cap","kind":"arc","height":4,"radius":12,"compare":17.89,"display_step":0.01},
  {"id":"ring","kind":"pitch","chord":30,"count":6,"uniform":true,"compare":60},
  {"id":"span","kind":"chain","links":[
    {"key":"p","axis":"x","start":"a","end":"b","value":13},
    {"key":"q","axis":"x","start":"b","end":"c","value":27},
    {"key":"r","axis":"x","start":"a","end":"c","value":40,"reference":true}]}]}
```

- `nominal` 仅核对已确认属于同一公称量的原始标称值。实测极限、间隙、螺纹底径和简化画法比例各自另算。各依据相互矛盾时保留分歧，不按票数选值。
- `arc` 给弦长 `chord`、弓高 `height`、半径 `radius` 中的两项。求弓高如有两解，须从轮廓确定 `branch` 是 `minor` 或 `major`。
- `pitch` 用真实孔心弦长或分布圆 `diameter` 验算另一项。须独立确认均布，`steps` 给跨过的分度数，默认相邻。双孔须再给 `verified_axis`。弧长和弦长不能互代。仅 `arc`、`pitch` 可用 `display_step` 核对显示舍入，不能用作制造公差。
- `chain` 按有向端点复算。反向取 `sign` 为 -1，`limits` 按下、上偏差给出。参考项不能提供定位，缺少贯通路径时待查。

- `fit_grade` 按第 2 部分表 1 独立核对宽度。给 `nominal` 和 `grade`（如 `IT7`），可另给一组毫米制下、上偏差 `limits` 或极限尺寸 `sizes`。不提供等级时也能识别宽度对应的 `width_grade`。500 mm 以内核对 IT01、IT0 和 IT1 至 IT18，超过 500 至 3150 mm 核对 IT1 至 IT18。仅宽度一致不能给出公差带位置。已知单件代号时另给 `designation` 才核对两端位置。题库只认部分答案时，分开核实宽度、位置、表列范围及适用版本。
  - 对照多组候选时给 `alternatives`，用各自名称映射到单组 `sizes` 或 `limits`。先按代号独立复算再比对。只有 IT 时 `matches` 只代表宽度相同。`width_factor` 表示宽度倍率，`deviation_factor` 表示两端偏差都按同一倍率缩放。遇整十倍率先核原件、小数点、单位和标准版本。无解或多解保留给 AI 复核，不能挑最近的代替正确值。
  - 已给出公差带或极限尺寸时，可加毫米读数数组 `readings`，按数值闭区间列出界内、过大、过小及越界量。依据冲突先搁置，不凭这一步判断计量不确定度或签发检验结论。
- `fit` 给同一公称尺寸下的孔、轴下上偏差 `hole`、`shaft`，或者给 `nominal` 和已确认的 `designation`（孔/轴）。按 [GB/T 1800.1-2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A47A713B760F14ABE05397BE0A0ABB25) 复算。用孔减轴，`clearance` 从小到大，最小值为零属间隙配合，最大值为零属过盈配合。两端之差为 `fit_tolerance`。题库的术语含义不清时先核实。

### 工序尺寸与配合比较

`evidence_checks` 的以下两项只复核给定方案。确认实际起算面和工序先后再定封闭环。按[工艺尺寸链的极值法](https://jx.gdgm.edu.cn/skills/portal/blob?key=38715278#page=9)取独立尺寸环，不得把同一尺寸当作两个独立量累计。

```json
[
  {"id":"step","kind":"tolerance_stack","terms":[{"id":"L","sign":1,"span":[16,16.05]}],
   "target":[1.2,1.3],"unknown":{"id":"b","sign":-1,"nominal":14.8},"compare":[14.76,14.78]},
  {"id":"fit","kind":"fit_choice","nominal":28,"criterion":"within","target":[0.019,0.055],
   "options":{"a":"H7/h6","b":"H7/f6"}}
]
```

- `tolerance_stack` 的 `span` 与 `target` 都是从小到大的**实际极限值**，单位 mm。增环取 1，减环取 -1。给直径但只计入半径的环加 `diameter_to_radius:true`。不填 `unknown` 时求封闭环并检查两个边界，`compare` 可给原解区间。反算时 `guaranteed` 是完全互换的最大允许范围，`possible` 仅表示存在某种配对。例中可用范围为 14.75 至 14.80。给 `options` 按代号列出候选数或极限区间，或用 `compare` 核对一组解。无可用范围时先核实两端极值组合及各环占用的公差，不自动收紧工艺。
- `fit_choice` 从已给的配合副筛选。`relation` 只比类别，`equal` 比两个有符号极限间隙，`within` 要求全部可能值落在目标区间内。`target` 也可给配合代号。各选项比较不同配对时去掉 `target`，例如 `"options":{"a":["H7/f6","F7/h6"]}`。向 `compare` 给选项名数组。不能从同宽推断同位，不能从多解擅定生产配合。
- 需要画题解时参考[尺寸公差带与零线](https://www.tup.tsinghua.edu.cn/upload/books/yz/067730-01.pdf#page=5)。将 `{"nominal":28,"designation":"H7/f6"}` 存成 `fit.json`，运行 `python scripts/draw_fit.py fit.json fit.svg`。也可以将代号换成孔轴的 `hole`、`shaft` 两对下上偏差，输入用 mm，图上用 μm。

### 轴承座孔与轴颈

有装配时用 `inspect` 的单件记录，避免重开模型。执行 `python scripts/review_plan.py --input plan.json --assembly-evidence inspect.json --details`。在计划的 `bearing_conditions` 中用完整的装配实例名分别给工况。孔、轴、直径、配合段从模型读取，不需要重填。程序复核同一实例的同轴配合、两圆柱实际重叠区、整周面积和端面配合。挡肩仅给出可能的面，还要核实肩部接触宽度、挡边及倒角。不以匹配名称、单个端面重合或孔径相同判定轴承功能。已有记录缺圆柱面积时重新采集。

只有题面时可在 `evidence_checks` 中直接复算。下面为独立练习的输入。装配工况使用相同字段，去掉前四项。首次使用仍需确认适用规则。

```json
{"id":"outer","kind":"bearing_seat","seat":"housing","nominal":58,
 "scope":"general","family":"deep_groove","grade":"normal","internal_clearance":"N",
 "moving_ring":"inner","load_frame":"stationary","Pr":480,"Cr":6000,
 "structure":"solid","axial":"easy","process":"ground","shown":{"fit":"H7"}}
```

- 先核对 [GB/T 275—2015 第 1 章](https://www.sactc98.com/uploads/1/UploadFiles/20241030144824452.pdf#page=3)。`general` 表示已确认符合该范围的一般工况，本计算限圆柱孔向心轴承、规定尺寸系列、实心或厚壁钢轴、钢或铸铁座、N 组游隙，配合直径大于 1 至 500 mm。机床主轴轴承等特殊用途给 `special`，另查相应技术条件。仅凭普通级、标准件名称或公称尺寸不能决定配合。
- `seat` 取 `housing` 或 `shaft`，按 [GB/T 307.1—2017](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=B9D7F75D39DACF188F7BDDD84045C3A9) 的平均外径、平均内径偏差分别计算座孔减外圈、内圈减轴。型号族见 [bearing_seat.py](../scripts/engine/bearing_seat.py) 中的 `_BALL` 与 `_ROLLER`。`grade` 用 `normal`、`6` 或圆锥滚子轴承的 `6X`。
- 一个套圈转动、另一个静止时指定 `moving_ring` 为 `inner` 或 `outer`，载荷方向 `load_frame` 固定于空间时取 `stationary`，随套圈取 `inner` 或 `outer`。也可直接给本套圈的 `relative_load` 为 `fixed`、`rotating` 或确实方向不定的 `indeterminate`。资料缺失就留空。给同单位的 Pr、Cr 或 `load_class` 的 `light`、`normal`、`heavy`、`impact`。表 2 的 0.06 和 0.12 各归前一段。
- 座为整体或剖分式用 `solid` 或 `split`，轴为实心或厚壁用 `solid` 或 `thick_walled`。按相应套圈相对配合面的轴向要求区分易移动 `easy`、可移动 `possible`、不要求移动 `fixed`。加工方式用 `ground` 或 `turned`。表 3、4 并列值保留候选，多解或无直接对应行时单列疑点。已给的单件代号放 `shown.fit`。理论间隙不替代温差、实际过盈和工作游隙验算。
- 以轴承公差等级核对表 7 的圆柱度与肩部轴向圆跳动，后者相对实际配合段轴线。表 8 的粗糙度由配合直径的 IT 等级、尺寸段和工艺确定。端面和圆柱面分开核对。已知值填 `shown` 的 `cylindricity_mm`、`shoulder_axial_runout_mm`、`runout_reference`、`seat_ra_um`、`end_ra_um`。不另改检具的基准顺序。JS 按 GB/T 1800.2—2020 表 7 保留半微米，和 GB/T 275—2015 资料性附录有差异时列出 `informative_annex_limits_mm`。复算结果只供确认，不直接写入图纸。

### 从成品要求反算加工公差带

按[配合的选择方法](https://www.tup.tsinghua.edu.cn/upload/books/yz/067730-01.pdf#page=24)先确认功能、基准制和加工条件。下列 `fit_inverse` 只列出满足数值限制的候选，不直接写入模型或用户规则。

```json
[
  {"id":"range","kind":"fit_inverse","nominal":32,"basis":"either",
   "grade_difference":[0,1],"target":[0.012,0.080]},
  {"id":"finish","kind":"fit_inverse","nominal":32,"target":"H8/f7",
   "radial_layers_mm":{"hole":[0,0],"shaft":[0.008,0.012]},"compare":"H8/e6"}
]
```

- 目标给出配合代号时，孔、轴分别按成品公差带验收。只规定最小至最大有符号间隙时，给 `target` 数组及 `basis`。基孔制用 `hole`，基轴制用 `shaft`，两种均可用 `either`。孔级减轴级的允许差填 `grade_difference`。条件未规定时不要臆定。
- 有镀覆等增厚工序时，分别确认孔、轴实际参与的**单面**有效层厚上下限和最后一道工序。孔径减去两倍层厚，轴径加上两倍。未处理的一侧明确填 `[0,0]`，哪侧处理不清就留空待核。厚度范围倒置时核对原件，禁止猜小数点。若后续磨削、几何变形或厚度关联改变了极限条件，另行分析。
- `required_before` 给确保所有组合成立的加工前范围，`candidates` 仅在已核实的公差带内按可用总宽度排序。没有收录可用代号与理论范围为空分开判断。用 `compare` 核对提出的加工代号，`comparison.failed` 单列孔、轴、间隙或工艺条件不合的项目。
- 对照图沿用 `draw_fit.py`。输入可改为 `{"cases":[{"label":"加工","nominal":32,"designation":"H8/e6"},{"label":"成品","nominal":32,"designation":"H8/f7"}],"columns":2,"common_scale":true}`。将各侧 `hole_after` 和 `shaft_after` 填入图例的 `hole`、`shaft` 即可绘出实际镀后公差带。

### 圆柱压簧剖面

只读练习用 `kind=spring_section`，给 [GB/T 4459.4-2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D76906D3A7E05397BE0A0AB82A) 及确认为两端并紧磨平、自由状态的圆钢丝弹簧。按[课程第 5–11 页](https://courses.gdut.edu.cn/pluginfile.php/671539/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6%E4%B8%8E%E5%B8%B8%E7%94%A8%E4%BB%B6-%E7%AC%AC6%E8%8A%82%E5%BC%B9%E7%B0%A7.pdf#page=5) 核对有效圈、支承圈和高度关系。只画出右旋不能证明实物为右旋。必须保证方向时给 `hand_required:true` 和已确认的 `hand`。已有图用 `shown.hand_note` 核对技术要求，图示旋向另记 `depicted`。标准条款和教材约定分开核对，参见[旋向要求的变化](https://wlxy.yangtzeu.edu.cn/__local/E/99/6E/C1BD01FFD9788E5DCE3232BED03_E52E1DFD_78536.pdf?e=.pdf#page=36)。

```json
{"standard":"GB/T 4459.4-2003","ends":"closed_ground","wire":4,"outer":34,
 "pitch":10,"active":6,"support":2.5,"hand":"right"}
```

题目明确采用 EGD 课程的水平压簧简图时，`draw_spring.py` 可读 `{"kind":"spring_symbol","profile":"EGD","length_mm":48,"height_mm":14}`。尺寸为图上包络，折线段数不等于弹簧圈数。勿将此课程记号套用于国标零件图。

将练习条件保存成 JSON，可运行 `python scripts/draw_spring.py job.json section.svg`。可另给 `mean`、`inner`、`total`、`free` 对算，图中圈数省略时仍按全部有效圈计。剖面绘图只用课程中的 2.5 支承圈构造。不同端形、载荷下高度或不确定的图样另核，不依据示意图修改产品参数。

### 视图比例与练习量图

按 [GB/T 14690-1993](https://it.szu.edu.cn/__local/4/B8/E1/8CFB15C46DAB5C768983F948F7D_A24843EA_11D38.pdf#page=1) 第 3 条以图上长度除以实物长度。大于 1 为放大。新箱体主视图和裁剪剖视图没有指定比例时，在满足图幅和标注余量的前提下按表 1、表 2 选取。局部图相对母图放大后，图上尺寸仍可小于实物。保留已确认比例及实物注值。

练习的单选题可在首答登记 `"scale_task":{"scales":{"A":"1:2","B":"2:1"},"find":"enlargement"}`，类别也可选 `full` 或 `reduction`。程序复算全部选项，重复换序不计新题，答案与比例冲突则待核。单独复算用 `kind=drawing_scale`，可另给实际尺寸 `actual_mm` 和印刷答案 `published`。

仅用于题干明确要求量图的作图练习。正式图样按 [GB/T 4458.4—2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7A185D3A7E05397BE0A0AB82A) 第 3.1 条认注值。原生出图从真实几何及确认的工艺取值。缩印、扫描和截图不能作为设计尺寸来源。

1. 在同一缩放区域量取水平或竖直的投影实长。按线条中部、实际箭头起止点或孔心量，不把外缘笔宽算入。给全段的纸面读数误差 `error_mm` 和题目取整步长 `round_mm`。两向分别用至少两个不同长度的已知尺寸 `given_mm` 校准，不拼用其他题、局部放大图或解答页的比例。
2. 没有校准尺寸且有独立依据认为题面按整格绘制时，可另给 `grid_mm` 和合理比例范围 `scale_band`（纸面长度除以实际长度）。程序求所有相容区间，无解或多解不填，唯一解也只给 `candidate_mm`，交给 AI 找独立证据。题目要求取整本身不能证明原图按整格绘制。
3. 扫描题用 `python scripts/read_projection.py crop.png --plan read.json`，计划中只给 `print_spans`。填 `measure_print:true`、同区已知的 `pixels_per_paper_mm`、`error_mm`、`round_mm` 及 `observations`。每段给 `id`、`axis`（x 或 y）和 `regions` 两个像素矩形，按左、上、右、下取左闭右开区间，分别框住两端的垂直于量取方向的直笔画。用笔画中线算长。校准段另给题面明示的 `given_mm`，不能拿假定建模单位当作校准。扫描后缩放未知时只比投影关系。
4. 同一实际跨度应联查。用 `links:[["U-base","L-base"],["U-hub","L-hub"]]` 分别关联底板与凸台各自的投影起止点，原始读数也可交给 `practice_scale`。明确横竖等比时给 `uniform:true`。取整前核对所有跨度能否由同一比例解释。优先按 `recheck` 检查深度起算面、漏线和局部缩放，不在冲突区选一个好看的整数。
5. 交卷后单独用 `exercise_scale.diagnose(item, graded)` 核对全部题号和原始读数。若答案与同一缩放相容，保留原首稿和判断依据。无共同区间时查返回的两个冲突读数。不得倒推答案或把比例问题记成国标版本差异。

```json
{"evidence_checks":[{"id":"print","kind":"practice_scale","measure_print":true,
  "round_mm":1,"error_mm":0.03,"observations":[
    {"id":"span","axis":"x","paper_mm":54,"given_mm":60},
    {"id":"land","axis":"x","paper_mm":18,"given_mm":20},
    {"id":"offset","axis":"x","paper_mm":11.7}]}]}
```

### 从箭尖追到起算面

对齐后的同一投影内，给出 `tips` 的两个箭尖。也可以逐端给三角形的三个实顶点，由程序识别尖端。纸面坐标可用毫米或等比例像素，`epsilon` 是该坐标系中读点的最大误差。它不改变任何标注值或制造公差。

```json
[
  {"id":"centre-height","kind":"witness_chain","direction":[0,1],"epsilon":0.15,
   "stations":{"bottom":[45,12],"seat":[38,22],"bore":[12,69],"roof":[28,95]},
   "links":[{"key":"foot","tips":[[0,12],[0,22]],"value":6},
            {"key":"lift","tips":[[95,69],[95,22]],"value":32},
            {"key":"cover","known":["bore","roof"],"value":15}],
   "tips":[[100,12],[100,69]],"compare":38},
  {"id":"inclination","kind":"angle_witness","epsilon":0.01,
   "rays":{"level":[[-40,0],[33,0]],"incline":[[-10,-10],[18,18]],"end":[[0,5],[0,30]]},
   "tips":[[10,0],[7.071,7.071]],"targets":["level","incline"],"minor":true,"compare":45}
]
```

- `witness_chain` 从箭尖沿尺寸界线追到端面、孔心或相切位置。`direction` 取尺寸线方向。界线倾斜或使用轴测图时另填 `extension_direction` 表示实际界线方向，例如 `[0,1]` 表示竖直界线。每次只沿一组互相平行的界线核对，`epsilon` 取垂直于界线的读数误差。用标注值 `value` 复算，`via` 列实际经过的尺寸段。只在另一投影已独立确认同名要素时才用 `known` 引入已知量。投影重合、次序矛盾或缺少起点时停止推算。不能自行分拆尺寸或靠近似投影长度猜缺项。
- 对称件只画一半或略大于一半时，先核实这一段的对称依据，按 [GB/T 4458.4—2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7A185D3A7E05397BE0A0AB82A) 第 4.2.5 条识别单箭头。给 `witness_chain` 补 `"half_view":{"center":"轴","pairs":[["左外","右外"],["左槽","右槽"]]}`，各站位按同一投影配准。题目或已核实模型必须支持这些配对。只在半图确实省去另一箭头时给一支 `tips` 和无箭头端 `tail` 的坐标。画到断裂处时同时给界限点 `break_at`。已知尺寸段也可采用这个画法。双箭头仍量实际两端。按 `terms` 的正负与倍数回算，`nominal_only` 表示仅能求公称值，不据对称关系推配合偏差或生产公差。
- `angle_witness` 给各条棱边、中心线或延长线上的两个点。保留所有可能的候选。程序按尖端找支承线并求顶点，也可用独立读出的 `vertex`。弧上内点 `through` 与明确的 `minor` 二选一。后者为真取劣弧，为假取优弧。若要核实指定的两条线，另给 `targets`，不靠它排除多解。量图值与参考值之差在读数分辨范围内也要复核，不能直接写入模型。

### 从重合投影分辨圆孔和直槽

遇到正视有多对孔壁、侧视只见一对时，先按孔壁起止高度和直径标记配对。同一投影可被多孔共用。两向跨度不等时，不能先把较大的线性尺寸当作孔径，再从另一投影补一个盲孔。

```json
{"model":"base.step","order":"xyz",
 "opening_views":{"kind":"opening_views","id":"base","complete":true,"profiles":["circle","slot"],
 "front":[{"id":"left","center":-17,"span":9,"z":[0,7]},
          {"id":"right","center":17,"span":9,"z":[0,7]}],
 "side":[{"id":"both","center":1,"span":6,"diameter":true,"z":[0,7]}]}}
```

- 先独立复算。取内层 `opening_views` 放到 `review_plan.py` 的 `evidence_checks` 中。按同一原点和正向填写实长、中心坐标和孔壁两端的高度。数值来自尺寸或几何证据，不能量截图。明确标直径才填 `diameter:true`。两视图完整覆盖同一范围才填 `complete:true`。
- 只处理平行通孔，`profiles` 须有独立依据限定为正圆孔、两端等半圆且平行坐标轴的直槽或二者。图中信息不足以排除矩形口、斜槽、沉台等结构时省略该项，仅保留候选。仅有独立数量依据才给 `count`。多种配对能解释同一组投影时找孔口正视图或装配位置复核。
- 示例两条直槽共用侧投影，各宽 6、总长 9、端距 3。用整份输入运行 `python scripts/check_stack.py job.json`，按相同高度段检查 STEP 的全部相应通孔和槽。三个轴依次对应主视图横向、侧视图横向、孔深方向，按需换序，坐标先按模型符号换算。回查 `missing`、`unexpected` 和附近未归入通孔的 `other_walls`。原生出图需重新绑定两端圆面及共同侧壁。

### 区分孔槽大小与定位

对一个正圆孔或两端等半圆的直槽，用 `evidence_checks` 中的 `opening_witness` 一次核对多个方向。只给原题箭尖和注值。图面坐标用于确定对应关系，不能量出公称值。

```json
{"id":"window","kind":"opening_witness","epsilon":0.1,
 "centres":[[20,15],[60,15]],
 "rims":{"along":[[12,15],[68,15]],"across":[[20,7],[20,23]]},
 "stations":{"across":{"top":[0,42]}},
 "links":[{"key":"loc","tips":[[5,42],[5,15]],"value":21},
          {"key":"distance","tips":[[20,-4],[60,-4]],"value":32},
          {"key":"span","tips":[[12,-12],[68,-12]],"value":44}]}
```

得到端距 32，总长 44，槽宽 12。删除总长后只缺宽度。21 的界线落在上边和槽中心，不能用它补宽。程序自动沿两个投影方向分配端点。`centres` 的两个点定义槽长方向 `along`。圆孔给一个中心和 `along` 向量。轴测图显式给另一投影向量 `across`，省略时按垂直处理。`rims` 取各方向的真实边界站位，斜投影按相切母线或端弧轴向顶点定位。未辨认的边不填。`epsilon` 用图面读数误差。多个目标重合时查另一投影。

半径已独立读清可给 `{"key":"end","known":"radius","value":6}`。参考尺寸标 `reference:true` 不参与求解。按 `attachments` 找每段归属，`via` 给出线性组合，`missing` 只列还需确定的尺寸。`tentative` 有歧义，不作为依据。仅在首做后给 `compare` 字典核对答案。

### 分开核对孔标注的各层

`evidence_checks` 内每项只读同一实际入口或已确认孔系。先认准引线所指孔，再直接给原生读回或题面的完整 `callout`。不清楚的字符留作疑点。重复层、两侧不同的孔口应拆开。

```json
[
  {"id":"tapped","kind":"hole_callout","measure":"thread","callout":"3-M10×1-6H↧9\nØ9贯穿","compare":"M10x1"},
  {"id":"pilot","kind":"hole_callout","measure":"sink_depth","callout":"Ø7通\n⌵Ø13×90°","straight_intersection":true},
  {"id":"flat","kind":"hole_callout","measure":"spot_depth","callout":"⌴Ø18↧2.5",
   "sources":[{"origin":"model","feature":"flat","values":{"spot_depth":2.5}}]}
]
```

`read` 分列数量 `count`、螺纹规格 `thread`、等级 `thread_grade`、牙深 `thread_depth`、底孔直径与深度 `pilot_diameter/pilot_depth`、沉孔或锪平的直径与深度 `spot_diameter/spot_depth`、埋头孔的口径、轴深与全角 `sink_diameter/sink_depth/sink_angle`。未注的深度不能作为贯穿证据。按明确的攻通或钻通条件分别给 `thread_through`、`pilot_through`。螺纹规格按完整代号比对，忽略绘制线宽和量图比例。

`sources` 中 `feature` 对应本项同名字段，省略本项字段时按 `id`。同一被测量的 `native`、`model`、`print` 参与复算，每条提供原文或已核实的 `values`。不同要素、比例估读 `scale` 与教学画法 `convention` 不参与。相互矛盾、量的类型不符或缺依据时转入待复核。

判定底孔终止时用 `measure:"pilot_through"`。只见入口圆或只给直径时保留 `exit_or_floor`。有同一孔完整轴剖材料边界，可在 `sources` 加一项。

```json
{"origin":"axial_section","feature":"pilot","section":{
 "entry":[[-3,0],[3,0]],"back":[10,18],"complete":true,"epsilon":0.01,
 "loops":[[[-10,0],[-3,0],[-3,11],[0,13],[3,11],[3,0],[10,0],[10,18],[-10,18]]]}}
```

`entry` 为入口两角，`back` 是已确认的对向外端面点，`loops` 按各封闭材料轮廓逐点给入。只给过真实轴线的完整直边截面，排除剖后可见线、剖面线、装饰螺纹和相邻零件。程序沿两壁识别平底、钻尖、出口和中间断开的同轴孔段。示例中 `wall_end` 到达直壁终点，`tip` 为钻尖，两者均在图面坐标系。只判底孔通盲，孔深和牙深分别找独立依据。局部出壁后又遇实材时查 `local_exit`，保留后方阻挡供复核。

仅在确证锥面到直孔完整交线、同一起算面、无圆角或其他台阶时启用 `straight_intersection`。由口径、直孔直径、轴深、全角中的三项反算第四项，结果置于 `derived`。有螺纹时核实与锥面相交的实际直径。外文资料已明确采用轴深加全角的 `CSK … AT …°` 时才开 `axial_at`，未带直径或深度符号的普通乘式仍交复核。上述开关仅适用于该项。

### 核对包容要求和实体要求

按 [GB/T 38762.1-2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A47A713B766D14ABE05397BE0A0ABB25) 和设计确认项处理。单个轴径 `journal`、过轴直径 `section_diameter` 及单个光孔或止口 `solid_bore` 可在 `spec` 已指定极限偏差或配合时给 `"envelope":true`。程序在尺寸公差后加原生 Ⓔ，复开同时核对符号、配合和偏差。未指定就不添加，不从公差带代号推定。

以下两行分别放进 `evidence_checks`，输入为直径毫米数。轴给最小外接直径，孔给最大内接直径。`local_range` 给两点尺寸的实际极值。两项缺一时标记需补证。下例的轴各局部尺寸虽都在范围内，外接边界仍超 0.002 mm。结果用于复算题目，不替代实物测量和不确定度评定。

```json
[{"id":"outer","kind":"envelope","member":"shaft","size_range":[31.975,32],
  "local_range":[31.98,31.997],"minimum_circumscribed":32.002},
 {"id":"inner","kind":"envelope","member":"hole","size_range":[32,32.025],
  "local_range":[32.004,32.023],"maximum_inscribed":32.001}]
```

按[GB/T 16671-2018](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=7643B2F2512D267CE05397BE0A0AAF6A)确认适用范围。对圆柱孔或轴，`evidence_checks` 每行可写一个被测轴线的直径公差带，例如

```json
{"id":"pilot","kind":"material","member":"hole","condition":"MMR",
 "size_range":[24,24.12],"tolerance":0.04,"uniform_diameter":24.03,
 "zone_error":0.071,"compare":{"virtual_size":23.96,"allowance":0.07}}
```

`member` 选 `hole` 或 `shaft`，`condition` 选 `MMR`、`LMR` 或 `independent`。极限尺寸 `size_range` 按小到大填实际直径，`tolerance` 和可选的误差 `zone_error` 均按公差带的直径填。只有题目明确截面形状正确且处处同径时才给 `uniform_diameter`。例中允许直径为 0.070 mm，误差超出 0.001 mm，列入 `ai_review`。缺少均一直径时仅计算能确定的边界和上限。实物检验还须按适用规则验证实际轮廓和功能边界，不凭一个测点判合格。

文字题漏给公差值时可以省略 `tolerance`，明注零公差才填零。对 MMR 或 LMR，`specified_at` 是给定几何公差对应的实体直径，`max_at` 是能取得最大补偿的另一极限直径。`max_bonus` 只是增量。缺少原注公差时不算实效边界、容许总量或余量。被测要素格的符号看不清时省略 `condition` 送审，只计算最大、最小实体尺寸。不要从参考答案倒推符号或公差。

已确认的被测轴线要求可以写入 `gtol.frames`。例如 `[["PERP","D0.04 M",["A"]],["STRAIGHT","D0.01 M",[]]]`。数值后空一格加 `M` 或 `L`，程序分离数值与原生符号。父直径须有已确认的极限尺寸或可解算的公差带。两行各自复算。核算时 `kind` 选 `material`，把一行原生 `frame` 传入即可，例如 `["PERP","D0.04 M",["A-B"]]`，不要再传 `condition` 和 `tolerance`。生成时 `size_controls` 按视图和尺寸登记明示要求，按实测柱面的内外方向解算各行 `material`。复开用同一批原生记录核对偏差的数值与方向、孔轴配合代号、括号、字高及公差框归属。不支持的基准实体要求、可逆要求、组合修饰符需单独确认，不得删掉符号继续。

### 核对投影法和识别标记

按[适用投影法](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=1072044E4F129FBC0423C354C2D6FE51)和[识别标记图例](https://www.mmpt.edu.cn/__local/4/59/1A/9118B16768A3E8221315F6AE44F_6C6C3DC7_E3A48F.pdf)分别读标题栏和基本视图。给 `evidence_checks` 一条记录即可。

```json
{"id":"sheet","kind":"projection","method":"third","views":{"F":[40,80],"U":[40,120],"R":[110,80]},"symbol":{"ends":[[[16,-3],[16,3]],[[28,-6],[28,6]]],"circles":[[6,0,6],[6,0,3]]}}
```

`method` 为已明确的 `first` 或 `third`。未知时省略。可只给 `views` 或 `symbol`。基本视图用同一模型点投影到图纸的位置，排除移位视图、局部图和辅助图。图像坐标向下增加时给 `"y_down":true`。两条端线各给两端点，同心圆依次给横坐标、纵坐标、半径。尺寸单位在同一次核对中统一，读取分辨率用 `resolution` 表示。仅在制式已定且基本视图不冲突时，用 `proposed_symbol` 核对标记应如何调整，整组镜像不会改变投影法。此处不改原模板。原生出图仍须通过现有的第一角视图核验。

### 从题图读投影标记和视图方向

两张对正、等比例、轮廓完整的正视和俯视图单独裁在同一张图上。正视横孔与俯视同心环对应时，`recover_views.py crop.png --sketch --pair FU` 自动比较近远两侧孔边，允许中间有一条对正的共用中心线。先核查原题确实给全隐线，才能加 `--hidden-complete` 判定开口侧。只通入内腔时，截断本侧横孔，不在对侧增加孔口和相贯线。返回 `local_port_only` 仅解决横孔，继续处理其余结构。也可单独用 `{"radial_port":{"method":"first","hidden":true}}` 核实同心直筒某个直径不变的区段。第一角俯视在下，第三角选 `third`。要求横孔正对观察者、轴线正交穿过筒心且远离台阶，已明确显示全部不可见轮廓才给 `hidden:true`。程序核查正视孔口、两壁和俯视成对孔边，返回 `near`、`far` 或 `both` 及归一化的左视相贯轮廓采样。给 `expect` 可和原判断比较。孔边不成对、缺隐线或不止一个解时单列。两侧有孔不能据此推定为一次通钻，也不能推断牙深或实物尺寸。需要 OpenCV。

同一平面内的直壁槽可用 `{"slot_face":{"side":"right","opening":"top"}}` 单独检查。选一幅平行投影的轴测图，槽所在的矩形端面朝左或朝右，口朝上或朝下。可在对象内给像素裁区 `box`，也可用原图的左上、右上、右下、左下四个角点 `corners` 代替 `side`。在该面的方向上分段比较槽宽，区分平行、内宽、内窄，对应 `parallel`、`wider_inside`、`narrower_inside`。给 `expect` 可查选项冲突。仅辅助识图，不据此取公称值，非矩形面、透视图及遮挡不清的槽另核。`side` 自动寻角需要 OpenCV。

对允许使用的本地题面截图，装有 NumPy 和 Pillow 时运行 `python scripts/read_projection.py sheet.png --plan points.json`。先查投影法再给视图命名。只查标记可省去计划参数。程序不打开 PDF。

```json
{"box":[12,500,480,710],"resolution":2,
 "targets":{"v2":{"front":[122,94],"point":[368,94]},
            "v3":{"front":[122,94],"point":[122,360],"shown":"U"}}}
```

`box` 可省，给出时为标题栏在原图的左、上、右、下像素坐标。程序核对水平圆台的斜边、两端、同轴线和同心圆。过小的符号先放大原始页面再读，外圆半径尽量大于 10 像素。检测到多个标记时缩小标题栏范围。未读到、标记冲突或视图移位时保留疑点，结合视图箭头、明确的设计规定或非对称结构核对。

`targets` 中逐对给出主视图和目标基本视图的同名点。图像左上角为原点。仅适用于投影对齐的基本视图。已有答案可填 `shown` 供核对。输出 `U` 俯视、`D` 仰视、`L` 左视、`R` 右视。对有沉孔、螺母或装配止口的结构，再核对可见开口朝向。移位图、旋转视图和剖视按各自箭头与标记读取。不能用图上位置改写 SOLIDWORKS 的投影设定。

### 半视图保留哪一侧

先确认对称性、观察方向和课程或客户采用的保留半边约定。完整外观配观察者一侧，全剖配经过中心剖切后留下的一侧。例如俯视图只给前半，按[技专统测第 39 题释疑](https://web1.tcte.edu.tw/EXAM/Confirm/109year/109Confirm_4-01-2.pdf#page=6)配前视外观。前视过中心全剖时，按[识图练习第 39 题](https://onlinetest.tw/btest/collection/90001/90001.pdf#page=2)留后半。第一角或第三角决定视图排布，不能仅靠纸上位置判断保留的材料。其他项目要核对适用规则。

```json
{"id":"half","kind":"half_projection","convention":"retained","parent":"F","view":"U",
 "symmetric":true,"origin":[10,20],"bounds":[0,0,20,40],"form":"full_section"}
```

在 `evidence_checks` 中给母图、相邻基本视图及分界线上的点。坐标向上为正，像素向下时加 `y_down:true`。可给未省略前投影的坐标范围 `bounds`，按最小 x、最小 y、最大 x、最大 y 排列。上例给出后半 `B`，目标范围 `[0,20,20,40]`。按模型毫米、坐标向上输入时，可把已确认的范围直接用于投影核对的 `window`。

给 `ink` 列出实际轮廓沿保留方向的最小、最大点，去掉中心线、对称符号和标注。也可用 `shown_side` 指明给出的模型侧。省略 `form` 时反查相容的 `exterior` 或 `full_section`。有冲突先核实源图，不擅自裁图。此法只判断配对关系。半剖、局部剖、旋转剖和非对称结构另查。

### 旋转剖和转正视图

读到折转剖切线时先按[旋转剖示例及剖切面后的投影](https://it.szu.edu.cn/__local/0/F5/A5/253FE48A3D8D6E2E3A29B6AD5DD_5895FB86_64946.pdf?e=.pdf#page=10)核对剖切位置与观察箭头。只把题意要求转动的结构及关联部分按真距展开。剖切平面后的独立结构仍按原位查显隐。切到孔后的断面空白，但后方孔口、内缘等可见轮廓仍须保留。

```json
{"id":"fold","kind":"aligned_projection","parent":"F","view":"L","centre":[0,0],"section":true,
 "legs":{"up":{"point":[-30,40],"arrow":[4,3]},"down":{"point":[0,-50],"arrow":[1,0]}},
 "features":{"axis":{"point":[-18,24],"leg":"up","role":"bore"},
             "arm":{"point":[0,-30],"leg":"down","role":"longitudinal_spoke"},
             "rear":{"point":[20,15]}}}
```

- 在 `evidence_checks` 给母图上以毫米计的点，右、上为正。原点可平移。`legs` 给折点向每一侧的射线上一点及箭头指向。实例中孔距轴 30，原位高度 24。后部独立点不填 `leg`，高度仍为 15。位置相对折点，`axis` 给目标视图坐标方向。不能据此断定后部点可见。
- 核对已有结果可加 `shown_mm`。明确沿厚度中间纵剖时用 `longitudinal_rib` 或 `longitudinal_spoke`，确认是切到实体腹板时用 `web`，实际剖面线状态填 `hatched`。空白区域和实际材料边界分开看，镜像后同一实体的剖面线仍要同向同距。
- 转正外观用 `section:false`，每个支臂只填射线上的 `point`，保留原位的特征不填 `leg`。例如 `F` 到 `U`，中心为 [0,0]，臂端孔在 [24,-18]，转正后横坐标 30。不可将转正后的坐标回写成原三维的水平定位尺寸。只有 `usable` 成立才采用本站位方案。真实剖面面积、偏切孔口和非径向结构须另核。

### 从未标视图找剖切行

已知制式或读到标记、两基本视图等比对齐时，用 `section_register`。把正面剖视图与未知母图中的同一模型点给 `front` 和 `parent`。只识别母图时填到这一步。用 `symbol` 识别时字段同上。不能对移位或旋转视图投票。

```json
{"id":"cut","kind":"section_register","method":"third","y_down":true,
 "front":[30,10],"parent":[30,80],"section":{"axis":30,"face":50},
 "rows":[{"id":"a","at":68,"marks":{"axis":30,"face":48}},
         {"id":"b","at":87,"marks":{"axis":30,"face":50}}]}
```

`section` 与 `marks` 按同名特征给沿公共投影方向的单坐标，俯仰视图用横坐标，左右视图用纵坐标。按母图列全候选，`at` 为垂直于剖切线方向的绝对坐标。这里母图在下方且为第三角，故为仰视图。两处轴线相同，端面位置只与 b 一致，切线在 y=87，两端箭头沿图像正 y 方向。不能排除其他候选时保留疑点。复核首图可加 `"shown":{"view":"D","at":87,"arrows":[[0,6],[0,6]]}`，两个箭头均给从尾部到尖端的方向向量。

### 三视图中的折管有几种走法

只录入一条无分支的完整中心折线。横竖折管可用两个方向，含斜管时要给三个轴向的投影。排除参考框、轴线和标记。用 `python scripts/draw_projectors.py 管线.json --sheet 管线.svg`。输入与输出的三维坐标用 mm，X 向右，Y 向后，Z 向上。此例为先沿 X，再沿 Y，最后沿 Z 的管线。左视图的横坐标为 −Y。

```json
{"id":"route","kind":"pipe_route",
 "given":{"F":[[[0,0],[30,0]],[[30,0],[30,18]]],
          "U":[[[0,0],[30,0]],[[30,0],[30,12]]],
          "L":[[[0,0],[-12,0]],[[-12,0],[-12,18]]]},
 "ends":[[0,0,0],[30,12,18]]}
```

- 没给端点时省略 `ends`。闭合回路用 `closed:true`。只在图示折点和明确给出的 `stations` 各轴位置内枚举。各段重新投影后合并核对，不能将投影交叉直接当成接头。无解时先看 `unsupported` 和 `unreachable`，检查对位方向及漏线。超出搜索上限时不凭部分结果定案。
- 多解时逐图显示，橙色段有差异，圆圈提示一处能区分方案的空间位置。用模型或独立剖面核实 `inspect.midpoint` 后才放入 `via` 或 `avoid` 三维点清单，复算余下方案。不能用推测、总长或两端重合排除其他走法。图中端点留白防止误读，`projected_crossings` 计各方案非相邻段的投影交接。正等轴测需要固定视向时指定 `eye`，如 `[-1,-1,1]`。斜二轴测给 `"style":"cabinet"`，Y 轴向左上缩半，不设 `eye`。若指定视向使一段线积聚成点，`end_on_run` 保留三维解并暂停绘图。仅有投影交叉时仍须核实深度。
- `centerline_mm` 仅为中心折线几何长度。管径、实际弯曲半径、接头、下料及油路贯通另查。若题意只允许一个解且仍有分歧，保留待核。

### 由两向投影复原真实长度和斜面

核对斜面真形用 `auxiliary_transfer`。在 `parent` 给整个斜面投成线的两端 `trace`，在另一基本视图 `source` 给同一面的有序外轮廓 `outline`，可用 `marks` 按名称登记孔心。各视图等比例、坐标向右向上，未标定时用 `units: "px"`。不要把整件外形当成斜面边界。

- 视图按投影关系排布时给 `aligned_at`（辅助图内一点）和 `method`，或从 `principal` 的基本视图同名点、投影法标记判别。移位视图只按母图上的 `arrow` 投射方向，不按摆放位置猜测。
- `options` 按名称给各候选的 `outline` 和对应 `marks`。逐角点比对，只允许平移及改变遍历顺序。`reverse_matches` 仅表示反向观察能对上，不能以镜像代替。两向相同则靠箭头、实际入口和装配面定向。该项只求单面真形，整件遮挡另核。
- 复斜面需二次换面时，用 `parent_outline` 替换 `trace`，与 `outline` 同起点、同顺序配对，孔心也给 `parent_marks`。按先后给 `passes` 两项，每项给当前母图内的 `arrow` 向量，或注明投影法并给指向下一视图所在侧的 `side` 向量。先查 `intermediate` 内角点是否积聚成线。第一换面中重合的点仍保留各自的深度，第二换面按真实跨度复核。

补第三投影时，先配准两个视图。坐标右正、上正，视向按实际 F、B、U、D、L、R。相应顶点按同一顺序给出，面在一个视图积聚为直线时给完整的 `trace`。两点线段可用 `divide` 指定内分比。`shown` 只核对已配准的投影，不推测遮挡。

```json
{"evidence_checks":[{"id":"step","kind":"projection_pair","given":{"F":{"vertices":[[0,0],[12,0],[12,8],[9,8],[9,4],[0,4]]},"U":{"trace":[[0,4],[12,-4]]}},"target":"L"}]}
```

练习时，可把上例的 `given` 和 `target` 两字段作为 `projection_pair` 对象随 `view` 首答登记，可选 `resolution` 及 `divide`。已知图形仅缩放、平移或换遍历顺序时，配合 `--history` 识别重复。解析重绘了题图时，在解答的 `key_given` 中按同样结构只给原题已知的两投影。积聚线斜率反号、原图形不对应或无法配准时转待核。

只对已配准、等比例、有公共 XY 轴的正投影使用 `projectors`。先在各视图找到同一实体点，再按[点、线和面的投影](https://egyankosh.ac.in/bitstream/123456789/29722/1/Unit-3.pdf)逐点配对。不要拿视图中心、未配准的两张截图或粗略示意图量尺寸。

```json
{"evidence_checks":[{"id":"web","kind":"projectors","points":{"A":{"front":[0,-3],"plan":[0,-8],"quadrant":"IV"},"B":{"front":[6,5],"plan":[6,-8]},"C":{"front":[6,5],"plan":[6,-2]}},"edges":[{"ends":["A","B"],"measure_in":"front","compare":{"true_mm":10}}],"faces":[{"vertices":["A","B","C"]}]}]}
```

公共轴默认从原点向右，图纸向上为正。移位或旋转的公共轴给 `axis:[[x0,y0],[x1,y1]]`，按 X 到 Y 排列，图像纵坐标向下时给 `y_down:true`。比例给 `mm_per_unit`。正面离轴距离为高度，水平投影离轴距离为深度，前负后正。点在水平面、正面或交线上分别记 HP、VP、XY，区别于整张图的第一角或第三角画法。

只有要量实长时才写 `measure_in`。例中 AB 的俯视长 6，正视为实长 10。可按 `true_views` 另选 `front`、`plan` 或 `side`。查 `ht`、`vt` 的 `edge`、`extension`、`contained`、`parallel` 区分线段相交、延长后相交、线在面内或平行。对答案时可在 `compare` 分别给 `true_mm`、`dx_mm`、`front_mm`、`plan_mm`、`side_mm`、`hp_deg`、`vp_deg`，后两项为空间直线与投影面的锐角或极限角。仅在读数分辨率已知时设置 `resolution_mm` 和 `angle_resolution_deg`。平面用有序边界点，输出 `uv_mm` 为同序的平面内坐标。若无实形基本视图，结合实体和进刀方向确定辅助投向。法线的正反向、遮挡与加工意图还要另查。

已从实体或题干确认是正圆，可用 `{"id":"rim","kind":"circular_projection","diameter":40,"confirmed_circle":true,"minor":{"front":0,"plan":24},"compare":{"plan":{"plane_deg":{"value":53,"step":1}}}}`。用同一圆在互相垂直的主、俯、侧视图中的完整短轴，积聚成线时给 0。按实体毫米计算，不能直接用倾斜椭圆的外框宽高。观察值有取整时也写成 `value` 和完整步长 `step`。

三正投影的短轴平方和等于直径平方。各视图的 `plane_deg` 是圆面与投影面的夹角，`axis_deg` 是法线与该投影面的夹角。返回一个数时唯一，两个数为可行上下界。比较结果不收紧输入条件。出现冲突时按 `implied_minor` 反查解答要求的短轴，另找证据确定法线朝向。只给椭圆轮廓时不得推定空间正圆。

### 两点、两段或点到直线的最短距离

用 `python scripts/draw_projectors.py 作图.json --sheet 实长.svg` 复原同名点、最近点和实长直角三角形，也可把输入作为一条 `evidence_checks`。正面及俯面坐标遵循上节的公共轴。直线平行于相应投影面时，才在能显示直角的视图标垂足。

```json
{"id":"gap","kind":"projection_distance","features":[["P"],["A","B"]],"points":{"A":{"front":[0,10],"plan":[0,-2]},"B":{"front":[18,10],"plan":[18,-2]},"P":{"front":[7,14],"plan":[7,-5]}}}
```

默认求有限线段。只在明确量轴线时给 `"extend":[false,true]`，表示第二组可延长。检查 `where` 和 `parameters` 区分端点、垂足及延长线。重叠平行段的最近点不唯一。这里算的是中心线或所给边之间的距离，实体间隙另查实际轮廓。

仅题面明示可按图量取且两图均匀缩放时，去掉 `mm_per_unit`，另给 `"measure_print":true,"decimals":2,"print_scale":{"uniform":true,"bar_units":250,"length_mm":50,"bar_error":0.2,"coordinate_error":0.1}`。后两个数为校尺全长及配准后单坐标的绝对误差上界，与量图使用同一读数单位。有限线段按比例和点位误差共同计算保守范围 `range_mm`。末位不可靠时转复核，不能把 `length_mm` 的估计值当成唯一答案，也不因参考答案落在区间内就算答对。无限延长时不套用有限线段的误差界。

空间折线路径用 `kind:"projected_path"`，沿用同名点 `points`，以 `"order":["A","B","C"]` 排列折点。仅限题目允许量取时给 `"measure_print":true,"paper_mm_per_unit":1,"coordinate_error":0.01,"scale":"2 cm:50 m","output_unit":"m","decimals":2`。前两项数值是每坐标单位对应的纸面毫米数、单坐标读数误差上界。先求各段空间实长，未舍入求和后按印刷比例换算。比例可用 `1:2500` 或两侧带长度单位，不能把仅一侧的单位默认为两侧共用。`incomplete_scale_units` 提供可能的换算结果，核实原题单位再选，不据参考答案调整。

### 沿公共棱换两次投影面

用 `scripts/draw_projectors.py` 求二面角。先让第一条新投影轴平行于保留的俯视投影，核对 AB 的实长。再让第二条轴垂直实长线，核对端视 A、B 重合。两项 `offsets_mm` 都从 A 量到新投影面。按 [换面法](https://jxddt.zjjc.edu.cn/u/cms/jxddt/202410/29155006i6jx.pdf#page=37) 传递有向距离。

```json
{"id":"wedge","kind":"fold_axis","edge":["A","B"],"offsets_mm":[32,28],"faces":[["P"],["Q"]],"points":{"A":{"front":[1,8],"plan":[1,-10]},"B":{"front":[16,19],"plan":[16,-8]},"P":{"front":[15,9],"plan":[15,-3]},"Q":{"front":[13,5],"plan":[13,-19]}}}
```

每面在公共棱一侧列出面内点。读 `included_deg` 得指定两侧的夹角，读 `plane_angle_deg` 得无向平面的较小夹角。多个点可查同面性。偏离超过 `resolution_mm` 时仅列估计值和不同取点的结果，不输出确定角度。

在端视作有向公垂线时去掉 `faces`，改用 `"perpendicular":{"from":"P","to":"K","sense":"axis_cross_radius","length_mm":8}`。按 AB 正向叉乘从轴到 P 的径向，反向改用 `radius_cross_axis`。例如[直导线的磁场方向](https://gnii.lzu.edu.cn/hbwl/hbase/magnetic/Biosav.html)由电流方向和半径按右手定则确定。纸面翻转或换面排布改变时仍在三维系中求方向。用 `result` 将新投影点送回录入坐标。

### 按线面夹角补投影或在有限平面上作反射

仍用 `scripts/draw_projectors.py` 或 `evidence_checks`。平面给有序边界，下例给 B 的正面投影和 AB 与平面的夹角，求 B 的水平投影。线面角按直线与其在平面上的正投影量取。保留两侧解，按原投影轴反算缺失点。只有题面限定第一象限时才给 `angle.quadrant` 为 `"I"`。所有解见 `candidates`，满足条件的下标见 `accepted`，多解时并列绘图并提示复核。

```json
{"id":"tilt","kind":"plane_projection","plane":["C","D","E"],"angle":{"start":"A","missing":"B","front":[10,8],"degrees":45},"points":{"A":{"front":[2,8],"plan":[2,-1]},"C":{"front":[9,8],"plan":[9,-15]},"D":{"front":[9,8],"plan":[9,4]},"E":{"front":[9,0],"plan":[9,-2]}}}
```

沿斜面落下时把 `angle` 换成 `"descent":{"origin":"Q","target_z_mm":0}`，在 `points` 中给 Q 的两投影。先竖直落到面内，再沿最大坡降方向追到指定高度。先遇侧边就停。若投射线止于点符号的圆周，可把对应坐标改为 `{"tip":[5,8],"rim":[[4,7],[5,6],[6,7],[5,8]],"error":0.02}`。`rim` 须是同一圆周上的采样点，`tip` 是线端，误差用原图坐标单位。程序提取圆心并检查方向，残弧或近旁异物单列复核。

反射题把 `angle` 换成 `"ray":{"origin":"S","through":"D","target":"M","match_mm":0.1,"at_target":"height"}`，在 `points` 中登记对应点。沿 S 至 D 的正向射线求交。落在边界外或擦边的交点不能直接用于反射。命中面内后，`target_reached` 表示反射射线是否经过目标允许范围，`miss_mm` 为最短偏距。过目标作等高、等深或同横坐标截面时分别选 `height`、`depth` 或 `x`，`section_projection` 给交点，`section_gap_mm` 给该截面内的距离。两种距离分开看。

### 按投影边长反求板面倾角

相同的投影长度可能来自不同的边。已知铰线方向时，把板的实形放在局部坐标中，横向垂直铰线，纵向平行铰线。倾角从目标投影面起算。倾斜后只有横向乘 cos θ，垂直方向的另一投影则乘 sin θ。不能把一条斜边的投影长度直接除以实长求余弦。

```json
{"id":"tilt","kind":"inclined_edges","regular":{"sides":5,"side_mm":40},
 "measure":[{"count":2,"mm":35}]}
```

- 用 `regular` 表示首边与铰线平行的正多边形，或换成 `vertices` 给出不重复首点的有序实形坐标。边号从 0 起，以起点编号，末边回到首点。
- `count` 表示至少几条边符合。如知具体对象，把该项换成 `"edges":[2,3]`。同一板的其他量也放入 `measure`，另一投影写 `"projection":"cross"`。仅有显示读数时附 `step_mm`，保留角度区间。单独用 `compare_deg` 及可选的 `angle_step_deg` 对答案或图上角度作反算，不参与选解。
- 多个解时，按 `distinguish` 中预测差最大的边回查同名点。例中若指第 2、3 号边，倾角约 55.45°。若指第 1、4 号边则约 30.60°。两对都能满足题意，原图必须能指清具体一对。若图上读数回代不符，查边号、实形和题解，勿归因于标准换版。详见 [2022 年夏季第 2c 题的示意图](https://www.questionkaka.com/files/22207-Model-Answer-Summer-2022.pdf#page=5)。
- 解出的 `points_mm` 以正倾斜方向给局部点。实际朝向、接触角点和装配位置仍须由投影或实体确定。

### 从实长核对展开图

仅用于理想侧面的作图和复算。按[表面展开课程](https://egyankosh.ac.in/bitstream/123456789/29945/1/Unit-6.pdf)先确认展开缝、保留侧、实长和两端，再核对实形。先独立算，收到参考解答后才加 `compare`。

```json
{"evidence_checks":[
  {"id":"shade","kind":"surface_net","diameters":[60,0],"height":40,"upper":{"z":23,"slope":[0.3,0]},"compare":{"sweep_deg":{"value":216,"step":1}}},
  {"id":"duct","kind":"surface_net","sides":4,"edges":[18,18],"height":36,"seam_deg":180,"bore":{"centre":[8,18],"diameter":16}}
]}
```

- 轴为 Z，名义端面在 0 和 `height`。圆形给两端直径 `diameters`，正多边形给边数 `sides` 和真边长 `edges`。一个端面可收至顶点。俯视首条棱从正 X 逆时针量到 `seam_deg`。已确认该方向才可将端面正投影的总宽 `projected_widths` 换算成真边长，注意对角与对边的区别。
- `lower` 和 `upper` 使用 z = 截距 + 两斜率分别乘 x、y 后相加。保留两面之间的侧面。切过原端面会提示。确认要裁到实体的有限端面时加 `clip_ends:true`，逐片读 `patches`。只在 `role=fold` 处画真实折棱。端面交点 `cut_break`、展开缝 `seam` 和圆面辅助母线 `ruling` 都不增加折棱。
- `stations` 给出每个端点的空间坐标 `xyz` 与展开位置 `uv`。等截面读 `stretch`，有锥度时读 `sweep_deg` 和两端到锥顶的实长 `apex_radii`。全圆展开角应使大端弧长等于大端圆周，棱锥则逐面保持底边真长。比对按给出的取整步长 `step`，检查 `comparison` 中的差量。圆锥题另给外弧差 `arc_error_mm`。
- 沿 Y 的横向通切在 XZ 平面指定。圆柱可给一个顺序排列的凸多边形 `window`，正棱柱可给圆孔 `bore`。统计实际的 `windows`，在相邻两个面贯通有可能仅形成一个跨棱开口。跨缝时核对建议的 `alternate_seam_deg`，不要擅自改动指定的接缝。碰到端面、相切或保留范围不明时先核对实体。
- `outline` 只给侧面轮廓，`windows` 单独扣除。曲线为抽样，未计板厚、折弯、焊缝、接缝和加工余量。严禁把这些坐标直接用于下料。

### 核对定位与独立尺寸

用 `scripts/review_plan.py --input plan.json --details` 在排版前筛选拟标尺寸。将同一实物在不同视图上的同向定位复用同一站位名。举例，已标明对称的板与中央槽，只需板宽和槽宽，槽的一侧边距可由两者推出。

```json
{"evidence_checks":[
  {"kind":"fit","id":"pilot","nominal":28,"designation":"H7/h6","compare":{"relation":"间隙"}},
  {"kind":"coverage","id":"slot",
   "axes":{"u":{"left":-40,"a":-9,"center":0,"b":9,"right":40}},
   "sizes":{"radius":3},
   "relations":[
     {"id":"plate","rule":"midpoint","nodes":["left","center","right"],"confirmed":true,"shown":true},
     {"id":"groove","rule":"midpoint","nodes":["a","center","b"],"confirmed":true,"shown":true}],
   "given":[{"id":"span","nodes":["left","right"],"value":80,"protected":true}],
   "candidates":[{"id":"width","nodes":["a","b"]},{"id":"arc","nodes":["radius"]},
                 {"id":"margin","nodes":["left","a"]}]}]}
```

- 从模型列出各测量方向 `axes` 下需要定位的真实站位和独立量 `sizes`。输入名义毫米数，按同一局部坐标系录入。仅有数值相等、等距或投影重合时，保留独立控制。
- `relations` 可用 `midpoint`（两端之间的中点）、`aligned`（两项同位）、`uniform`（有序等距列）。只有设计已确认且图面表达清楚的关系才置 `confirmed`、`shown` 为真。程序另核实数值。等距列的节距仍需控制。
- `given` 填实际标注，`reference` 不能补足约束，`protected` 表示不得降级。按加工、检验和读图优先次序填 `candidates`。程序从中选取独立项 `proposed`，用 `skipped.via` 解释略去项。上例补 18 和 R3，不再补 31。
- `remaining` 给出还缺几个独立量。`unresolved` 指出哪些端点尚可移动，多个端点可以同时缺同一条定位。对未证实的约束、重复的控制尺寸或闭合差单独处理。名义可推算不代表公差可互换。
- 写入后把原生读回尺寸作为 `given` 再算，清空 `candidates`。有漏项就回到本件证据定位。此步骤核对已列出的线性几何关系，圆周角度、配合、公差和模型清单的完整性分别复核。

有争议的项见 `ai_review`。先回查图号、投影、要素和原解，再判定是读图错误、原解错值或条件缺失。只有核实具体条款后才归为版本差异。

### 复算螺纹牙型

在同一输入中给 `profile_checks` 列表。每项可用 `{"kind":"design","member":"shaft","size":"M10","standard":"GB/T 196-2025","compare":{"d2":9.026,"d3":8.160}}`。内螺纹用 `hole`、`D2`、`D1`。按[普通螺纹基本尺寸](https://std.samr.gov.cn/gb/search/gbDetailed?id=31DA5F377C388F08E06397BE0A0A4CFB)复核设计牙型时，程序会核对直径与螺距组合。需另核实专用螺距的适用范围。

独立的牙型作图练习可只给 `kind`、`member` 和毫米螺距 `pitch`。区分 [GB/T 192-2025](https://std.samr.gov.cn/gb/search/gbDetailed?id=36DE96AA3F72CD71E06397BE0A0A23D9) 基本牙型 `basic` 与设计牙型 `design`，轴向平宽用 `major_flat` 和 `minor_flat`，径向削平高度用 `major_truncation` 和 `minor_truncation`。外螺纹的 `R_full` 只适用于全圆弧牙底。惠氏牙型练习用 `{"kind":"whitworth","pitch":2.54}`。比较时 `display_step` 表示已知的显示步长，默认 0.001 mm。上述结果仅用于几何复算，底孔、配合极限和工艺尺寸分别依据实物与明确要求确定。

锯齿形螺纹必须先确认制式。只给不对称牙形示意时标为待核。用 `{"kind":"buttress","standard":"GB/T 13576.1-2008","pitch":4,"compare":{"small_flank_deg":3,"large_flank_deg":30}}`，按轴向剖面垂直轴线的方向分别量两牙侧角。[GB/T 13576.1](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77B86D3A7E05397BE0A0AB82A) 和 [ASME B1.9-1973 (R2025)](https://www.asme.org/codes-standards/find-codes-standards/buttress-inch-screw-threads-7-45-form-with-0-6-pitch-basic-height-of-thread-engagement) 不能互代。后者为 7° 和 45°，可按 `tpi` 换算毫米螺距。分别看尖顶三角形高 `sharp_height` 和英制基本啮合高度 `basic_engagement`，均不能代替牙底实深。牙侧朝向另核对受力和装配。

## 只读预判 STEP

只对本地单实体 `.stp` 和 `.step` 开启。已有 SLDPRT 直接用 `inspect`。可以在独立的 Python 环境安装可选的 [OCP](https://pypi.org/project/cadquery-ocp-novtk/8.0.1.1.0/)，用同一个解释器执行下列命令。普通出图无需安装此包。

```sh
python -m pip install cadquery-ocp-novtk==8.0.1.1.0
python scripts/run.py step "第一个.step" "第二个.stp"
python scripts/run.py step "第一个.step" --details
```

多件按输入顺序返回。摘要按几何类型计数。某件不支持会给出序号和错误，其余件继续。明细含尺寸和形状信息，仅在本地使用。长度转成毫米，`cylinder_end_mm` 从实际入口量到台肩、平底或钻尖开始处。贯穿段不列深度。横孔交入内腔不推断钻穿对壁。检查 `ambiguous` 和其余内圆柱片 `other_inner_patches`，它们可能是圆角、断开的孔壁或需另剖的结构。分析不判断螺纹、加工范围及精度，不生成工程图。

不要把这里的面序号送入出图或与原生面号互换。先对照外形、单位、孔口、终止条件和模型方向。原生模型用 `inspect` 按实际边界重新关联，有差异时只处理涉及的要素。

### 可见性与分层

从三维核对轮廓线、槽底或孔口时，可按需只读投影。调用一次，复用已读实体。

```sh
python scripts/run.py step "零件.step" --views U,F,R --details
python scripts/run.py step "零件.step" --view-checks check.json --details
```

`--views` 按视图自动在投影内取样。核对具体要素时改用 `--view-checks`，只给一个零件。示例为局部位置的虚拟数据。

```json
{
  "F": {"checks":[{"id":"wall","a":[0,8],"b":[20,8],"expect":"hidden"}]},
  "U": {"probes":[[4,6]],"checks":[{"id":"rim","center":[15,10],"radius":5}]}
}
```

使用原模型坐标投影，单位 mm。横轴向右、纵轴向上，F 取 (X,Z)，R 取 (Y,Z)，U 取 (X,Y)，L 取 (−Y,Z)，B 取 (−X,Z)，D 取 (X,−Y)。圆弧用 `start_deg`、`sweep_deg` 从右方逆时针计角，默认整圆。期望线型 `expect` 默认为 `visible`，也可给 `hidden` 或 `absent`。逐段比较可见线和被挡线，实线优先。按[组合体表面连接的画法](https://ggjc.hnzj.edu.cn/__local/7/0D/5C/C6417D1005D70FB660F031D2063_F2F62C31_7CD84.pdf)分别查光滑接缝和外轮廓。程序在拓扑副本上识别相切，不把内部光滑接缝当作台阶。相切处仍构成可见轮廓时保留轮廓。按 `projection_review` 处理与预期矛盾或无法判断的项。普通检查不推断 SOLIDWORKS 的相切边显示、剖面或装饰线。无法解析的曲线保留待审。原生关联另行核实。

遇到孔内先扩后缩，查看 `inspect` 或 STEP 预检 `--details` 的 `internal_recesses`。程序只在两肩各有两条完整同心圆边、面积和方向相符时列出槽底直径、宽度、两肩位置、邻接孔口和单边台阶。沿轴剖核对每个肩面，尤其是填料、内螺纹末段和锥孔附近。中间扩径段不能按普通沉孔处理。仅凭截面无法判定是退刀槽、挡圈槽还是密封槽，牙深及槽的功能要求另按工艺确认。已确认是由圆柱孔和直壁环槽组成的完整通道时，可对入口孔壁使用 `solid_bore` 和 `depth_origin: shoulder`。程序会在同一轴剖表达相邻台肩间的槽宽、位置与各段直径，出口贯穿段省深。

斜面圆孔同时核对近端和远端。透过近端可能只看见远端的一小段。带视图的 STEP 预检会在 `oblique_bores` 给出完整单段内圆柱两端的椭圆、投影关系和实线、虚线分段。以实际遮挡后的 `runs` 判可见性。仅在两个完整孔口确实相切且微段位于重根时合并数值误差，保留 `contact_adjustment`。盲底、沉孔和破口不据此判为通孔。在[辅助视图](https://www.deanza.edu/dmt/documents/books/egd_lamit/EGD_Chapter_12.pdf)表达孔位时另核对孔轴方向。

手动核对椭圆用中心 `center`、长半轴 `semi_major` 和短半轴 `semi_minor`。`rotation_deg` 为长轴相对水平向右的逆时针角度。局部段的 `start_deg`、`sweep_deg` 按长、短轴坐标中的参数角计算，即长半轴乘余弦、短半轴乘正弦。省略参数角时核对整椭圆。若远端有部分遮挡，用 `runs` 标出的实际分界拆开实线和虚线。

`projection` 的 `material` 按从近到远列出实体区间，深度原点在模型原点，正向朝观察者。如 `split_detected` 为真，查 `examples` 和给定的 `probes`。沿同一方向可能先穿过上层、再经过空腔、最后遇到后壁，不能合为一段厚度。未命中分层不证明没有夹空。边界或相切处的探针可能不确定，可移至相邻区域或改在原生剖视中核对。每视图最多自动抽查 128 个位置，已有精确坐标可加 `"scan":false` 关闭抽查。退出码 1 表示指定的检查待处理，2 表示读取或参数失败。

### 确认加工面覆盖范围

粗糙度符号数、投影里可见的平面数和实际加工面数要分开。给 `--view-checks` 中的一项基本视图加 `machining`。每件汇总一次，使用原模型坐标和面内点。单面选 `face`。工艺明确覆盖整圈平面时才选 `band` 并指定棱柱轴向。内方孔或内六角另给 `"profile":"socket"`。未知时用 `unknown`，只返回可选范围。

半图中的符号可能指向成对的工艺表面。用户工艺或题面已确定两侧同要求时，用 `{"id":"台面","point":[4,10,17],"scope":"symmetric","mirror":{"point":[0,0,0],"normal":[0,1,0]}}`，镜面用模型中的一点和法向给出。程序反射面内点、外法向和整个修剪面，核实边界、槽口与孔位。跨镜面的同一实体面只计一次。工艺范围不明时用 `unknown` 配合 `mirror` 查候选面。不要用几何对称替代加工或检验要求。

```json
{"F":{"scan":false,"machining":[{"id":"端部","point":[12,0,6],"axis":"Z","scope":"unknown"}]}}
```

程序过面内点取截面，验证正方或正六边形的各边、法向和实际面。相同实体面的多个投影只计一次，两端独立加工时分别取点。缺口、棱边、重复指向、范围不明会进入待核项，`total` 为空。此计数不授权扩展粗糙度。核实原生图上的共用线是否真能追到每个面，缺证据的组不计为已覆盖。

### 绘制基本投影练习图

只在有权使用的练习模型上运行。使用已装好 OCP 的 Python，给单实体 STEP 和 `{"method":"first","views":["F","U","L"],"scale":1}`，执行 `python scripts/draw_views.py part.step plan.json views.svg`。内存中已有实体时可用 `study_views.render(solid, plan)`。视图从同一模型原点配准，`first` 取第一角法，`third` 取第三角法。按题意可用 `hidden:false` 或 `centers:false`。不认识的曲线要另核，不输出可能缺线的练习图。

尺寸练习给相应基本视图加 `dimensions`。坐标按视图模型毫米填写，向右、向上为正。尺寸值从几何读取，`scale` 只改变纸上占用。整链按顺序给站位。定位到孔心给 `center`，其余点须在实际可见边上。设 `side` 可指定标注侧，默认在两侧选位。程序在同一层连续排布，窄段先翻箭头、共端用点，再考虑端部外移。圆边须给实际中心及用于选边的半径，确认同一孔系后才把多个中心放在一起。

```json
{"method":"first","views":["F","U","L"],"scale":1.5,
 "dimensions":{"U":[
  {"id":"横向","x":[[0,0],{"center":[12,22]},{"center":[50,22]}],"side":"top"},
  {"id":"宽度","y":[[0,0],[0,44]]},
  {"id":"过孔","centers":[[12,22],[50,22]],"radius":3,"mark":"diameter"},
  {"id":"入口","centers":[[12,22],[50,22]],"radius":6,"mark":"counterbore"}
 ]}}
```

`radius` 作弧半径，`diameter` 要求完整圆口。`counterbore` 只在真实两级孔的正向大端读取头一层深度，用原实体逐孔核对终止方式。底孔如果贯穿，直径后省略深度。盲底、攻丝和复杂孔的其他工艺标注另核。只为练习图生成这些要素，实际工程图仍走原生关联标注。

阶梯孔开在圆柱面上时，逐层追踪相贯线。两根异径圆柱或圆柱和锥孔正交相交时，从两轴所在平面的法向看，程序可按实际半径、锥度和完整曲线区间恢复双曲线，按真实遮挡区间合并。报告的 `intersections` 可直接随 `draft` 送回复核，少一段会给出补线区间。`axis` 为横向 0 或竖向 1 的自变量，`span` 为该方向的实坐标范围。若 `x` 是自变量相对 `center` 的偏移，则另一坐标相对中心的偏移为 `sign * sqrt(factor * x² + difference_mm2)`。圆柱相贯的 `factor` 默认为 1，锥面相贯时由实际锥度决定。练习图用弦高误差不超过 0.003 mm 的折线显示，比较仍用解析曲线。轴线偏斜、来源不明或等径特殊相贯不套这个公式。圆锥与圆柱在特殊相切条件下可恢复椭圆弧，须核对完整交线。重合投影仅用于图面，不可作为模型重绑依据。

全剖和移出断面用同一个实体。例题从主视图标切向，按模型 X=12 向右观察，另排 A—A 断面。

```json
{"method":"first","views":["F"],"sections":[{"id":"A","parent":"F","view":"L","kind":"removed","at":12}]}
```

换成 `full` 画全剖。用 `removed` 时，按 [GB/T 4458.6—2002 第 7.5、7.6 条](https://it.szu.edu.cn/__local/0/F5/A5/253FE48A3D8D6E2E3A29B6AD5DD_5895FB86_64946.pdf#page=16)只在通过轴线的回转孔、凹坑或因非圆孔完全分离的区域补投影。程序可处理沿图面坐标轴的整周柱孔、锥孔和能识别对向壁的分离槽。锥孔逐层计算两端的真实半径，只保留在两条母线之间的投影，不能按最大孔径补整条线。槽底相交的投影须按实体追查，勿仅凭同径补 V 形线。斜孔、开口边界不明或交线不符合解析条件时留待核对。保留实料剖面线。对照 `--view-checks` 时把 `view` 用作方向键，曲线写入 `linework.intersections`。完整明细的修正结果见 `linework.revised`，只用于练习。

斜剖时先在母视图找出剖切线经过的两个确定点，例如两孔中心。下例用主视图模型坐标，向右和向上为正。两端投射箭头都指向保留侧，须同向且与两点连线垂直。程序在实体副本上换坐标，取真实截面，保留剖后可见的轮廓。斜截圆孔按椭圆计算，不能用圆孔直径直接画圆，也不能把截面长轴用于孔径标注。

```json
{"method":"first","views":["F"],"sections":[{"id":"J","parent":"F","kind":"inclined",
 "through":[[-8,-6],[4,3]],"arrows":[[3,-4],[3,-4]]}]}
```

默认保留原投影方向。确需转正时，在该剖面中加 `"turn_to":"horizontal"` 或 `"turn_to":"vertical"`，将两点连线转成水平或竖直。读回 `frame.shown_rotation_deg` 并核对旋向标记，正值为逆时针。斜剖肋板需经确认后给出 `ribs`，每项含 `id`、剖面内肋板实料上的原模型三维点 `point` 及实际厚度方向 `thickness_axis`。程序按纵剖规则核实肋根，不能仅凭板薄取消剖面线。椭圆截面与纵肋同时出现时另核。用 `section_inclined.inspect(solid, request)` 复核首稿时，在同一请求的 `linework` 中给出工作坐标线段，坐标由原模型点分别点乘 `frame.right` 和 `frame.up` 得到，旋正与否均相同。

对称件可用半剖同时表达外形和内腔。下例在主视图的右半侧剖开，剖切位置为模型 Y=2，以投影横坐标 X=4 为分界。母视图需同时看得到剖切方向和所切半侧。左视图的横坐标方向是模型 −Y。

```json
{"method":"first","views":["F","U","L"],
 "sections":[{"id":"A","parent":"U","view":"F","kind":"half","side":"right","at":2,"divider":4}]}
```

- 半剖直接放在 `views` 对应位置，各视图仍从同一模型原点对齐。剖开侧用 `left`、`right`、`top` 或 `bottom`，`divider` 是视图坐标，`at` 是模型坐标。程序按实体镜像核对分界，保留细点画线，区分剖切材料和后方可见线。切面与真实轮廓重合时另选表达方案。
- 近似对称时按 [GB/T 4458.6—2002 第 5.5 条](https://it.szu.edu.cn/__local/0/F5/A5/253FE48A3D8D6E2E3A29B6AD5DD_5895FB86_64946.pdf#page=12)检查不对称部分有没有在其他图中表达清楚。此情况留给读图复核，不按外框直接对称处理。练习图保留剖切代号和箭头。

局部剖可在已指定方向和实际剖切深度后生成。以下示例为正向从原点延伸的 24 × 14 × 40 实体，在主视图右侧剖开到模型 Y=7。程序在视图横坐标 9 至 15 的可用带内自动放置分界。按[机械制图讲义第 61 页](https://arts.mzwu.edu.cn/_upload/article/files/37/c4/bf384f744a6f80ab4fab735b80a9/25f7e6a1-5c01-4a7a-a742-d95402c9e928.pdf#page=61)检查轮廓及开口。

```json
{"method":"first","views":["F","U"],"breakouts":{"F":{"at":7,"side":"right","band":[9,15]}}}
```

`side` 可选 `right`、`left`、`top`、`bottom`。上下剖开用纵坐标带。也可用 `"wave":[[10,0],[11,12],[10,24],[14,40]]` 替换 `band`。点列使用视图坐标，须跨过轮廓。程序将波浪线截在观察侧材料上，按剖开侧画实际可见边，只给实料加剖面线。在 `--view-checks` 对应视图给 `breakout` 对象可查边界。再在该对象内加 `"linework":{}`，取整幅局部剖可见轮廓和剖面之后仍能透过开口看到的 `beyond`。按下文轮廓格式提供 `drawn` 时只录该视图的轮廓实线，波浪线、剖面线和轴线另算。录全时加 `"complete":true`。完整输入有差异时，`revised` 返回经过区间复算的练习图轮廓。先看 `missing_beyond` 中的沉孔台阶弧、远端槽壁等，依据实际留存体和原视图关联。练习轮廓编号仅用于复算。只用于普通单件。涉及纵剖肋板、装配约定或剖切深度待定时另外处理。

练习图按纸面长度排虚线。沿轮廓检查实线接续处的空隙、弧线切点和交点，密排平行线的间隙错开。参照[图线画法第 5 页](https://www.tup.tsinghua.edu.cn/upload/books/yz/084051-01.pdf#page=5)与[GB/T 17450](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D78FA2D3A7E05397BE0A0AB82A)。正式图保留原生线型，单孔中心符号有延伸线时，读回四向端点和孔心实画，只有外围四臂不能证明中心已经画出。

由已知视图反推时，在下节的输入内加 `"method":"first"` 或 `"method":"third"`。使用 `python scripts/recover_views.py 题面.json --sheet 补图.svg` 将原视图和补图一起绘出。解不唯一时检查区别最大的观察方向，不把某一个猜测画成答案。题目明确要求多种构形时，改用 `python scripts/recover_views.py 题面.json --variants 新目录`，为每个投影相符的候选生成一对正投影和轴测练习图。相邻的两视图共用变深轮廓时，程序会对同一外棱试作变宽斜面、分段阶面和圆柱锥面组合，按全部已知投影核对额外线段、漏线和遮挡。斜面把一个视图分成多个区域时，若另一视图提供完整的深度分界和虚实信息，程序按截面判断不同区域的起始深度，组合成直棱实体并用两种消隐算法复核。`layers.regions` 记录各区实际拉伸范围。`ambiguous` 表示仍需第三方向或设计依据，列出的解不保证穷尽。无论哪种输入，练习图只用于核对结构和线型，正式出图仍调用原生 CAD。

题目指定涂黑区或某处要构造多个不同形状时，在输入加入 `"local_variants":{"direction":"L","count":3,"areas":{"F":[[0,0],[9,9],[0,9]],"U":[[0,0],[9,9],[0,9]]}}`，用 `--sheet` 并列绘制。按实际图面顺序录入每个区域的角点，取各投影沿视向扫掠后的公共区域。先确认每个候选都吻合已知投影，再比较区域内的实际材料差和所求方向的虚实线。等体积也可能形状不同，只有区外变化不能算新方案。`selected` 给出一组满足条件的候选编号，不足时留空，勿用相近解凑数。

按[图线画法](https://www.tup.tsinghua.edu.cn/upload/books/yz/070146-01.pdf#page=10)核实圆心和交点由长画线段通过。同一投影上的实线优先，相接的虚线并成一段排虚线节距，圆和椭圆也跨过参数零点检查。斜圆孔须在同一圆柱面上找到两端真实圆边，沿两圆心的投影连线排轴线。近口椭圆完整可见时加长径方向的中心线，远口从孔内可见的弧段保留实线。检查已有图时，可在基本视图的 `centers` 中加 `"inclined":true` 来核对这些线。不得用投影椭圆的短轴估计孔径。

### 多个主视图与侧视、俯视选项一一配对

若已从轴测图还原真实三维棱线，而候选图混排，在 `evidence_checks` 用 `mixed_views`。以下为一个方框对应俯视投影的最小录入例。每个模型和候选图填折线列表，计入隐棱，不录轮廓以外的构造线。直线分段、平移与等比缩放不影响配对。

```json
{"id":"sort","kind":"mixed_views","views":["U"],"models":{"frame":[[[0,0,2],[4,0,2],[4,4,2],[0,4,2],[0,0,2]]]},"panels":{"7":[[[4,5],[6,5],[6,7],[4,7],[4,5]]]}}
```

平面交叉图形相同、虚实不同的候选不能用顺序破除平局。在模型最靠观察者的支承平面上确认无孔实面时，可给 `"front_patches":{"frame":{"U":[[[0,0,2],[4,0,2],[4,4,2],[0,4,2]]]}}`，用候选图已知的实线片段 `"visible_samples":{"7":[[[4,5],[6,5]]]}` 排除与遮挡冲突者。只接受 `rows` 中有确定 `panel` 的项。该操作求投影归属，不能代替实体验证全部虚实线。

运行 `python scripts/recover_views.py 题面.json --match --sheet 对照.svg`。在 `banks` 中按方向分组，如 `"F":{"1":投影,"2":投影}`、`"L":{"3":投影,"4":投影}` 和 `"U":{"5":投影,"6":投影}`。每个投影按下节给出已配准的完整直棱实线和虚线，每方向最多七项。画图须给 `method`，题面明确要求实体前后对称时可加 `"mirror":["Y"]`。镜面按模型轴指定，不能仅凭轮廓推定。

程序先核对三向深度，再为相容组合构造闭合实体、复投影并检查遮挡，最后按每个非共用标签只用一次求全组配对。`cover_count` 仅统计已构造出实体的整组方案。`choices` 列出参与可行整组方案的配对，整组无解时只列局部证据。`alternatives` 指明 `group_by` 方向待辨的选项。若有多组，图中并排画出前两组涉及的组合。读图时核对额外结构条件，未找到实体的组合保留为待复核，不能据此断言唯一。

先读整组题干，特别留意“主、左视图相同”或“根据不同俯视图”等共用关系。不能因两图恰好上下相邻就把它们配成一题。题面明确共用主、左视图时给 `"shared":["F","L"]`，两者各录一次，俯视图按题分别给出。可加 `"styles":{"甲":"isometric","乙":"cabinet"}` 画不同轴测图，以 `group_by` 所示的首个非共用方向的标签为准。所有图仍须逐一复投影。若原题省略了共用说明且多种分组都可行，先保留分组疑点，切勿用答案反推首答。

### 六面视图配准和补虚线

已知同一平面立体的六个基本投影，都只画了可见棱时，用 `python scripts/recover_views.py 题面.json --six --sheet 配准.svg`。输入 `method` 和 `options`，后者按六个短标签各给一组完整可见线段，每段给两个端点。统一比例、向右向上为正，图框原点可不同，不要旋转、镜像或补写猜测的虚线。题面明示某一幅为主视图时才加 `"fixed":{"F":"图号"}`。

程序分别对齐前后、左右和上下相对投影，再沿三个方向查各棱端点能否共用空间顶点。对满足条件的组合试建实体、回投并独立计算六个方向的遮挡。结果 `solutions` 中 `labels` 按方向给出原图号，`hidden` 给出补画的虚线，坐标以实体最小角点为原点并按各视向带正负号。重合时保留实线。若同一棱在两个相对方向都被遮住、存在曲面或题图缺实线，应补充剖面或模型信息。未找到构形时不得判原题无解。

### 从直棱视图还原候选

只在补图练习中使用。先按投影法把已知各图配准到同一模型坐标系，单位 mm。F、U、L 的图面坐标依次为 (X,Z)、(X,Y)、(−Y,Z)，R、B、D 依次为 (Y,Z)、(−X,Z)、(X,−Y)。不确定是否发生拉伸时先核实两图的同向跨度。不能把单向缩放后的练习读数当作设计值。

运行 `python scripts/recover_views.py 题面.json --iso 练习.svg`。直棱体用两到六个已知的完整基本投影，至少两个观察轴。每条直线是两个端点。只输入真实棱线，虚线给整段，省略隐藏线的视图删去 `hidden` 键。空列表表示已确认无虚线。剖视、尺寸线、中心线和未知缺线区都不能混入。

有整圆时，另用两到三幅完整投影，每幅都给出 `visible` 和 `hidden`。圆用 `{"center":[0,0],"radius":12}` 表示。程序用同心圆确定可能的回转轴，在纵向投影按每个台阶的内外轮廓旋转建体，核对体积和实虚线。孔的止口、底孔和贯通情况取决于纵向的实际线段。互相垂直的两个方向都只有相同圆时，检验球和两圆柱交体。两图都有相切等圆和公切线时，比较不同方向的斜切圆柱组合。内半圆被挡住的方案不能解释完整的可见圆。`round_form` 是试解构形，单一相符候选也不能保证只有此解。

例如，把下面的两幅整圆交给 `python scripts/recover_views.py 题面.json --variants 新目录`。对比两套主视图，找出哪个方向能分清结构。

```json
{"method":"first","given":{"U":{"visible":[{"center":[0,0],"radius":12}],"hidden":[]},"L":{"visible":[{"center":[0,0],"radius":12}],"hidden":[]}},"output":["F"]}
```

以下是独立的楔块示例。

```json
{
  "given": {
    "F": {"visible": [[[0,0],[22,0]],[[22,0],[12,14]],[[12,14],[0,14]],[[0,14],[0,0]]]},
    "U": {"visible": [[[0,0],[22,0]],[[22,0],[22,9]],[[22,9],[0,9]],[[0,9],[0,0]],[[12,0],[12,9]]]}
  },
  "output": ["L"],
  "iso": {"eye": [1,-1,1]},
  "epsilon": 0.001
}
```

先用 `candidates` 内的 `views` 补画，另核对 `centers`。给出的 `epsilon` 是模型空间读线误差，必须小于最短结构的一半。正交台阶按相邻视线的首个材料层和后方材料变化分别核实实线与虚线，再以独立消隐结果对照给定投影。若多个斜面投影相交，先把穿过交点的实线、虚线按同一斜率接回各自的面，沿深度分带。侧视图中低端水平棱的显隐可区分各带的坡向。以 `linear_strips` 返回的 `strips` 各行给出深度起止和沿正坐标方向的两端高度。局部计算须确认各带共用平底。

一侧投影的斜棱在中间转成虚线，另一侧平面轮廓呈矩形时，还会试两组方向垂直的棱柱相交。按公共高度线找相交范围，沿每段棱线反求坡向。`crossing_prisms` 给出相交实体候选，`crossing` 记录两个输入方向和交界高度。用实际消隐与独立的平面遮挡复核所有输入，保留遮挡变化，不能把整条棱画成同一种线。

其余斜面先求不同方向外轮廓的交集，再从内部实线、虚线围成的单元找可能的切除轮廓，用其他投影提供的深度尝试通槽、盲槽、中间斜槽、两侧切除留肋和局部削角。虚线不得用来补合外轮廓。把候选实体重新消隐后核对各方向，检查过程中重复描线只计一段。圆角件的端视图偶尔会漏外轮廓。局部练习图只在可见整圆与实体四向极值吻合且圆柱包络包含全部实体时恢复该圆，其余光滑过渡线不补画。

参照[清华大学出版社《计算机辅助工程制图》组合体一章](https://www.tup.tsinghua.edu.cn/upload/books/yz/034224-03.pdf)，按基本体拆分仍有多解时，追查框内斜棱、遮挡和相邻面。特别注意缺图框究竟对正哪一幅图，给定的侧视可能是左视。两图里都呈三角形不能证明底面一定是四边形。

虚实线齐全的小型直棱件若常规试解不符，程序按交点尝试凸多面体，并在投影分区中分别求前后面的深度、台阶和凹折。两幅斜轮廓即使交集吻合也会尝试其他解。交点不自动视为实体顶点。返回的 `faceted_candidates` 有真实闭合实体，每个都要通过体积、自交、原生消隐和独立平面遮挡核对。`proof` 给出实际复核方向和三维棱线。受有限站位、单段材料和计算量限制，仍须按候选处理。

- `unique_on_grid` 仅保证所给站位上的单实体正交方案唯一。未观测的层和内腔还需另证。`consistent_envelope` 表示一个斜面候选符合题面，不能据此推断唯一性。这两种情况可选生成本地轴测练习图。
- `ambiguous` 时从 `inspect` 建议的独立方向重新找证据。只给出部分候选时 `complete` 为假。无证据时保留分支。
- `conflict`、`review` 或 `budget` 均待核。查看 `checks` 指明的原图位置和实虚差异。若有 `parallel_offsets`，先核对成对平行线的站位及视图比例，不扩大误差消掉差异。三面及以上的正交结构有矛盾时，也会尝试用其他方向独立还原，回查 `recheck_view` 的漏线或多线。诊断方案可能保留一两处冲突，不能自行擦去题线、补出尺寸或回写实体。程序不会输出这几类的轴测图。

仅有清晰的直棱练习图片时，在练习环境加装 `opencv-python-headless numpy Pillow`，运行 `python scripts/recover_views.py 题面.png --sketch`。仅辨线时加 `--trace-only`，可省去 OCP。单组先去除题号、答案、尺寸和相邻图。默认第一角法，左上主视、左下俯视、右上左视。第三角法加 `--method third`，左下主视、左上俯视、右下右视。只读取授权的本地单帧 PNG、JPEG、BMP 或 TIFF。曲面、剖面、缺线和未确认投影法的图另行处理。

补第三视图时仅保留两幅已知投影，给 `--sketch` 加 `--pair FU`（主视在上，俯视在下）或 `--pair FL`（主视在左，左视在右）。第三角法可用 `--method third --pair FU`（俯视在上）或 `--method third --pair FR`（主视在左，右视在右）。从 `trial.candidates[].target.edges` 读缺图的实线和虚线。两幅图的深度或高度只有一份读数时，无法交叉校准该方向比例。输入配准线段时给待补方向 `output`。两幅水平、竖直直棱投影均明示全部隐线时，程序默认另试斜面、凹槽和不同端面，哪怕只用矩形单元已经有唯一解或无解。出现多解时读 `inspect` 指出缺哪处轮廓，用 `--variants` 分别出图。只有题面限定正交方块时才用 `"cross_sections": false`。给定斜棱的题目可用 `"cross_sections": true` 另查底脚。

两图都明确给出虚线情况时，按公共方向分带，比较台阶、斜边及凸台等不同截面。四条通长虚线可能对应双足或一整条燕尾凸台。斜坡在邻接带间延伸时可沿交接面修正误差范围内的交点，`ramp_join` 标出这类候选。各方案都要形成单一实体，重新消隐后与两幅原图逐段相符。搜索有上限，未发现其他截面不能证明唯一。遇多解仍保留全部已返回的相容分支，按 `inspect` 的区段与各分支预期的实线、虚线或无线状态，请求额外投影或实物证据。不得拿待补图的空白当成没有棱线的证据。

两图均为直线，缺图仍可能有曲线。若给定台面高低与槽口深浅不支持同一个斜平面，程序会试算经过两端和中间交点的圆弧与椭圆弧。各截面共同生成单一实体，核对两幅原投影的所有实虚线。`evidence_required=profile_curvature` 时，从缺图的 `curves` 或 `target.edges` 读候选弧线，参数为弧度。需从原题、独立截面或模型核实曲线类型和尺寸。三点共圆不能证明原表面就是圆柱面。

- `observations` 存配准后的线段与读线误差，单位为图像像素。先检查 `registration` 的拉伸量和 `unread` 框。框用原图左上角起算的 x、y、宽、高。`possible_axes` 仅指出疑似中心线的片段序号，要从原图核实。未解释图线及单向缩放变化超过 20% 的视图保留待核。
- `traced` 只表示已辨线，`candidate` 表示有相容的练习候选。遇 `review` 先看 `issues`，再沿 `trial.candidates[].source_marks` 给出的原图两端点核实漏线、显隐和错位。只改有原图支持的读数，重新投影复核。未经尺度标定不得把像素值当作尺寸，也不据此写入生产图。

### 按图面线段自动修订练习稿

首答留存后，遇到题解漏选、多解或实虚线争议，可单独运行 `python scripts/recover_views.py 复核.json --options`。文件含 `given`、一个新方向 `direction` 及按自定名称列出的 `options`。每个方案和已知图均用上面的两类线，每图最多 24 段。程序把各方案分别当作附加条件，尝试构造与全部投影一致的实体。只有 `witnessed` 有构造证据。`review` 表示尚未证实，不能据此排除。几何可行的其他解保留给 AI 复核，不改首答、题库分数或正式模型。两张已知图的实虚线齐全时，`support.unsupported` 给出在原图交点之间找不到空间棱对应的线段。这个提示按平面直棱体和准确配准计算，只用于定位疑点。要从题面独立判断、调整草图时，仍用下面的 `drafts`。

若每一项给出的都是独立三视图，运行 `python scripts/recover_views.py 题面.json --sets --sheet 复核.svg`。把各项图线放在 `sets` 下，每项必须有 F、一个侧视和一个俯视或仰视，例如 `{"sets":{"甲":{"F":…,"U":…,"R":…},"乙":…},"method":"third","expect":"one_invalid"}`。视图内容按上面的 `visible`、`hidden` 填全。图中未注尺寸时，统一注册比例只供几何推理。体积用于区分实体，不作为实物参数。

多组直棱三视图也可只给一张本地题图。沿用 `--sets` 命令，JSON 改为 `{"image":"图.png","layout":[["甲","乙"],["丙","丁"]],"method":"third","expect":"one_invalid"}`。按从上到下、从左到右给各组名称，最多八组。图内各组有清楚间隔，外轮廓闭合且保留留白，去掉题干、尺寸和题解。不要混入线段或自行扩大误差。组数不清则整题待核，仅个别组辨线失败时单列该组。

`reading.rect_px` 是原图左、上、右、下界，`registration` 原点和未读框同样落在原图。`observed` 留存各投影原读数，`given` 是配准后用于求解的线段。只有两个视图都支持近似等距时才在笔宽内校正。按 `fit` 看位移，按 `raw_checks` 核实两种消隐算法都能回到原读数。不吻合时，`envelope_trial.source_marks` 给出原图差异端点。复核图把原读数和最接近的投影交集左右排开，红色区分实虚变化及增减线。交集只是一个假设，不能仅按红线淘汰选项或修改题面。老题图因印刷错位无法配准时，若两个方向各自都能读出完整等分，程序另试等分假设。`conditional` 仍属待核，沿图中红圈、`moved_ends` 和 `source_marks` 核实原件，不能当成直接吻合。图像模型仅有像素单位，几何吻合仍须核对原图。`contrast.distinct_visible_mm` 单指复核图上着色线段的纸面长度。

- `expect` 用 `one_invalid` 找错、`one_valid` 选对或 `audit` 逐组核对。找错题全都能构建，或单选正确题有多项能构建，就把 `question_conflict` 的 `hold` 送去复核。禁止仍然强选。题面录入有疑义、答案作废或适用标准另有规定时分别记原因，保留已存首答。
- 同组三视图允许多个实体时，`ambiguous` 列组名。比较两个实例在八个正等测观察方向的可见棱线，自动选差别清楚的视向。复核图用同一视向、比例及原点标出有区别的线段。仍无法区别时，按 `inspect` 索要真实补充投影或局部剖面。不得凭复核图猜测设计意图。

若另两个视向有共同的中间台阶，可对照 `bands`。它只检查沿观察轴分两段、每段等截面的构型。程序逐段比对轮廓与被遮挡的棱。出现 `edge_contact` 时，投影可以吻合，但在 `contact_edges` 给出的三维线段上有四个面共棱。保留读图解释，单独核实接点附近材料。不得用相容的图线替代有效实体。出现 `no_matching_profile` 时，按 `disagreement` 找到最接近方案的错线，其他构型仍待判断。

比对正等轴测练习图用 `python scripts/recover_views.py 复核.json --iso-options`。保留上述完整的 `given`，补上例如 `"options":{"甲":"a.png","乙":"b.png"}`。每项为单独的无标注可见线裁图，路径相对于题面文件。需装上文的识图依赖。已知视向可另给 `"eyes":[[1,-1,1]]`，默认检查俯看的四个方向。只用基本投影构造实体并核对实虚线，再比对裁图，不读答案。不同视图共用三个方向的长度比例，禁止把各视图区单独拉成方形。只适用于小型平面直棱体。判别方法可参看[清华大学出版社《轴测图》例 5-2](https://www.tup.tsinghua.edu.cn/upload/books/yz/103003-01.pdf#page=5)。

`candidate` 给出有限搜索内线迹最接近的图。即使某一图明显领先，仍可有多个实体符合这一投影。`near_models` 列出本次近似的模型。`review` 时由 AI 沿 `extra_at` 和 `missing_at` 查多线和少线位置。坐标相对 `bounds_px` 内框，左上为原点，横向向右、纵向向下，宽高各按 1 计。核实视向、遮挡和小台阶，必要时补第三个视图。不得把比对分值当作正确率或自动采用未给出的加工特征。

`recover_views.py` 收到 `drafts` 时先只用 `given` 还原实体，随后一次检查指定方向的多份草图。草图不参与反推。直线用两个端点，圆和椭圆用下例的参数。采用同一原点、视向和比例，剔除中心线、尺寸和图面简化符号。不要将省略的投影区域或局部剖当成整幅视图。

```json
{"given":{
  "F":{"visible":[[[0,0],[24,0]],[[24,0],[24,8]],[[24,8],[0,8]],[[0,8],[0,0]]],"hidden":[]},
  "U":{"visible":[[[0,0],[24,0]],[[24,0],[24,6]],[[24,6],[0,6]],[[0,6],[0,0]]],"hidden":[]}},
 "output":["R"],"drafts":{"R":{"initial":{"visible":[[[0,0],[6,0]],[[6,0],[6,8]],[[6,8],[0,8]]],"hidden":[]}}}}
```

有真实 STEP 时直接用 `--view-checks`，视图内给一份 `draft`。复用已有的实体消隐，不重新读模型。下例表示当前图只绘可见轮廓。

```json
{"U":{"scan":false,"draft":{"visible":[{"center":[0,0],"radius":5},
 {"center":[0,0],"semi_major":15,"semi_minor":12,"rotation_deg":30}]}}}
```

- 无 `hidden` 字段时只比较可见线。`"hidden":[]` 则会查漏画的虚线。圆弧以度给 `start_deg` 和 `sweep_deg`，椭圆用参数角。
- 用 `edits.add` 补缺段，`remove` 删余段，`restyle` 只变更实虚线错误的区间。`revised` 可直接作为下一次练习输入。程序先对修订线段再比一次，没有消除的差异保留复核。只修订练习线稿。实际工程图须修正视向、范围和关联。
- 多候选看 `per_candidate` 和 `compatible`。只有所有保留候选都只符合同一份草图时才给 `match`。多个解的修订不同就继续补证。未解析曲线、范围不完整或备选图的隐线策略不同，不按最接近的图作答。

### 补画中心线

在 `--view-checks` 中给需要核对的基本视图加 `centers`。例如 `{"L":{"scan":false,"centers":{"scale":0.5,"known":[]}}}` 表示半比例、尚无已画中心线。未给 `known` 时只规划。已有中心线按完整区间给端点对，例如 `[[[0,12],[0,60]]]`，不要拆成短划。只传本轮所选类型的轴线。

按实际显示设置 `hidden`。选项 `sphere`、`cone`、`cylinder`、`symmetry` 默认开启。程序复用各视图消隐结果，从球心和回转面取投影，对直边多面体比较整件镜像边界。部分圆柱切槽或成对挖角时，若各面均为平面或圆柱面，程序还会核对实际边界、弧段方向和圆柱覆盖范围。`round_reflections` 给出通过比对的整件对称面法向坐标序号，0、1、2 对应 X、Y、Z。投影中的同一直线可共用对称线，避免把两处四分之一圆切口当成一个整孔。只检查基本视图水平和竖直方向。按 [球的投影](https://pingshen.szpu.edu.cn/__local/5/D3/51/5F9251FE8F2CF953AA65E5F7F24_6B433F2C_1F3FACC.pdf#page=64) 复核两条中心线。由 [图线画法](https://www.tup.tsinghua.edu.cn/upload/books/yz/051677-01.pdf#page=6) 确定重合优先次序，保留先占用的轮廓和可见的虚线段。练习图可用 `center_pattern.pattern(traces, scale, edges)` 将长画安排在交点。

按 `centers.traces` 找方向，`add` 给缺段。遇 `recheck` 先核实关联，确认超长部分是否另有孔系、局部剖切或工装用途。未解析曲线、非主轴方向和不能证明的对称关系须另查。生产图沿用原生中心标注，不将练习线段写进草图。

### 核对斜视图

仅求某一平面的实形时，先在三维材料上选取该面的内点。用 `--view-checks` 给出下列投影，读取 `A.true_face.visible`。外轮廓和内孔使用同一投影原点，相邻台阶、孔底与背面边界不计入该面的实形。

```json
{"A":{"frame":{"parent":"F","eye":[3,0,4],"right":[4,0,-3]},"true_face":{"point":[30,10,15]},"scan":false}}
```

只求单个斜面实形时，在 `true_face` 加 `"isolate":true`。程序复用已算出的整件投影，核对该面边界是否全部可见。仅在 `isolation.status` 为 `isolated` 时取 `isolation.revised.visible` 作图。`excluded` 列出本面以外的投影，例如背面的沉孔圈和旁边的台阶，完整视图中仍保留这些结构。

如有首稿，在 `true_face` 增加 `"draft":{"visible":[...]}` 核对轮廓，按 `draft.edits` 逐段处理差异。选在边界或孔中、视向未对正、前方有实体遮挡、投影周长不符时保留待审。完整斜视图仍按整件投影核对，切勿按单面结果移除其他可见结构。

先分清斜面和孔轴。孔垂直于斜面时，正对斜面可量实径。圆柱孔斜穿该面时，正对斜面看见的是椭圆形交线。另取正对孔轴的投影或轴向剖视表达孔径，不能把椭圆长轴当成孔径。

`step --details` 会从完整内圆柱、两端封闭交线和邻面方向识别斜穿端口。查 `geometry.inclined_mouths` 的 `diameter` 和两端真实半轴，再查各视图 `inclined_mouths` 的 `screen` 与 `runs`。两端投影完全重合时 `shared_projection` 为真，此时实线只代表图面轮廓，换向查开口。若消隐结果仅含折线，程序将投影分段回查三维解析曲线和遮挡区间，无法一一匹配时保留待审。破口、相交孔与盲底不据此推断贯穿。

用 `--view-checks` 增加独立视图名。下例母图为主视图，观察者位于 X、Z 均为正的方向，斜视图转正后核对一处孔口。例中 `shown_rotation_deg` 设为 0 模拟漏注。

```json
{
  "A": {
    "frame":{"parent":"F","eye":[3,0,4],"right":[4,0,-3],"shown_rotation_deg":0},
    "checks":[{"id":"rim","center":[15,-1],"semi_major":10,"semi_minor":6}]
  }
}
```

`eye` 从零件指向观察者，与投射箭头相反。核实母图上的指向 `arrow_in_parent`。给 `parent` 省略 `right` 即按投影关系对齐。转正时给实际图面右向 `right`。相对母图转角按共用投影轴计算，逆时针为正，例中约为 +36.87°。明确未标旋转时给 0，尚未核实则省略 `shown_rotation_deg`。已知图中转角显示位数时加 `rotation_decimals`，按末位舍入核对，不能借舍入省略旋转符号。依 [GB/T 4458.1](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=1B3AE836354647D640A592D775EDB683) 和[旋转配置图例](https://wlxy.yangtzeu.edu.cn/__local/E/99/6E/C1BD01FFD9788E5DCE3232BED03_E52E1DFD_78536.pdf?e=.pdf#page=20)核实原生旋转符号、字母和必要的转角。转角与投射方向分别核对。

也可只给 `eye` 和 `right`，此时不判相对母图旋转。辅助视图可与基本视图一次核对，或用于下节的候选比较。分层体积、剖切和棱柱面数仍按基本视图指定。

### 自动定位能区分候选结构的线段

两个以上重构方案都像题面时，把各自的单实体 STEP 放在相同原点和姿态。在上面的 OCP 环境执行 `python scripts/compare_views.py job.json`。已在内存构建实体时直接调 `projection_choices.locate(候选字典, 视图字典)`，省去文件读写。

```json
{"models":{"A":"a.step","B":"b.step"},
 "views":{"F":{"hidden":false},"U":{"hidden":true,"scale":0.5}},
 "minimum_mm":2}
```

- 只提供已有且配准的普通视图。按题面实际显示设置 `hidden`，不清楚时只核对实线。局部省略虚线的视图不能据此否定隐藏结构。比例按纸面长度除以实际长度填写。默认跳过纸面上短于 2 mm 的差异，可按读图条件调小。
- 第一次运行在每个视图内合并重合线，按可见性变化分段，优先选一次能区分多组方案的区间。依次查看 `inspect` 中的视图和 `trace`。独立读取原题或设计依据，把 `trace` 连同实测的 `expect` 放入该视图的 `checks` 再算。可填 `visible`、`hidden` 或 `absent`。关闭虚线时 `absent` 只表示没有可见实线。禁止将候选的 `predictions` 直接填作观察值。字线遮挡或局部不清时换视图或找剖切证据。
- 只有一案满足全部观察且其他方案都有反证时才返回 `selected`。结论只适用于给出的候选与证据。无法解析为线段、圆弧或椭圆弧的投影在 `unsupported` 提示。遇到 `unseparated` 列出的成对方案，改查另一方向、剖视或材料分层。出现 `conflict` 时核对姿态、投影法和观察范围，保留待核项。退出码 0 表示筛到一案，1 表示仍有疑点，2 表示输入或读取失败。

有原题清晰截图时，可在最外层加入 `scans` 自动核对直线段，需 NumPy 和 Pillow。每幅图提供四个以上分散的同名点，依次填投影坐标（右、上，模型毫米）和像素坐标（右、下，以原图左上为零点）。用原图细线实测宽度填写 `thin_px`。例如

```json
{"scans":{"U":{"file":"top.png","thin_px":3,
  "anchors":[[0,0,20,230],[0,100,20,30],[120,100,260,30],[120,0,260,230]]}}}
```

先排除轴线、剖面线和其他标注的干扰。只用标定范围及 `window` 内的清晰粗实线或节距稳定的虚线。短段可沿同线借相邻线段核对节距，段内仍要见到两段短划。只有同一视图两条独立线都能反驳某个候选时才自动排除它。读取 `scan.applied` 和 `scan.measured`，单侧孔壁、空白、断图及线型不明均留待进一步读图，不能因没有检出虚线而改判盲孔。

补画题中若只确定一张对齐视图的位置，另起视图名，用 `placement` 填在主视图的哪一侧，可选 `left`、`right`、`above`、`below`。模型原点须已在给出的各投影中配准。示例仅下部有图线。输入 `window` 的左下角和右上角，单位为模型毫米。待补区不参与辨别。

```json
{"models":{"tongue":"one.step","recess":"two.step"},
 "views":{"F":{"hidden":true},
          "end":{"placement":"right","hidden":true,"window":[-30,0,30,16]}}}
```

已有确定依据时，在最外层给 `"method":"first"` 或 `"method":"third"`。未知时即使只有一个实体也可同时比较两种投影。确认 `hypotheses` 中整套投影一致，再核对已画出的前后遮挡。先查底座端面、挡肩与肋根，沿隐藏线追到另一视图的真边。若 `state` 为 `conflict`，按 `recheck` 列出的证据回读原图。优先复查 `sole_mismatch` 有内容的线段，该观察是所列候选唯一的确定冲突。不得为贴合解答翻转已知投影法。

### 从轴测角点判断槽底与开口

先按[轴测投影的平行性与轴向度量](https://www.tup.tsinghua.edu.cn/upload/books/yz/103003-01.pdf#page=3)确认三个正方向。斜槽要分开查两侧是否收窄和槽底是否升高。台阶顶部与槽底的折角不一定在同一个端面，底座前后角也可能错开。遇到这些情况，把同幅图上的对应角点加入 `evidence_checks`。

```json
{
  "id":"槽底是否升高", "kind":"axonometric_stations",
  "axes":{"X":[4,-3],"Y":[-4,-3],"Z":[0,-1]}, "error_px":0.8,
  "points":{
    "A":{"xy":[80,30],"at":["里端","远","顶"]},
    "B":{"xy":[160,60],"at":["外端","近","顶"]},
    "C":{"xy":[80,61],"at":["里端","远","后底"]},
    "D":{"xy":[160,104],"at":["外端","近","前底"]}
  },
  "checks":[{"a":"D","b":"C","axis":"Z","expect":"equal"}]
}
```

用同一张图的像素坐标和投影轴方向向量，`error_px` 包括取点及方向误差。每个 `at` 按 X、Y、Z 给出位置名称。只对已证实相同的坐标复用名称。两点共用 X、Y 时表示在同一条竖线上。待比的高度各取独立名称，`expect` 可省略，不参与反算。

查看从 a 到 b 的 `range_px`。本例后端比前端高，先修正侧视图槽底的倾斜方向，再重取主视图中的交线。区间含零、站位不相连或相互矛盾时，沿 `recheck_points` 回查，不能把无法区分当作齐平。证据不足就保留多个结构候选，再从能区分的方向取证。各方向结果只用于比较同一轴上的先后，不能互作长度比例或充当尺寸。透视图不适用。

### 由正投影画斜二或正等轴测图

运行 `python scripts/recover_views.py 题面.json --axon --sheet 轴测.svg`。沿用[已配准的基本投影](#从直棱视图还原候选) `given`。 `"style":"cabinet"` 使 X 向右、Z 向上、Y 向左上 45° 缩半。 `"style":"isometric"` 使 X、Y 分别向右上、左上 30°，Z 向上，三个轴均按实长。图幅比例 `scale` 默认为 1。仅适用于平面直棱体，输出可见线。

先用题面生成候选。留存首答后，复核时可另给 `draft`，用一组可见线段表示轴测草图，每段为两个端点。以模型原点的投影为零，向右向上为正，按实际轴长还原为毫米。 `draft_epsilon` 只控制草图比对，默认随 `epsilon`。D 是待核图，橙色标出原始投影找不到支持的棱段。下方编号对应候选，多个编号并列表示不同实体的轴测外观相同。遇到多段线同时错位，优先看候选的 `joint_review`。它保留原有线型，只试移一个公共端点，再核对整幅可见线。有其他差异就不提这项修正。 `matches` 只表示与草图吻合。候选不唯一、图线缺失或仍有矛盾时保留待核，勿用题解补出题面没有的棱。

### 画正等轴测练习图

复核直棱轴测草图时在计划里加 `"draft":{"origin_mm":[70,85],"visible":[[[10,65],[20,65]]]}`，给出模型原点在草图里的投影和本图全部可见棱线。纸面单位为毫米，向右和向下为正。程序比较消隐后的线段，返回 `draft.edits` 以及原草图坐标下的 `draft.revised`。两个接点都已有其他棱线时也要核对中间漏线。不要把中心线、辅助线和剖面线混进来。曲线轴测图另核。

确认实体轮廓后，在上述 OCP 环境执行 `python scripts/draw_isometric.py part.step plan.json study.svg`。只新建本地练习图。已有内存实体时直接用 `isometric_study.render(solid, plan)`，结果含 SVG 字符串和核对数据。正式交付仍走原生工程图流程。

```json
{"eye":[-1,-1,1],"scale":1,"paper":[210,148],
 "anchor":{"point":[0,0,0],"at":[90,120],"tag":"P","lowest":true},
 "cut":{"parent":"F","cut_path":[[12,39],[12,17],[-6,17]],
        "arrows":[[1,0],[0,-1]],"lining":"solid"},
 "circles":[{"center":[12,0,17],"axis":"Y","radius":5}]}
```

遇到斜二测题，把上例的计划换成 `{"projection":"cabinet","eye":[-1,-1,1],"scale":1,"anchor":{"point":[0,0,0],"tag":"A"}}`。正面 X、Z 保持实形，Y 轴向左上 45° 退深，取半长。按题面箭头选择左右和上下方向，`eye` 的第二位固定为 −1。用 `depth_axis_mm` 核对每毫米进深的图面位移。观察贯穿圆孔时，远端只画未被遮住的弧，孔开到台面还要保留两条槽边。该模式用于完整实体。正等测题如需看底部，将正等测视向的第三位改为 −1，检查指定起点与各投影一致。

题面或评分项要求辅助作图时，先看斜面、收口槽和正多边形。计划里加 `"profiles":true`，程序从剖切前的实体按图上比例补辅助图。检查返回的 `profiles` 里斜边的跨度、升高量和角度，槽的两端宽度，以及正多边形的边长。仅当同一面上的正多边形内外圈同心、同向且边数一致时才返回法向间距 `normal_gap_mm`。辅助图只处理平行坐标面的直棱。图上跨度或高度不足 3 mm 的细小斜边、任意空间斜线和曲面另外核对，不能把投影长度当真长。

练习要求保留作图过程时，可加 `"elevations":true`。程序在图上方按视向排列剖切前的端视和立面轮廓，联接两向同高点。检查半圆槽、轴套或凸台可加 `"auto_axes":true`。仅给能从同一圆柱面、两端圆边和实际可见弧确认的部位补纵向轴线。辅助轮廓不进入原生零件图。

上例适用于从原点沿正轴延伸的 40 × 16 × 32 方块，沿 Y 轴钻通孔。只给 `eye` 可直接画完整实体，三个正负号代表从哪个方向看向原点。三轴都按给定比例量取，纸面坐标从左上角起算。题目给了起点时用 `anchor` 指定保留实体的真实顶点。也可将 `point` 换成 `"views":{"F":[40,0],"U":[40,0],"R":[0,0]}`，由已配准的正、俯、右视图交会还原坐标。先看该点在轮廓上还是在外形尺寸延长线的交点。仅在题面表明是外形包络角时加 `"kind":"envelope"`，核对原实体三个方向的极值并画辅助线。`anchor_on_vertex` 表示是否落在保留体顶点，`anchor_offset_mm` 为起点比实际最低轮廓低出的图上毫米数。仅在题目还指定最低点时要求 `lowest`。省略图幅和纸面起点可按轮廓自动留边。出界、方向或标记有冲突时暂停该图。

按[机械制图 轴测图](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=52098A4E44A7F21B33FB11F2609052B4)核对画法。只在单个均质零件且两块剖面均为应画剖面线的材料时设 `lining` 为 `solid`。沿母图给出的直角折线和两端箭头切掉朝向观察者的四分之一区域，用保留实体消隐。分别重取两个剖面的实料、孔和原有台阶，按坐标面对角线的投影方向填线。报告中的面积为切开的实际面积。纵剖肋板把 `lining` 改为按剖切面分组的对象，例如 `{"ribs":{"F":[{"id":"web","axis":"Y","xy":[22,11]}]}}`。复核 `unlined_ribs` 的厚度、实料、留白面积和根部分界线，`section_mm2` 只含应画线的区域。装配件或局部深度受限时另按结构处理，不能将全部区域直接填满。可选 `circles` 核对实体原始圆边后画投影辅助框和中心线。以坐标轴为起止半径的四分之一圆或半圆可在该项加 `"arc":true`，按实体圆弧所在象限保留必要的作图线。台阶截短的非整象限圆弧，另加 `through`，指定实际圆弧上的一个三维内点。按真实起止点和跨过的象限作辅助切线，用 `trimmed_arcs` 核对圆弧角及端点。端点、整圆或已切掉的部分不能作为选点。有槽口使同一内圆柱面再次外露时，在起始孔圆上加 `"repeat_visible":true`，按实际拓扑、朝向和消隐后的圆弧找第二处入口。复核 `repeated_rims`。仅在沿同一轴线补中心线时使用，分体圆柱面和对侧出口另查。`guides` 可加三维构造折线，`axes` 可按已核实的三维端点对补练习图轴线。练习图与源模型按同样权限保管。

### 从实体截取剖面与断口

两张基本视图能确定某个矩形范围的完整壁厚和空隙时，在 `--view-checks` 中加 `layers`。先由虚线端点追到窗口实际纵深，避开倒圆、沟槽等局部变化。下例从左视图取窗口，横向为负 Y、纵向为 Z。深度来自正视图中的 X 坐标，沿 X 有两层壁和一个贯通区。

```json
{"L":{"layers":[{"id":"opening","from_view":"F","window":[-8,27,5,42],
  "spans":[[-8,-3,"solid"],[-3,5,"clear"],[5,8,"solid"]]}]}}
```

`window` 按左下、右上两角的图面坐标填写。每段 `spans` 用另一基本视图中对应深度的有向投影坐标，由小到大排列。只写有独立依据的区间。程序将其换到模型系，用实体布尔运算查整个指定体积的多料或缺料，`conflict_mm3` 给出差量。其他范围不据此放行。有多个独立重构候选时，`projection_volume.distinguish(候选实体字典, 视图要求)` 同时比较 `checks` 和 `layers`。只有一个方案全符且其余均有明确矛盾才给出 `selected`，不会改动原件。

完整轴剖还可以给 `"passages":[{"id":"straight","entry":[[4,20],[12,20]],"back":[16,0]}]`。用本剖面坐标指定两个真实入口角及对向外端面上的点。程序在处理肋板免剖之前读取实切轮廓。两侧均有连续孔壁和出口才判定通孔。分离的孔壁段按 `wall_spans` 分列，不能由此合并不同工序。圆弧边界、交叉通道、分层台阶或后方仍有实材时转由模型孔壁和邻面核对。

已确定剖切位置，或长轴、管件确实按断开方式表达时，把 `sections` 加入对应的 `--view-checks` 视图。普通端面省略此项。装配拆画时选中本件重新算，整体开口、相邻零件和断开位置不能靠同心的投影圆推断。

```json
{
  "F": {"sections":[{"id":"A","kind":"half","at":0,"parent":"R","side":"bottom","divider":0}]},
  "R": {"sections":[{"id":"end","kind":"break","at":32,
         "shown":[{"xy":[0,0],"hatched":false},{"xy":[9,0],"hatched":true}]}]}
}
```

- `at` 用原模型坐标。F/B 取 Y，R/L 取 X，U/D 取 Z。方向反过来时不反转该坐标。全剖 `full` 和半剖 `half` 给母视图 `parent`。半剖按目标图的 `top`、`bottom`、`left`、`right` 指明剖开半侧。分界位置 `divider` 取目标图相应的纵或横坐标。断口 `break` 取被截短处的实际内部截面。
- 已给出直角半剖标记时，用母图上的两个端点和拐点代替 `at`、`side`、`divider`。例如目标 F 的 `{"id":"A","kind":"half","parent":"R","cut_path":[[0,45],[0,0],[-40,0]],"arrows":[[1,0],[0,-1]],"shown_side":"bottom"}`。按端点、拐点、另一端点给出模型毫米，原点为模型原点投影，横向右、纵向上。两端箭头向量依次给出，未画箭头可省略 `arrows`。程序换算切去的象限。可选 `shown_side` 表示已画出的半侧。此例会返回 `side=top`、`action=switch_half`，按上半剖重算材料及剖后可见边。观察方向或箭头矛盾时需复核。
- `--details` 的 `projection` 下逐视图取 `sections`。按 `regions` 处理每块材料，保留 `outer` 内的 `openings` 留白。断管可得到 `annulus`，实心段可得到 `disk`。偏心孔、多个开口、断续材料按实际闭合边界处理。此处只给截到的部分，仍需另查剖后轮廓、装配遮挡和不剖件。
- 按[装配图表达方法](https://znzzgcxy.jxue.edu.cn/2021/0622/c324a10074/page.htm)，装配纵剖中已确认本件为实心轴时，可在 `full` 或 `half` 加 `"shaft_axis":"X"`（按实际选 X、Y 或 Z）。轴向横剖、套筒及普通零件图不加。程序沿剖面核实横孔两壁、圆弧槽口和台肩，按相邻特征净距限制局部剖界。中心截面比轴体短时，按两侧槽壁及槽底确认端部叉口。`fork` 在根部保留一段剖面，叉口内留白，后侧耳板和穿过两耳的销按装配遮挡另查。`material_area_mm2` 是原截面面积，`area_mm2` 和 `regions` 只含局部剖面线覆盖范围。`local_sections` 内 `limits` 为各段建议波浪线的起点、经过点和终点，`patches` 是区域下标。用 `shown` 分别核对孔槽、邻近轴壁和正常留白处。只有 `lining_required` 表示应画剖面线，`material` 表示原截面有材料。核实相邻件是否确实遮挡，复杂槽、偏心孔或剖界拥挤时另选剖法。
- 阶梯剖用 `{"id":"P","kind":"offset","parent":"U","cut_path":[[-5,9],[22,9],[22,21],[51,21]],"arrows":[[0,1],[0,1]],"linework":{}}`。例中目标为 F，母图按模型毫米给出两端和全部转折点。根据零件选择穿过孔轴的平行站位，转折段须位于连续材料，避开孔口及可见、被挡的棱边。每站按 `stations[].band` 截取。区域闭合边上的 `join` 和半剖的 `divider` 不画粗实线。出练习图时，把该项放进 `study_views.render` 的 `sections`，用 `"view":"F"` 替换 `"linework":{}`，明确给出两端箭头。母图在转折处画短粗折线。按各段实际切到的要素核对孔轴，不把别段同投影的背孔带进来。
- 按 [GB/T 4458.6](https://std.samr.gov.cn/gb/search/gbDetailed?id=1YungLBSMlY%3D&mode=p) 第 4.4 条和[纵剖肋板图例](https://skills.gdep.edu.cn/res/suite/pdf/2019/12/9171058.pdf#page=19)区分实际材料和应画剖面线的区域。已确认用途的等厚肋可在 `full` 或 `half` 加 `"ribs":[{"id":"web","axis":"Y","xy":[22,11]}]`。给肋厚方向和目标视图截面内的一点，按实际模型坐标修改。程序按两侧等形平面、肋内实料和更宽的支承面提取范围。保留轮廓，沿 `rib_interfaces` 画肋根分界，`shown` 返回 `material` 和 `lining_required`。交叉肋只选纵剖的一片，取点避开交界。另一条肋横截部分和轴座保留剖面线。两侧肋根接同一外圆柱时，按剖切位置重算轴座边界，不能把外表面交线直接投过去。拔模、过渡圆角及两侧轮廓不一致的连接单独核实。仅凭薄壁形状不能认定肋板。
- 全剖、半剖和阶梯剖可加 `linework`。传空对象时返回应画的可见轮廓 `visible` 及剖面边界以外仍可见的部分 `beyond`。按[过回转孔轴线的断面处理](https://study.uestc.edu.cn/wlxt/ncourse/medg/web/zhitu/296162019524037312433577435745210462227035838261023223398261022535123548.html)复查孔后的投影。`axial_openings` 只提示完整回转面，局部切掉的孔口仍须复核。装配图指定 `shaft_axis` 时按各件遮挡另查。
- 比对时给 `"linework":{"drawn":[{"id":"k","a":[0,0],"b":[40,0]}],"complete":true}`。只填该剖视图模型坐标中的可见实线，圆弧用 `center,radius,start_deg,sweep_deg` 从右方逆时针，整圆省略角度。剖后仍可见的斜孔椭圆沿用投影检查的半轴和参数角。排除中心线、剖面线、尺寸和符号。缺省只查列出的线段，多出的部分见 `remove`。确认已列全才给 `complete:true`，据 `add` 补线，优先查 `missing_beyond`。未解析曲线交局部复核，不按缺线增删。修正后再比对整幅。
- `trace` 将切面换算到母视图。按 `at` 处外包络沿 `out` 延至图外，`arrow` 为指向。默认保留标记。按 [GB/T 4458.6-2002 第 6 节](https://it.szu.edu.cn/__local/0/F5/A5/253FE48A3D8D6E2E3A29B6AD5DD_5895FB86_64946.pdf#page=15) 允许省略时给 `"marking":"gb"`。按投影关系配置且中间没有其他图形才给 `"adjacent":true`。单一剖切平面经过对称或基本对称平面时另给 `"symmetry":true`。保留明确要求的标记。
- `shown` 可省。核图时用目标图坐标填读图点，`hatched` 表示该区域有无剖面线，不按某一条线是否经过采样点判断。结果 `planned` 是计算出的范围，`agrees` 只表示所给位置相符。按 `add_hatch`、`clear_hatch` 修正对应区域，遇 `review_boundary` 需在边界两侧重取点。剖切遇同平面的台阶会扣除原有面。断口与台肩重合、近似共面、非直线圆弧边界或所得面无效时转 AI。原生工程图仍通过 SOLIDWORKS 创建和复核，不能把轮廓数据手绘成剖视。

## 从答案定位到真实要素

例如 `start.cmd inspect "轴.SLDPRT" "套.SLDPRT" "套.SLDPRT" --assembly "机构.SLDASM" --instance - --instance "套-1" --instance "套-2"`。同一装配只读打开一次，同一路径和配置共用实体扫描，每个实例单独保留配合、变换和报告。确定出图对象前先核对每个装配位置的要求，不把某个位置的结论套给另一位置。

装配分析的 `brief.shaft_interfaces` 按轴颈和配对孔实例列出轴颈范围、配对孔范围和实际轴向交集。相同孔径下不能合并不同实例的配合段。`geometry` 只说明几何相符，`direct_mate` 另记同轴配合，二者都不授权公差或检具基准。

剖法先看 `inspect` 的 `section_candidates`。两端凸缘同时挡住中间支承段时，`half` 给出内外圆弧、剖切平面和分界面。长圆槽列下方有共同凹台，且剖切能兼顾其间的支承开口时，`full` 给出剖面及应保留的槽口投影。方向均为模型坐标轴，按当前视图矩阵和实际裁剪轮廓复核，避免重复剖。

原生投影与图纸同尺度时使用图纸比例。对需要同时标孔心位置的自动轴剖，只在母图轮廓外调整剖切线端头，留出就近定位空间。按[原生剖切线显示信息](https://help.solidworks.com/2021/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetSectionLineInfo2.html)分别避开箭头和代号，复开后用实际尺寸线及界线核对。剖切位置和内部转折保持不变。

半剖同时看 `symmetry_candidates`。它按成品面配对，坐标为模型毫米。若内外形适合在同一正投影表达，可在本件 `targets.half_section` 指定 `view`（F、B、L、R、U、D）和剖开的 `side`（left、right、top、bottom），方向相对于该视图。有明确直角半剖路径时，保留 `view`，用母图的 `parent`、`cut_path` 和可选的 `arrows` 替换 `side`，写法见[剖面与断口](#从实体截取剖面与断口)。以本次 SOLIDWORKS 原生母图的模型投影坐标为准。程序按实际视图矩阵核实拐点、切面和分界线。不同软件的前视方向可能不同，不能直接照搬模型坐标。采用偏置截面时加 `through`，填截面内一处回转轴的圆柱面键。省略时，另验深度方向的对称面。对两圆柱相贯的边界，先按实际邻面核实交线是否有独立分支。闭环不采用曲线接缝当端点，开弧用[实际裁剪边的最近点](https://help.solidworks.com/2021/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetClosestPointOn.html)辨别保留侧。相切、分叉或端点不明时另核。程序复核真实边界、邻面及保留侧可用的同心圆弧，用原生剖视及中心符号延长臂分界，复开后核对剖面线范围和关联。[GB/T 4458.6—2002 第 5.5 条](https://it.szu.edu.cn/__local/0/F5/A5/253FE48A3D8D6E2E3A29B6AD5DD_5895FB86_64946.pdf?e=.pdf#page=12)允许接近对称且不对称部分另有图形表达清楚的半剖。自动生成仅用已核实的对称结构。评题遇到局部差异，先点明不对称的特征，追到补充图形的具体轮廓及孔位，再判断是否适用该条。无法核实则标记待审，必要时改用局部剖。

`inspect` 同时返回向导孔 `holes` 和独立内圆柱 `solid_profiles`。后者按端部邻接、轴线和环肩还原各段，`entry` 表示几何测量起点，实际进刀端应结合工艺确认。`depth_mm` 只给盲孔至平底或钻尖开始处的距离。通孔仍需核对 `stages` 的局部深度。`uncertain` 保留待查，不直接定为盲孔或通孔。结合 `faces` 和装配关系确认孔的用途，避免给止口套螺纹或把毛坯圆柱当作已加工孔。

`inspect` 的 `tapers` 给出可由六向极值、锥面参数和面积交叉核对的候选。方向指向小端，`included_deg` 是全角。锥面用途、基准截面和精度仍取本件依据。按[圆锥标注](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=36DE96AA3F70CD71E06397BE0A0A23D9)与[锥度和锥角系列](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=0016784124EF0655B348E77832DB9DFA)区分标注方式和数值选用，程序不自动套用系列值。

可用 `scripts/review_plan.py` 的 `taper_checks` 独立复算。每项给 `kind`、`length` 和两端值，圆锥用 `cone` 加 `diameters` 或 `radii`，单斜面用 `slope` 加 `heights`。按需给 `ratio`、`angle_deg` 和 `narrow_at`（`start` 或 `end`）。如 `{"kind":"cone","length":80,"diameters":[28,null],"ratio":"1:20","narrow_at":"end"}` 可反求小端。只在已知显示舍入步长时给 `size_step` 或 `angle_step_deg`。核实两站的实际间距，不能把中心到端点的长度换成全长。比值冲突时保留 `given` 原始数据和实算比值。`alternatives` 是分别保留一端尺寸或保留两端尺寸时的反算值，仅供 AI 找出须核实的条件。冲突时不代选，不授权修改设计。

`rounded_slots` 返回相切侧壁 `flanks`、端面 `entries`、圆头 `ends` 及真实槽宽。仅当两端共用同一对侧壁时给出端圆心距 `center_distance` 和槽总长 `overall`。仅识别出一个圆头时不推定另一端敞开。正视图与通过端心的纵剖面使用原生中心标注。单圆头的槽宽可按 `span` 的 `gap` 取两侧壁。两个不同的独立圆头沿同一槽向布置时，核准后用 `slot` 的 `end_pitch` 量圆心距，`ends` 各给一个真实端面键。程序核对共同深度、同一直线、开口面和两侧相切边。量槽宽用 `width`，`ends` 只给代表端的一个面键，同工序、同宽的其余独立圆头放进 `same_operation`，每组一个键。不能把两处独立圆头当成一条长圆槽。

`slot_rows` 把同方向、等高且共轴的相同长圆槽按孔心次序排列，给出各段实距。仅在确认加工要求相同、定位与公差链允许时，才将对应 `proposed_actions` 用于本件 `actions`。已标部分仅补缺项。各槽可在不同的平齐安装面上，写入时仍需在同一入口视图看清真实端弧与切边。

加工相关时，使用本件 `inspect` 返回的面键填入 `targets.machined`、`targets.important` 和 `targets.stock` 数组。重要面是加工面的子集，毛坯面与加工面互斥，未列出的面保持未分类。用 `targets.machining_uses` 数组只指定实际受影响的操作，`location` 对应定位起算面，`holes` 对应阶梯孔入口，`finish` 对应粗糙度。其他明确的具体要求用 `targets.actions` 绑定。无关时省略这些分类与作用范围。加工分类不会生成默认配合、公差或 Ra。

`targets.order` 为基准引用顺序数组，`targets.faces` 按用户基准代号保存对应的面键数组。面键取自本件 inspect 结果的 `faces[].key`。`targets.ra` 将面键映射到 Ra 数值。标识无法唯一回到实体时重新识别，不能凭近似位置决定。

外部给定的尺寸先按同一零件、同一模型方向和真实端点，用 `chain_constraints.audit` 比较带正负方向的各段及总长。每段含 `key`、`axis`、`start`、`end`、正值 `value` 和方向 `sign`，数字单位为 mm。已知偏差才填 `limits`，需要核实的实测长度填 `measured`。`reference` 参考项不参与其他尺寸的起算。与实物不符时先查来源、比例和投影，不以取整消除矛盾。

`targets.actions` 按依赖顺序选用下列原生操作。位置 `xy` 为图纸毫米坐标。目标边的 `faces` 填相邻面键，可用三维 `center` 与 `diameter` 或 `ends` 两端点消除歧义。同一条投影边只能在指定的 `view` 中匹配。不要把用户自由文本当成 CAD 命令。

| kind | 需要的信息 |
|---|---|
| `solid_bore` | `face` 是 `solid_profiles` 中入口第一段孔壁对应的面键。`mode` 按已确认用途选 `plain` 光孔、`seat` 配合止口、`counterbore` 沉孔、`channel` 仅通至另一孔的横孔。单个通孔要同时显示孔壁时，`view` 指定孔口正视图，`section_view` 指定与它垂直的正投影视向。程序过孔轴作原生全剖，实测双壁建中心线，复开核实视向、剖切位置和填充。孔径和两向定位保留在孔口视图。被相贯线分开的同一通孔按 `entry.face` 指定一次。多入口主孔的 `intersections` 记录每处交会，异径对钻各按自身入口指定，等径且证实同一次通钻时才合成一个 `plain`。单段横孔识别为 `to_channel` 时，程序在正视孔口量径，优先共用垂直于主孔轴线的直剖或阶梯剖，逐孔核实两壁终点，不赋钻深。可用 `carrier` 指定入口面键。`id`、`value` 和 `spec` 仅对应首段直径。沉孔不附尺寸公差。多段有限深度须指定 `depth_origin`，全部从入口量用 `entry`，逐段从台肩量用 `shoulder`。可直接量径的直通孔和已剖明终点的横孔可同时指定 `view` 和 `xy`。导入体的孔口若只能作为轮廓证据，`section_diameter` 为真，须用过轴纵剖量两侧实壁。此类孔与有限深度孔由程序选择剖面和实壁，只有有限深度才量肩底线 |
| 成组 `solid_bore` | `inspect` 的 `solid_series` 只列几何候选。已确认同工序、同功能、同精度的直列或矩形孔组，把全部入口孔壁键放进 `faces`，省略单项 `face`。用途仍用 `mode`。同组只指定一次。程序核对入口、各层、孔数与中间遮挡，选择代表孔和剖面，用原生中心符号连接孔口。斜面在主视图上积聚成线时，按斜面自身坐标识别行列。正视孔口的辅助图使用原生投影箭头，必要时从该图过整排孔轴剖切。合标后逐孔复核实际剖到的两壁和中心线。复合倾斜、缺少可投影轮廓或无法核实观察方向时保留待核。分布圆、缺角和错列不按矩形组处理。 |
| 直列或矩形组的定位 | 单孔或合标组可在 `solid_bore` 内加 `"locate":{"method":"chain","from_edges":["侧面键一","侧面键二"]}`。填两个与开口面相接的真实侧面键，程序各取唯一交边。按已确认的工序尺寸链选 `chain`，从同一基准逐孔定位则选 `baseline`。各方向分别只标一次站位，使用原生孔心关联，按实距排版。斜面取辅助投影。缺边、多个起算边、跨孔列起算、错列、圆周组和特殊公差链单独核对。未确认两向起点与方法时不加此字段，不能据孔径已标认定定位完成。 |
| 均布 `solid_bore` | `solid_circles` 是几何候选。确认本件按分布圆定位后，每一工序单独给全组 `faces`、`mode` 和 `pitch_circle`。后者的 `axis` 取 `axis_faces` 中经核实的定心圆柱面键，可附 `diameter` 校核分布圆直径。至少三个完整孔口。程序量取节圆、标均布、按需补定位角。不同工序共用同一节圆时，使用相同的定心面。分度不均、缺孔、投影遮挡或分组有疑问时保留待核，勿补齐假想成员。 |
| 横孔的台阶及对侧封底段 | `stepped_to_channel` 用 `solid_bore`，`mode` 选 `channel`，指定入口孔壁及 `depth_origin`。程序按真实台肩量深，通入横孔的末段只在轴剖中量直径。`channel_stop` 是通道另一侧的独立封底孔段，另给该孔壁的 `face`，只在有唯一同轴入口且工艺确认从该面量取时，用 `carrier` 指明 `possible_reference.plane` 所对应的面键，选 `mode` 为 `channel`、`depth_origin` 为 `entry`。保留真实孔径和入口至圆柱终点的轴向距离。程序不从通道弧面起算，也不自动认定贯穿、攻通或钻削顺序 |
| 轴上的 `solid_bore` | `shaft_through` 和 `shaft_blind` 都用实际孔壁面键 `face`，可给外圆面键 `carrier`。按已确认用途选 `plain` 或 `seat`。程序按孔轴纵剖，必要时合并为阶梯剖。通孔不写深度，`section_span` 只核对剖面。只有少数孔需要露出且无其他内腔须共同表达时，经轴心的单层 `shaft_through` 可给 `"local_section":true`，可选基本视图 `view`。程序在本件基本视图生成[原生局部剖](https://help.solidworks.com/2021/english/api/sldworksapi/Create_BreakOut_Section_Example_VBNET.htm)，按邻近台肩和孔的间隙定剖界。多孔逐孔提供入口面键。在实际孔壁间量直径，复核剖深、两侧面域、中心线与实测直径。偏心、斜孔、座孔、相交孔及剖界拥挤时另选常规剖面。盲孔仅在已确认从外圆母线量至平底或有效钻径终点时设 `depth_origin: outside`，其他起点单独处理。曲面入口横孔 `radial_channel` 用 `mode` 为 `channel`。若有 `shoulder`，以沉台外层孔壁的面键指定 `face`，核实外圆最高母线是工艺起点后给 `depth_origin` 为 `outside`。程序在同一纵剖量两径及环肩深度，核实两段原生轴线对接。 |
| `cone` | 从 `tapers` 选经确认的完整外锥面 `face`。按实际控制要求选 `measure` 为 `large` 大端直径、`small` 小端直径或 `angle` 全锥角。全锥角须给 `value`（度），只对同一外锥的两条实长轮廓量角。可给 `spec`、`view`、`xy` 和 `id`。端径取真实交界圆，尖顶没有小端圆。题设或工艺控制锥度比时不能擅自换成角度。 |
| `journal` | 已确认的外圆面键 `face`，候选见 `inspect` 的 `outer_lands`。优先选择轴线横向的正投影视图，先按侧向投影的整圈边量直径。只有大圆弧时，按弧端、角度和观察方向确认两相对切点都在弧内，再读取原生量值。可用 `carrier` 指定邻接端面。相同直径的不同轴段分开选择。多轴颈细长轴沿模型 X 向时，程序按主视、端视、纵剖和横断面各自的宽度选比例。旋转或斜投影、偏心和固定位置另行规划。核对原生轮廓时仅缩放视图内的坐标差。 |
| `shaft_offset` | 从 `shaft_offsets` 选两段平行外圆的面键 `faces`。同轴段遮挡时按本件确认能看到的 `other_pairs`，每对轴线控制一次。端视图用两个完整圆心按实际偏心方向量取，重开再确认未转到相切条件。可给 `id`、`spec`、`view`。 |
| `shaft_axis` | 指定 `view` 与同轴的一组外圆面键 `faces`。纯车削件可从完整共轴柱面及其端面确定投影轴，检验基准仍按装夹确定。正视、侧视和斜视的圆边分别按实圆、直段和椭圆的投影范围避让，不能凭接缝点或半圆端点处的投影半径认定为正视孔口。核实三维共轴后优先选同一圆柱面的两条相对投影轮廓生成原生中心线，也可关联真实圆柱面。逐一核对目标视图、支承面和实际端点。遇到[空引用](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAnnotation~GetAttachedEntities3.html)不能凭线形认定关联。SOLIDWORKS 可能并段或拆段，以所有目标轴段的连续覆盖和原附着面验收。 |
| `slot` | 取 `rounded_slots` 中一个完整长圆槽的两项 `ends`。`measure` 每次选 `width` 槽宽、`overall` 总长或 `arc_pitch` 两端圆心距中的一项。相同工序可用 `same_operation` 列出其余槽各自的两项 `ends`，自动核对几何并带出总数量。量共轴两槽中心距时选 `pitch`，用 `other` 指定第二槽的 `ends`。可选 `view`、`value`、`id`、`spec`。直接取自正投影，保留两端弧外切条件或模型边的中点约束。 |
| `shaft_flat` | 从 `shaft_flats` 取 `carrier` 和完整的 `flats`。按[便于直接量取的原则](https://fztr.file.gkfz.net/pdf/92b20aa167950b46aaadfb2e16b538b4.pdf#page=2)，在确认按剩余高度或对边距检验后使用。单面量到对侧外圆相切处，双面量实际对边。高度用端视 `view`，轴向用 `length_view`，均可自动选。线性偏差可给 `height_spec` 和 `length_spec`。已有长度控制则给 `length:false`。仅处理有完整肩弧、延伸到端面的单面或同起点等深对称双面。缺少完整外圆证据或另有槽孔时单独判断。 |
| `keyway` | 从 `inspect` 的 `keyways` 取 `floor` 和 `carrier` 实面键。轴槽自动取横断面和轴向剖面，量槽宽、槽底至对侧外圆的跨距和槽全长。轴端开口槽（`mouth`）从实际端面量至另一端，核实缺口、倒角和槽底，不再加轴向定位。两端封闭时可指定 `from_face` 从端面定位到近端。轴肩剖成两段时，先核实来自同一圆环，再取靠槽一段。贯通毂槽从端视图取宽度和跨距。仅在需要同处配合直径时另给 `diameter: true`。可选 `id`、横断面 `view` 及 `width_spec`、`span_spec`、`length_spec`、`offset_spec`、`diameter_spec`。如 `id` 为 `seat`，对槽宽引用 `seat_width`。若加工面或检验方式不符，交由 AI 根据本件三维判断，不假定键长或配合等级。若已确认采用 [GB/T 1095-2003 表 1](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=71F772D79A24D3A7E05397BE0A0AB82A) 及跨距标法，给 `key_standard`，含 `standard`、`key`（普通平键宽高数组）、`joint`（正常 `normal`、紧密 `tight` 或松 `loose`）。程序从实面核对轴槽、毂槽及宽深，按联结类型补齐槽宽公差和跨距偏差。轴槽取 d−t₁，毂槽取 d+t₂，见[量取示例](https://courses.gdut.edu.cn/pluginfile.php/671537/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6%E4%B8%8E%E5%B8%B8%E7%94%A8%E4%BB%B6-%E7%AC%AC4%E8%8A%82%E9%94%AE%E4%B8%8E%E9%94%80.pdf#page=14)。已有偏差冲突时先确认。只读复算用 `kind=keyway_standard`，同样三个字段外另给 `side`（`shaft` 或 `hub`）、`diameter`，可给 `shown` 核对原标注。禁止按直径推定键规格、对称度或粗糙度。 |
| `shaft_length` | 同轴两端面或轴肩的面键 `faces`。偏心结构明确控制两平行实面时加 `parallel_planes:true`。端面边可为倒角小圆或被铣扁截断的圆弧，按真实端面及三维弧端确认。按测量起点选择控制尺寸，短段靠内、总长靠外。端面不能用圆心深度或相邻轴套的接触长度代替。排粗糙度和公差时给整条尺寸界线留空，包含端点外伸。确认仅供参考时用 `spec.reference`。 |
| `radius` | `face` 填已确认的局部圆柱面或圆角环面键。可给 `id`、`view`、`value` 和 `spec`。从 `radius_candidates` 选取并核实工艺。环面优先复用过轴剖面，开口圆弧用正投影。圆柱形开口弧需定位圆心时，`locate.from_edges` 给与该弧共端面的一个或两个实际起算侧面键。程序在同一视图关联半径、原生中心符号和圆心定位尺寸。圆心已经落在起算线上的方向不用再给。相同视图和空间圆心的不同半径默认共用一个原生中心符号。同一环槽过轴剖成一对半圆时，只标一个半径，按两边真实弧段各建原生中心符号。STEP 全剖的 `groove_centers` 列出直台面上半圆槽的圆心及端点。孤立定位弧需指出中心时给 `center_mark:true`，过渡圆角默认不加。`center_mark:false` 将该弧排除在自动建标范围外，保留已有标记。程序选取实弧内部的径向箭头落点，保存后核对原生半径、弧段、邻面和实际箭头。完整圆孔不可借半剖改标半径。 |
| `axis_pitch` | `sources` 填同一过轴剖视里两项实体孔直径的 `id`。通过两条原生中心线量孔中心距，复开后再核对轴线与孔壁。只有两轴平行、正投影且同深度才可用，阶梯剖切不能把错层孔间投影距离当实距。支持 `value` 复核、`spec` 定位尺寸公差或参考尺寸。 |
| `section_diameter` | 已确认的过轴直径。完整外圆或内腔用 `face`，被槽口截开的同一圆柱用 `faces`。从 `interrupted_lands` 取候选后先辨明加工和配合用途。有剖面穿过两侧实壁就复用，否则沿能同时剖到相对母线的方向剖切。可给 `spec`、`view`、`id`。毛坯只允许以 `overall: true` 表达经核实的最大外径。普通整圆轴段仍用 `journal`。 |
| `span` | 已确认的两平面键 `faces` 和 `mode`。槽宽用 `gap`，外宽用 `outside`，同向台面至槽底的高度差用 `step`。矩形斜肋的实际横宽仍用 `outside`。若控制斜面的投影距，用 `projected`，给出斜面 `carrier`、起止相邻面 `faces` 和正投影 `view`，按两条不同深度的实边量取，不用斜面实长代替。与已指定外宽重复的自动外形尺寸按同一配置的同一对实面消重，其他等值尺寸保留。按侧壁真实端点和可用空间选视图与位置。圆角凹腔从 `round_pockets` 取 `proposed_step`，只有确认需要该深度才加入动作。自动选过轴剖面，从口端实面量至平底，跨过相切圆角。已有总厚和底厚时省去该尺寸，确需查阅可选 `spec.reference: true`。外宽和槽宽可用同深度剖面，程序会复核两侧实面、投影重合区和实际跨距，并与普通视图一起排除尺寸链重复。两侧壁完整、槽内有净空时可将深度放在槽内。可给 `carrier` 指定共同端面，给 `value` 复核实测值，或给 `id`、`spec`。指定 `xy` 时须同时指定 `view` |
| `size` | `id`、`view`、`edges`、`axis`、`value`、`xy`。按量取方式选择 d、r、h、v 或 a。可使用原生 `spec` 指定精度、上下偏差和配合 |
| `datum` | `label` 给基准字母。已确认的支承平面给 `face` 面键即可，也可指定 `view`。轴线基准给单个已核实的 `dimension` 直径代号，可省略 `xy` 让程序按正视圆、外圆投影或剖面孔壁选端，复开核对原尺寸和引线。指定手选位置时给 `view`、`xy` 和真实 `edge` 或 `dimension` 代号 |
| `gtol` | 给 `frames`。外圆径向跳动和表面形状公差可指定 `feature` 为 `surface` 及 `face` 面键，支持 `SRUN`、`TRUN`、`CIRC`、`CYL` 和 `STRAIGHT`。轴肩端面跳动选 `plane`。窄肩优先在有定位尺寸的剖面找实际直边，从外凸端点沿投影向外延长。不得向凹角或实体内部延伸。复开核实端点、共线约束及原生公差引线。实面可给 `feature` 为 `plane` 及 `face` 面键，程序从真实投影或剖切面选取，手动指定时用 `view`、`xy` 和 `edge`。轴线用 `feature` 为 `axis`，`dimension` 引用前面给过 `id` 的直径尺寸，自动跟随它的视图。已确认的单槽中面对称度用 `feature` 为 `median`，`dimension` 引用键槽派生的 `seat_width` 或一个长圆槽 `width` 操作的尺寸代号，框格使用 `SYMMETRY`、不带 `D` 的数值和一个基准格。按[键槽剖面示例](https://oss0-cdn.changxianggu.com/book/chapter/5_9787111600077.pdf#page=18)区别槽宽与槽底跨距。`frames` 给一或两行，每行按符号代码、数值字符串、基准格列表组成。`D` 前缀仅用于直径公差带。例如 `["PERP","D0.03",["A-B","C"]]` 中 A、B 共同建立第一基准，C 为第二基准。无基准用 `[]`。编号基准保留数字，勿将共同基准拆格。被测轴线的 M、L 见[实体要求](#核对包容要求和实体要求)。特殊公差带或修饰符未经确认时交给 `ai_review` |
| `finish` | 已确认的单段外圆用 `face` 面键和 `ra`，可加 `process.ra_rule`，优先直标在量径视图的外侧母线上。复杂工艺及其他边用 `view`、`edge`、`xy`、`ra`。必要时加 `pick`、`angle`、`style` 和已确认的 `process`。同一处不要再用自动 Ra 分配 |
| `requirements` | `view`、`text`、`xy`。只写确认的技术要求 |

核对 `solid_sizes` 中各层关联及读回结果。每个实体孔只选一次。同组重复孔仍须按工艺成组，避免逐孔重复引出。螺纹、交叉油道、局部破孔或未确认加工内容的表面不能按光孔指定。

只有文字、未指定实体时，程序保留本件决定并标明待审，不把候选基准或任意数值写成用户的答案。遇到新装夹方式，重新匹配实际接触面并更新相应规则。
