# 工序输入与模型核对

这些是助手使用的输入约定。已有工艺卡、模型和检验依据由助手整理成仓库以外的 UTF-8 JSON。数值单位为 mm，区间按 `[下限, 上限]` 排列，单值可用相同上下限。以下虚构数据仅说明格式，不能充当生产参数。

## 从成品准备粗加图

```bat
process.cmd rough current.SLDPRT
process.cmd rough current.SLDPRT --finished current.SLDDRW
```

已说明整批为粗加工时，无须逐件重述目的。先用本件单实体三维和现有工艺卡核对上序来料、本序完成状态、下序定位夹持及检验要求。范围、起算面和验收依据已明确时，补充各面余量及例外即可。区分直径与单边、两端合计与各端分配。第二种用法仅限本次明确给出的成品设计图，不搜索同图号旧图或旧工序答案。当前工艺卡、上序来料和样例作为独立依据。受限 PDF 只在获准阅读器内看图，不作为上述命令的输入。

- 在专用会话中只读打开，核对资料内容、配置和每页引用。模型几何按 mm 记录，质量按 kg。核对实体体积和两种原生质量读数，默认单位密度、单位不明或结果冲突时保留 `mass_unknown`，不从材料名猜密度。称重口径和图签重量另行确认。
- `report_path` 指向本地详单。模型包含轴向包围范围、平面站位与同轴圆柱壁。等截面还要核两端轮廓、净面积和体积。圆柱包含外圆、孔和局部圆弧，轴线数不能用作孔数。不同轴段分别判断，外形范围不能直接作毛坯尺寸。
- 逐页记录原生尺寸和显示，标出覆盖、悬空、未量取和空白显示。长度 `model_mm` 仅用于明确的线性、直径等普通尺寸。其余数据保留原生 SI 值，孔标注、角度和复合尺寸须按类型复核。`requirements` 仅按关键词提示需回看的位置，完整技术要求、藏显、工序适用性和实际指向仍应在原图核对。
- 状态固定为 `review_only`，不修改模型和图样。区分粗车、粗铣、下料与后序加工，列出现在做、留量做、后序做和留原皮的表面。核实起算面、单边或直径余量、总厚与各端分配、定位及检验、精度与表面要求。给出有依据的拟定尺寸，集中确认缺项，禁止将显示覆盖值当作测量或工序批准。

## 从名义轮廓检查余量

`process.cmd allowance PLAN.json` 适合对照两道工序已知的轴向截面。下面给出一个假想套筒，尺寸取自各自左端面。每段依次列轴向终点、起点直径、终点直径，起点坐标接续上一段。端面处允许跳径。内外壁应各自连续覆盖全长，实心阶段省略 `inner`。先核轴线平行和方向，保留端面移动及径向偏心。

```json
{
  "kind":"turning", "units":"mm", "left_mm":[0.6,1.2], "max_offset_mm":0,
  "rough":{"outer":[[9,52,52],[28,42,42],[34,42,30]], "inner":[[34,12,12]]},
  "finish":{"outer":[[7,48,48],[25,38,38],[32,38,24]], "inner":[[32,16,16]]}
}
```

- `left_mm` 给成品左端在粗件坐标中的区间，已知位置时两个数相等。右端余量由总长差减左端量取得，两个极值相关。两端差为负时单列。主轴径向偏心上界用 `max_offset_mm`，只有确知同轴的名义对照才填 0。
- 程序在两组直线或锥线段的共同轴向范围核对径向差。外圆取粗件减成品，内孔反向，半径差再计偏心。极值包括端面分配区间内部的转折处。相邻台肩若只在同一端点相接，不据此比较整段余量。台肩次序、方向与重合的径向区段另核。对应不明看 `unmatched_shoulders`，最小值等于零看 `zero_minimum`。
- 平行锥线的法向间距 `normal_lines_mm` 为母线延伸后的结果。同轴时再求 `normal_foot_finish_z_mm`，只列所有给定端面分配下垂足都在有限粗锥段内的成品轴向区间。空值说明没有这样的正长度区间。端部、相邻台阶、退刀和圆角余量需单独核实。
- 属于名义轮廓对照，不识别未输入的孔槽或曲面，不代替实体比对、制造极限或夹持核算。各面公差引起的变化单独核算。零留量可对应保留面，后续还需切削的表面不能按零留量通过。

等厚板用 `process.cmd allowance PLAN.json --source ROUGH.json`。详单取自 `rough` 返回的 `report_path`。在方案中写 `"kind":"plate"`、`"units":"mm"`、`"axis":"Z"`（按实物选择厚度方向）、`"outline":"keep"`、`"rough_thickness_mm":8`。将详单 `model` 内的 `model_digest`、`config`、`geometry_signature` 三个字段复制到方案的 `source` 对象。本例厚度仅作示意。

- 保留外形用 `"outline":"keep"`。直边严格凸的等厚板还可按侧壁逐面给余量。在对应的 `model.prismatic_sections` 中查看 `straight_outline.axes` 和 `walls`。按平面内两坐标轴的顺序核对每条边的端点 `ends_mm`、外法向 `normal` 和侧壁 `key`。用 `"outline":{"normal_stock_mm":{"侧壁甲的key":0.25,"侧壁乙的key":1.75,"侧壁丙的key":0}}` 的形式逐一填全实际键值。数值是该面向外平移的名义距离，留零也要写明，不能填两面总量或坐标轴上的截距差。旧详单缺侧壁时需重新采集。
- 逐面结果从成品截面坐标按第一轴再按第二轴最小的顶点起，沿平面内逆时针方向列出侧壁。`rough_start_mm` 中每个坐标各给一个计算包围区间，末边接首边。`plane_widths` 只列在所给坐标中严格平行的相对面。第一面留 0.25、第二面留 1.75 时，两平面间距增大 2，中面朝第二面移 0.75，`shift_toward_first_mm` 为 −0.75。间距按延伸面计算，仍需核对量具实际接触。
- 先看 `limited_normal_coverage`。从成品边沿法向到有限粗边，全段可达时 `normal_coverage` 为 `full`。仅部分可达时为 `partial`，`normal_foot_finish_mm` 从 `finish_start_mm` 沿本边起量并向内取整。没有正长度的共同投影时为 `no_span`，计算精度不足以确定时为 `unresolved`。这些边端部的余量另核。长度和面积的上下界只反映数值计算精度，不能当作工序公差。截面净面积、体积和质量均为名义估算。
- 逐面平移要求原外环无共线拆段和圆弧，所有侧壁平移后仍有正长度。凹口、消失的短边、重新切角和非贯穿侧壁需另给粗件依据。不能据此确认实际来料包得住拟定粗件。
- `openings` 必填。所有整圆孔保持不变用 `"keep_all"`，全部后做用 `"defer_all"`。单独处理时按该截面每个 `round_openings` 成员的 `key` 建对象，逐孔指定 `"keep"`、`"defer"` 或 `{"rough_diameter_mm":5,"max_offset_mm":0.05}`。预孔必须能保证单边有余量。开口槽和缺口随原外轮廓，不能按圆孔删除。
- 负向端面留量区间用可选 `minus_mm`，正向从厚度差反算。缺省时保留全部可能分配，不自动平分。只有原生质量经核对才按本件材料、本序截面和拟用厚度估算理论质量，图签口径另核。方案核对保留原始提示和待确认状态。

### 外圆在 V 形块上定位后定高镗通孔

`process.cmd allowance PLAN.json` 的 `vee_bore` 核对一批工件能否共用同一镗孔高度。限完整圆柱外圆在对称 V 形块上定位，孔与外圆轴线平行，V 形块两侧理想接触，角平分线和理论顶点固定。各输入区间独立。支承位置、夹紧变形、形状误差、刀具倾斜和已有底孔的切净要求另核。

```json
{
  "kind":"vee_bore", "units":"mm", "included_deg":60,
  "outer_diameter_mm":[40,40.2], "bore_diameter_mm":[28,28.2],
  "min_wall_mm":5.6, "coaxial_diameter_mm":0.4,
  "lateral_mm":[-0.12,0.1], "height_error_mm":[-0.02,0.02],
  "height_step_mm":0.05, "height_mm":40.1
}
```

- 从 V 形块理论顶点沿角平分线向开口量高。夹角可写单值或区间。本序定位外径 D 同时决定外圆轴心高度 D/(2 sin(夹角/2)) 和可用半径。给孔径、最小壁厚、实际孔心相对角平分线的横向偏差 `lateral_mm`，以及实际高度减设定高度的偏差 `height_error_mm`。两项偏差均为有符号的单边距离。确认理想位置时显式填 [0,0]。
- 每个外径极限分别以最大孔径核算，允许轴偏为半径差减最小壁厚。另有同轴要求时，`coaxial_diameter_mm` 填相对本定位外圆的圆柱公差带直径，按一半约束合成轴偏。只有两轴平行并满足上述理想条件时才可这样换算。竖向可用距离等于允许轴偏的平方减去最大横偏的平方后开平方。轴偏是外圆半径的凸函数，壁厚是凹函数，须用同一外径核对支承与壁厚。
- 分别读 `wall_window` 和可选的 `coaxial_window`。交集 `common_window` 已扣除高度偏差。可选 `height_step_mm` 以顶点为零点，`grid_window` 只给交集内首末分度，此间也须按整格设置。本例交集 40.06 至 40.14，分度 0.05 只余 40.10。指定 `height_mm` 才检查该设定，各外径下的最大偏移及最小壁厚各用一对数包围计算值。未给设定时只求可用范围。
- `radial_budget` 表示即使竖向对准，留壁或同轴要求仍无法保证。`disjoint` 表示至少两项高度约束不相交。`no_grid_point` 表示没有可用整格。临界取整无法证实时标为 `boundary_review`。停下复核受限条件，不能擅改图纸公差。此项计算不替代装夹检查和本序模型的实测。

### 矩形料斜放后粗铣两个对角

`process.cmd allowance PLAN.json` 的 `corner` 用于两条垂直支承直线承托矩形料的截面计算。两角各切一道水平平面，翻面后仍沿首次放置时的方向说明尺寸。先延长两条实测直段求理论交点，槽底退刀圆弧、倒角和支承面的延长部分均不计入可搭接长度。

```json
{
  "kind":"corner", "units":"mm", "right_slope_deg":45,
  "coordinate_error_mm":0, "base_z_mm":[0,0],
  "left":{"land_mm":[[-4,14],[-15,25]], "length_mm":[60,60]},
  "right":{"land_mm":[[5,15],[20,30]], "length_mm":[40,40]},
  "cut_mm":{"top":[8,8.2], "opposite":[7.5,7.6]},
  "finish":{
    "across_mm":[52,52.1], "center_offset_mm":[0.1,0.2],
    "minimum_stock_mm":{"top":0.85, "opposite":1.7}
  },
  "mark_window_mm":[72.5,72.8]
}
```

- 截面内 X 向右、Z 向上。给出两侧各一段连续直线的两个端点 `[X,Z]`，次序不限。右侧向右上延伸，从水平向上量 `right_slope_deg`，左侧与它垂直。两方向均须与已知支承吻合。每个端点坐标的最大读数误差为 `coordinate_error_mm`，精确坐标填 0。角度按给定值固定，坐标读数误差不能代替夹具形状和角度公差。
- `length_mm` 各自表示工件沿该支承方向的边长。以夹具底面站位 `base_z_mm` 为零量高。示例交点高 10，斜放投影高度约 70.711。自初始上角去料 8 至 8.2，算得划线高度 `top_mark_mm` 约 72.511 至 72.711。可选 `mark_window_mm` 只作检查。相对另一角的切除量从该角另起算。切到相邻角时须改用完整截面。
- `across_mm` 为成品两平面的距离，`center_offset_mm` 为这对面的中面相对原矩形中心的有符号偏移，朝原上角为正。居中须有依据，显式给出 `[0,0]`。分别核对 `minimum_stock_mm`。总余量由对边差直接求得，同一偏移不会重复计入。划线或任意一面不满足要求时返回 `hold`。
- `flats_mm` 是新切面的截面长度，`support` 是首次摆放时实直段与工件边的几何搭接范围。不得据此推断装夹力、实际贴合、翻面后支承或其余各面的加工状态。读数不确定时，尺寸向外包围，可用搭接范围向内收取，显示位数不代表工艺精度。

## 翻面与重切同一面

从已有工艺卡摘出轴向工序尺寸时，可用 `process.cmd allowance PLAN.json` 的 `axial` 模式。适用于同一直线方向的平行面，在整个比较过程中保持面名、材料侧和先后顺序。换面后仍沿同一个坐标方向记录。已掌握完整圆料、工步和装夹时同时用 `review` 的 `bar` 分支核实实际几何。

```json
{
  "kind":"axial", "units":"mm", "origin":"left",
  "faces":[["left","-"],["right","+"]],
  "incoming":{"right":[20.9,21.1]},
  "setups":[
    {"id":"R", "datum":"left", "cuts":[
      {"face":"right","pass_id":"R1","size_mm":[20.66,20.72],"minimum_removal_mm":0.18},
      {"face":"right","pass_id":"R2","size_mm":[20.4,20.5],"minimum_removal_mm":0.16}
    ]},
    {"id":"F", "datum":"right", "cuts":[{"face":"left","size_mm":[20.12,20.18]}]},
    {"id":"G", "datum":"left", "cuts":[{"face":"right","size_mm":[19.98,20.02],"allowance_mm":[0.08,0.25]}]}
  ],
  "checks":[{"from":"left","to":"right","limits_mm":[19.98,20.02]}]
}
```

- `faces` 按初始坐标从小到大排列。正负号表示每个面从材料朝向外部的法向，内肩、外肩分开判定。`origin` 作为原始零点，`incoming` 是从此面测得的正距离范围。只知道部分来料时允许省略其余项，首刀去料无法算出的面留在 `unknown_stock`。若该刀明确要求了余量范围，缺少来料依据时暂停。
- 每次定位写出当时存在的 `datum`。各刀 `size_mm` 都是从该面量到新加工面的正距离。用 `allowance_mm` 约束该刀切除量的上下限。只规定最小切除量时单独用正值 `minimum_removal_mm`，不推定上限。两种写法只能选一种。重切已有面时最小切除量须严格为正。换基准或改为按刚加工的面起算时另列装夹。`checks` 保留成品要求及其起点。逐刀复核面序，旧基准消失后只留在历史计算中。
- 同次装夹在同一面走多刀时，按先后给这个面的每一刀不同的 `pass_id`。每次都以上一刀留下的面复算本刀切除量。上例 R1 的去量是 0.18 至 0.44，R2 为 0.16 至 0.32。最小切除量指本刀必须切掉的厚度。下一刀需要保留的厚度应在下一刀核对。公差带宽度由工序能力另定，不由最小切除量推出。
- 已知一次装夹的共同平移误差可加 `shift_mm`，给出沿坐标正向的有符号偏移区间。这一项在同次装夹内是同一个量。两次装夹即便数值相等，仍分别计算。已计入工序尺寸极限的误差不要重复加入。转角、接触变形等不能直接代入此项。
- 上例最后一道去料量为 0.10 至 0.20。某一刀允许整体调整工序尺寸时，可在该刀内加 `"adjust":{"range_mm":[-0.2,0.2],"increment_mm":0.01}`。调整量以原工序尺寸为零，保持公差带宽度，按步距反算同时满足已知各刀余量、面序和成品极限的可行范围。复核最接近原值的一档，只作建议，不写回工艺卡。原方案有问题仍返回 `hold`。缺失的毛坯、形位、装夹、能力和实测依据均须另核。

## 工序与工步

```json
{
  "units": "mm",
  "planes": {"base":"-Z", "top":"+Z", "side":"-X", "stop":"-Y", "pad":"+X"},
  "stock": {
    "base":{"kind":"plane"}, "side":{"kind":"plane"}, "stop":{"kind":"plane"},
    "pad":{"kind":"plane"}, "top":{"kind":"plane","from":"base","size":[15.9,16.1]}
  },
  "operations": [
    {
      "id":"OP10", "locate":["base","side","stop"], "clamp":["pad"], "inspect_from":["base"],
      "steps":[{"method":"face","feature":"top","from":"base","size":[14.98,15.02]}]
    },
    {
      "id":"OP20", "locate":["base","side","stop"], "clamp":["pad"], "inspect_from":["base","side"],
      "steps":[{"method":"drill","feature":"p","entry":"top","xy":[12,8],"diameter":[9.7,9.8],"end":"through"}]
    },
    {
      "id":"OP30", "locate":["base","side","stop"], "clamp":["pad"], "inspect_from":["base","p"],
      "reference_stages":[
        {"role":"locate","feature":"base","origin":"stock"},
        {"role":"entry","step":1,"feature":"top","origin":{"operation":"OP10","step":1}},
        {"role":"feature","step":1,"feature":"p","origin":{"operation":"OP20","step":1,"method":"drill"}},
        {"role":"inspect_from","feature":"p","origin":{"operation":"OP30","step":1,"method":"ream"}}
      ],
      "steps":[{"method":"ream","feature":"p","entry":"top","diameter":[10,10.02],"max_offset":0.02}]
    }
  ]
}
```

工序按数组顺序执行，每次重新装夹单列一项。编号唯一。定位与夹紧在进入本序前核实，检验起点在本序加工后核实。要素名由助手从本件建立，跨阶段指同一物理对象。失败工步不会提交部分结果。返回 `changes` 逐步保留加工结果，`control` 列出本序的加工对象与方法，`context_only` 列出其余对象。前序尺寸不会因本次工序而自动成为受控项。

### 同名面在各工步的状态

用 `reference_trace.uses` 查每个引用点之前最近一次直接加工该要素的工序、工步和方法。确认工艺卡对来源有要求时，在相应工序的 `reference_stages` 逐项列出。程序只检查已声明的条件，不会根据工序编号大小猜先后。`specified` 为假时只列来源。

- `origin` 填 `"stock"` 表示本条路线的初始来料，可能是上道工艺已加工的状态。也可给实际 `operation`、从 1 起算的 `step`，另可加 `method`。同名面重切后，仍要求重切前的表面会暂停。已有来料面不能满足后续才车出的轴肩状态。
- `locate`、`clamp` 看装夹之前，`inspect_from` 看本序全部加工以后。这三种用途不写外层 `step`。引用具体工步时，外层 `step` 标出使用该面的是哪一刀，内层 `origin.step` 标出形成该面的是哪一刀。上例铰前的 p 来自钻孔，铰后检验的 p 来自铰孔。
- 单刀的 `feature` 引用加工前已有的要素。新钻孔之前没有同名孔可供引用。该刀其余用途按原字段名选 `from`、`entry`、`exit`、`source`、`shaft`、`bore`、`intersects`、`retain` 或指向实体端面的 `end`。分段车削产生新轴肩，切槽两边留下的原圆柱面沿用切槽前的来源。
- 适用于以独立要素命名的平面、轴孔、键槽、台阶板、锥孔、交叉孔、阶梯轴及其轴端铣扁。环件、叉形件、板带和角材的局部接触标签需另核。来源只追踪工艺计划中直接作用于该名字的工步。复合孔各层、槽旁实际剩余支承、相邻面截短、夹紧、工序精度与实物接触仍须分别确认。

| 工步方法 | 除 `feature`、`method` 外的输入 |
|---|---|
| `face` | 现有外端面向内加工，`from` 是另一个平面，`size` 是间距区间。按原来同一对面计算去料量，即使翻面后两个面交换顺序。可选 `allowance` 限制端面去料量，间距没有直接依据时先另算尺寸链 |
| `drill` | 新孔的 `entry`、`diameter` 和 `end`。通孔用 `through`，盲孔用 `blind` 并给出圆柱段 `depth`，锥底须给钻尖顶角区间 `point_angle`（度）。核对实物或圆周孔还需孔心 `xy` |
| `ream`、`bore`、`grind_id` | 同侧全长改径，给 `entry`、`diameter`、`max_offset`。仅镗孔支持在计划中给出纠偏后的 `xy`。铰孔不能凭直径达标认定位置合格 |
| `taper_bore` | 贯通内锥，分别给大端 `entry`、小端 `exit`、两端直径 `large_diameter` 与 `small_diameter`、角度 `angle` 和 `max_offset` |
| `turn`、`grind_od` | 外圆全长减径，给 `diameter`、`max_offset`。来料外圆用 `kind: shaft`、直径区间 `diameter`、轴线 `axis` 与中心 `xy` |
| `tap` | 已有底孔，单独给 `entry`、规格 `size`、`end`。只有 `partial` 给有效牙深 `depth`。可用 `tap_travel` 查切削刀端行程，`tap_diameters` 查攻前底孔和攻后小径。不从规格估算或批准底孔直径 |
| `counterbore` | 已有底孔，给 `entry`、`diameter`、`depth`。背面控肩高见下节。与螺纹相交需另核实 |
| `coat` | 在单个完整外圆或单层直通内孔上均匀涂覆，给单侧径向厚度 `thickness`，可另给涂后 `diameter` 要求 |
| `keyseat` 孔内槽 | 新槽的 `bore` 为已有通孔名，`direction` 为径向如 `+Y`，`width` 为槽宽，`across_bore` 从槽底量至对侧孔壁。后续改径时重算跨孔尺寸 |
| `keyseat` 轴上槽 | 给已有外圆名 `shaft`、径向 `direction`、槽宽 `width`，另选 `depth` 或 `across_shaft` |

`max_offset` 是两个阶段轴线间的最大径向偏移，必须明确给出。零值需有同轴依据。孔的最小单边余量取新孔下限减原孔上限的一半，再扣除偏移。外圆反向计算。可用 `allowance` 明确本序允许的单边余量区间。来料直孔用 `kind: hole` 和与钻孔相同的几何字段。

对直套和简单板，`stage` 在 `geometry.actual` 记录改径的实测轴心差、径向偏移和单边去料区间，平面则记录端面去料。几何配对容差不能放宽 `max_offset`。单独的直通孔镗削工步可显式给出新的 `xy`，程序按同名孔的前后实测轴线一一核实，确认偏移正向、实测合成偏移和全周余量。未能辨认移动或有多解时暂停。不带工序路线的 `compare` 不会自行推定纠偏。

当连续多次改径只有前后两份模型时，`endpoints_only` 只证明起止两端的合计变化。新钻后立即改径时，`no_intermediate_scan` 表示缺少底孔实测证据。中间工步的余量仍为计划值，不能视作逐步实测。

带键槽的孔在镗孔、铰孔或内圆磨削时，可在改径工步给 `"slot_target":{"feature":"keyway","across_bore":[24.1,24.3]}`。`feature` 必须对应本孔的原键槽。按插槽时的直径和本步结束时的直径计算对侧孔壁变化，叠加历次可能的径向偏移。`slot_check` 同时给出原插槽尺寸的允许区间、指定值和本步后的跨度。中间改径的直径公差在合并时抵消。自动检查假定槽侧壁和槽底未被重切，热处理变形及其他独立误差另计。仅凭改径不能由实体判定是磨削、铰削还是镗削，工步方法由路线给出。

已用 `planes`、`from` 和 `size` 明确相对的平面时，每次去料后都检查盲底孔、局部牙深、独立控深的沉孔深度上限是否小于本序壁厚下限。逐件量厚补偿的沉孔按同一厚度下的最小肩高核验。没有可靠的壁厚时标出 `wall_unknown`。若盲孔另有最小剩余壁厚要求，可在该层指定正数 `min_web`（mm），此时缺少壁厚依据会暂停。

### 从背面控制沉孔台肩高度

直通底孔上一次加工一层平底圆柱沉孔。用 `entry` 指明进刀端，用 `from` 指明相对的背面，`back_height` 从背面量到台肩。工艺卡给出的厚度 T 须是本刀加工时两端面之间的实际范围。肩高 C、入口深度 H 满足 C = T − H。只有从入口控深的常规沉孔仍可单给 `depth`，不推定肩高要求。

```json
{
  "units":"mm", "planes":{"front":"+Z","rear":"-Z","side":"-X","jaw":"+X"},
  "stock":{
    "rear":{"kind":"plane"}, "front":{"kind":"plane","from":"rear","size":[18.94,19.26]},
    "side":{"kind":"plane"}, "jaw":{"kind":"plane"},
    "H":{"kind":"hole","entry":"front","end":"through","diameter":[7,7.05],"xy":[16,13]}
  },
  "operations":[{
    "id":"seat", "locate":["rear","side"], "clamp":["jaw"], "inspect_from":["rear"],
    "steps":[{
      "method":"counterbore", "feature":"H", "entry":"front", "diameter":[13,13.05],
      "from":"rear", "back_height":[10,10.1],
      "compensation":{"setting":10.05,"reading_error":[-0.01,0.02],"depth_error":[-0.015,0.015]}
    }],
    "chains":{"land":{"terms":[["t",1],["h",-1]],"target":[10,10.1],
      "bind":{"t":["incoming","front","size"],"h":["outgoing","H","counterbore_depth"]}}}
  }]
}
```

- 统一入口控深时给出正的 `depth` 区间，省略 `compensation`。要保证整批肩高，入口实际切深下限至少为最大厚度减肩高上限，上限至多为最小厚度减肩高下限。`fixed_depth_window` 为空表示统一控深无法保证。下界为零时零切深仍不可取。
- 工艺明确采用逐件量厚补偿时给出 `compensation`，省略 `depth`。指令深度等于本件厚度读数减肩高设定值 `setting`。`reading_error` 是读数减实际厚度，`depth_error` 是实际切深减指令深度。用有符号的独立极限，已知无误差才填 [0,0]。实际肩高等于设定值减这两项偏差。示例的肩高为 10.015～10.075，切深可分布在 8.865～9.245，不能将该切深范围直接下发作统一控深。
- `chains` 可引用 `counterbore_back_height`。同一厚度对同一组相对平面只计一次。`stage` 对照本件两端面和台肩实际位置，核验入口切深和背面肩高。重切两端面须重核。选定的侧视图还需读回同一孔的沉孔终止圆边与底孔出口，按同一台肩接续核对投影高度。缺边、错层或遮挡时复核视图。输入的偏差范围须有本工艺的测量依据，模型尺寸不能证明实际补偿已执行。

### 长方体整面周铣

```json
{
  "units":"mm",
  "planes":{"base":"-Z","top":"+Z","stop":"-X","jaw":"+Y"},
  "stock":{"base":{"kind":"plane"},"stop":{"kind":"plane"},"jaw":{"kind":"plane"},
           "top":{"kind":"plane","from":"base","size":[29.99,30.01]}},
  "operations":[{
    "id":"M","locate":["base","stop"],"clamp":["jaw"],"inspect_from":["base"],
    "steps":[{"method":"face","feature":"top","from":"base","size":[27.98,28.02]}],
    "setup_view":{"front":"-Y","up":"+Z"},"highlight":"red_thick",
    "slab":{
      "feed":"+X","cutter_diameter":[63.98,64.02],"cutter_width":[59.98,60.02],
      "max_center_offset":0.2,"obstacles":{"stop":[16,17],"jaw":[24,25]},
      "min_gap":2,"overtravel":"equal_entry","table_feed":[480,480]
    }
  }]
}
```

- `slab` 用于圆柱周铣刀一刀覆盖无孔、无槽长方体的一个完整平面。只允许一个 `face` 工步。把实际工件进给方向记作 `feed`，沿工件坐标轴，与铣面平行。外径和刀宽使用实际极限。`max_center_offset` 是横向对中误差的绝对上限。
- 所有高度从铣面正对的支承面量起。`obstacles` 逐项列出可能进入扫掠区的装夹件最高点范围，包括除支承面外的定位、夹紧件和其他障碍。按铣后高度下限减去障碍上限，须严格为正且达到 `min_gap`。例中压爪处最小间隙为 2.98 mm。未覆盖刀轴、刀柄、夹具刚度和机床行程，需另行检查。
- `stage` 复核两次模型的六面法向、范围、面积和保留边界。按实际进给方向重算横向宽度，扣去对中偏差后两侧都须覆盖。切深 a 不大于刀具半径时，几何切入距离为 √[a(D−a)]，D 为刀径。首尾坐标表示工件上沿进给正向排列的两个端面站位。
- `to_far_tangent` 表示从开始切入到远端相切的长度。超越量 `overtravel` 可给独立上下限，明确与切入等长时用 `equal_entry`。给出超越量才记录 `total_travel`。另给工作台进给速度 `table_feed`（mm/min）后，按恒速估计 `feed_seconds`，不包括准备、空回和加减速时间。
- `views` 从能看清厚度及进给全长的视图读回铣面、支承面及对应的两条真实模型边。检查图上板厚、长度和进给两端，记录在 `milled_section`。选择 `red_thick` 时仅突出铣面正视图四条外边和纵向图近侧上缘，底面仍保持原样。未指定颜色也要校核。换向后重新辨认近侧。

### 逐面核对表面结构

在普通孔、外圆、端面及下文阶梯轴工序中，可加 `surface_texture`。每个键只指一个在本序形成的面。下文车削示例给出 `j1` 的要求。在同一项内可选加 `copy`，另录工序卡或已有标注中的指向及内容。例如

```text
"copy": {
  "feature":"j1",
  "indication":{"standard":"GB/T 131-2006","removal":"required",
                "upper":["Ramax",1.25],"lower":["Ra",0.2]}
}
```

- `basis` 写清适用于该工序和表面的依据。`requirement` 与 `copy.indication` 各自写明版次、去料要求和至少一个极限，独立读图后录入。禁止由工序名称推测图样要求。只核对明确指定 GB/T 131-2006 的单面简单标注。其他版本、附带特殊滤波或评定长度、复合孔和跨槽要求另核。
- `removal` 分 `required`、`prohibited` 和 `unspecified`。分清基本符号内的小圆和封闭轮廓各面共用的圆。前者表示禁止去料，后者限定作用范围。涂层外表面、涂前基体和磨后表面分别对应各自形成工序。若本序切削与禁止去料冲突，或把涂覆当成本序去料，保留待核。
- `upper` 与 `lower` 各为 [原代号, 极限值]，单位 **μm**。同一参数支持 `Ra`、`Rz` 及各自的 `max` 后缀。这里逐行识别 16% 规则与最大规则，不把一行的后缀补到另一行。未写的另一端不补零。转录至相邻面、变动极限、去料要求或规则都会暂缓。
- `stage` 和 `sequence` 在 `model_geometry` 回显本序已匹配的端面、轴肩或圆柱壁。孔壁不包含孔底，轴肩与轴颈分开。下一工序重新指定。`copy_checked` 只表示两份录入数据已核对。模型几何不能证明粗糙度，程序没有创建或验证原生标注，也未作测量验收。

### 已有端面测量记录

在加工外端面的工序中可选填 `surface_measurements`，每条记录有独立名称。以下为两种格式的演算数据，坐标和高度为 mm。每条测线、每组面测点单独计算。

```text
"surface_measurements": {
  "L1": {
    "method":"level","feature":"top","start":[10,20],"travel":"+X",
    "pitch":20,"mm_per_m":0.05,"sense":"rise","forward":[2,-2,3,-1],
    "return_pass":{"same_orientation":true,"readings":[-1,3,-2,2],
                   "max_difference_div":0.25}
  },
  "M1": {
    "method":"heights","feature":"top","basis":"distance","datum":"bottom",
    "points":[[10,10,32.001],[90,10,32.003],[10,60,31.999],[90,60,32.005]],
    "basic_height":32,"three_points":[0,1,2],"diagonals":[0,3,1,2],
    "limits":{"parallel_span":0.008}
  }
}
```

- `feature` 对应本序 `face` 加工面。面内两个坐标按模型 X、Y、Z 删除法向轴后的顺序填写。测点编号从 0 起。模型核对时逐一检查完整矩形面、测点范围和所用基准面。坐标须已换算到该模型坐标系。
- `level` 按去程从 `start` 出发，沿 `travel` 每段走一个桥板跨距 `pitch`。每格分度值 `mm_per_m` 以 mm/m 给出。沿去程方向，读数增大对应上升用 `rise`，下降用 `fall`。有仪器零点时用 `zero` 给格数。至少两段，N 段得到 N+1 个累计高度。
- 回测保持朝向。按采集时间填写 `return_pass.readings`，按实际测段逆序配对求平均。可给往返差限值 `max_difference_div`，单位为格。按实测高度计算两端点连线的极差 `endpoint_span`，另求允许调整斜率时的 `minimum_span`。
- `heights` 的 `points` 每行依次为两个面内坐标和读数，测点至少四个且不能共线。以相对端面为基准、沿加工面外法向测得的高度用 `basis: "distance"`。相对表读数用 `basis: "indicator"`，允许正负值。需保证所有点的仪器方向及零点一致。
- `minimum_span` 沿给定测量方向计算离散点最小包容宽度。`minimum_zone` 给出斜率、上下截距及决定两侧位置的测点编号。两侧支承点按所列权重加权后，在测量方向的投影重合。可另用 `three_points` 指定三个不共线基准点，或用 `diagonals` 依次指定同一矩形两条对角线的端点，分别得到 `three_point_span` 和 `diagonal_span`。
- 给出 `datum` 时，该面应在 `inspect_from` 中，方向与加工面相反。按该基准得到的读数极差为 `parallel_span`。绝对高度必须给出基准，另指定理论高度 `basic_height` 才计算 `centered_span`，等于相对理论高度的最大绝对偏差的两倍。例中分别为 0.006 和 0.010 mm。仅按 `limits` 中明确给出的对应上限逐项复核。
- 程序不从理想 CAD 面生成实物读数。测量点的投影宽度只适用于所给方向和测点，不能代替全表面或空间轴线的检验。测量装置、支承、滤波、采样覆盖和不确定度需按实际检验方案另核。`inspection_verified` 保持为 `false`。

### 棒料切断与末件夹持

同一根棒料重复下料，装夹以同一夹爪前端为起点，每件开始时再次伸出到规定范围。适用这种安排时，用 `process.cmd parting stock.json` 单独核对。以下为虚构条件。

```json
{
  "units":"mm", "lengths":{"card":[182.5,183],"issue":[182.5,183]},
  "pieces":4, "initial_trim":[1,1.5], "cut_length":[38.9,39.1],
  "face_loss":[0.1,0.2], "kerf":[1.95,2.05], "projection":[46,46.5],
  "min_grip":10, "clearance":4.5
}
```

- `lengths` 按出处分别给出同一根料、同一状态的起始长度。不同来源的记录不一致时逐份计算，暂缓采用。若其中一项是修面后的实测值，须先核对所指状态。一次性去量 `initial_trim` 在第一件之前只扣一次。若长度已扣除它，可省略此项。
- `cut_length` 是切下来的单件长度，含留给后序修端的材料。`face_loss` 是每件切断前修端已去掉的长度。`kerf` 是实际切断损耗，两者和切下长度之和为单件耗料 `pitch`。若切槽与切断共用同一区域，按实际总损耗计一次，不直接把槽宽当成刀宽。
- `projection` 是每件修端前从夹爪前端到自由端的外伸。外伸减单件耗料所得 `jaw_gap` 须满足规定的切断区后侧间隙 `clearance`。末件**切下之前**的余料只扣前面各件。该余料减外伸，才是夹爪前端后方可用的料长 `behind_jaws`，应不小于已核实的 `min_grip`。切完余料 `remnant` 还包括夹爪前方剩下的部分。
- 本例每件消耗 40.95 至 41.35 mm。第 4 件开始时棒料最短 56.95 mm，夹爪前端后方最短 10.45 mm。各项长度均按极限核对。`guaranteed_count` 只表示这些轴向条件下可保证的件数。`capacity_upper_bound` 是宽松上界。缺少切断损耗、每件修端去量、最小夹持长度或后侧间隙时，列出缺项并暂缓，不能把缺项作零用来判通过。
- 若下料后才开始核对各件的后续工序，在 `stock` 中对应的 `bar` 对象加 `parting`，内容同上但去掉 `units` 和 `cut_length`，沿用该圆料的 `length` 作为切下长度。切下前仍连着的棒料不在单件模型中。单件后续装夹段另用 `grip` 复核。分次推料、末件换夹或夹具接触不连续等情形须另查实际装夹。程序不据轴向长度判定夹持力或安全性。

### 直肩阶梯轴与通孔轴套

`bar` 分支处理沿 X、Y 或 Z 的单根圆料，允许同轴圆柱、垂直端面、直肩、矩形外圆槽和已指定的等边外倒角。下面示例以实心棒料开始。轴向位置按坐标递增排列，`xy` 依 XYZ 顺序去掉轴向坐标。`ends` 给低端和高端的名称，此路线不再填 `planes`。该例中 `s` 的夹紧区须在保留段。可用 `grip` 明确轴向接触范围，夹紧力、刚度、刀具和夹爪干涉仍需另核。

```json
{
  "units":"mm",
  "stock":{"s":{"kind":"bar","axis":"Z","xy":[0,0],"ends":["A","E"],
                "length":[69.88,70.12],"diameter":[21.98,22.02]}},
  "operations":[{
    "id":"T","locate":["A"],"clamp":["s"],"inspect_from":["E"],
    "surface_texture":{"j1":{
      "basis":"工序示例 T 的轴颈 j1",
      "requirement":{"standard":"GB/T 131-2006","removal":"required",
                     "upper":["Ramax",1.25],"lower":["Ra",0.2]}
    }},
    "setup_view":{"front":"-Y","up":"-X"},"shaft_view":"E","highlight":"red_thick",
    "steps":[
      {"method":"turn_step","feature":"j2","source":"s","end":"E","shoulder":"D",
       "from":"E","size":[13.97,14.03],"diameter":[11.98,12.02],"max_offset":0.01},
      {"method":"turn_step","feature":"j1","source":"s","end":"D","shoulder":"C",
       "from":"E","size":[32.95,33.05],"diameter":[15.97,16.03],"max_offset":0}
    ],
    "distances":[{"from":"C","to":"D","target":[18.92,19.08]}]
  }]
}
```

若已知外夹条件，在该工序对象内另加 `"grip":{"feature":"s","from":"A","offset":[1,1.2],"width":[10,10.2],"keepout":[0.8,1.5]}`。数值只用于说明输入。

- `feature` 须列在 `clamp` 且属于本序来料外圆。`from` 是该段一个保留端面或轴肩，沿该段指向另一端。`offset`、`width` 分别给出从起点到接触带近端的距离范围、接触带宽度范围。`keepout` 两个数分别为近端和远端预留的距离，次序随起点，数值大小不限。依据实际夹具和有效直段确定，不能把倒角或圆角算入有效接触。
- `fixture.grip.checks` 的第 0 步对应装夹来料，以后每步按当时的另一端重算直段长度。车出新肩后，沿用原名的剩余轴段可能变短。若起点被切去，或最大偏距加最大宽度和远端预留距离超过任一步的最短轴段，该序暂缓。`offset_window` 给出各步都容得下最宽接触带的起点距离范围。缺少 `grip` 时不推断夹持长度。
- `stage` 与 `sequence` 用本序前后模型复算，工步间位置按各工步实际形成的端面还原。`contact_envelope` 依起点到远端排序，沿负轴时坐标递减。`minimum_remaining` 是按模型尺寸计算的各步最小远端间隙，`guaranteed` 还计入尺寸极限。纵向投影用两端的实际圆边核对接触区在轴线上的范围。该范围只存入核对记录，图面不添加假想夹爪或标注。

- `turn_step` 从 `source` 当前的 `end` 那一端切出一个新轴段和新轴肩，余段沿用原名。`from` 指定实际量取 `size` 的起点，可以跨段。第二步从 D 一侧切入，仍从 E 量到 C。C 与 D 之间的极限为 18.92 至 19.08 mm，整根棒料的长度误差抵消。
- `turn`、`grind_od` 只改变指定段的外径，给出 `diameter` 与径向偏移上限 `max_offset`。可用 `allowance` 约束单边余量。`face`、`grind_face` 改动端面或台肩。按磨后或车后尺寸控制时给 `from` 和 `size`，按本次去量控制时只给 `removal`。两种方式都可用 `allowance` 额外核对允许的轴向去料范围。旧基准已被切掉时保留它对既有尺寸的影响。同一工序先用作起点又被切掉的面，需提供中间状态分开复核。
- 例如先从 A 加工到 B，再翻面以其他表面定位，按去量磨 B 面。若 B 原来在 A 的正向、材料在 B 的负向，且磨前两面间距为 12.48 至 12.52 mm，工步 `{"method":"grind_face","feature":"B","removal":[0.08,0.12]}` 使磨后间距变为 12.36 至 12.44 mm。若 A 也重切，须按实际先后重建尺寸链。工步结束再用 `distances` 核实成品要求。去量和成品尺寸分开检查，成品合格也可能去量超限。
- `sequence` 的 `axial_history` 保留各组成环的实测来源。键 `stock` 为初始长度，`2.1` 表示第二道工序的第一个工步。状态 0 为来料。起算面刚在本序形成时引用本序读回。对同一表面的去量控制引用相邻两次读回。按这些实测量及有符号系数逐项复算余量和指定跨度，核对独立模型坐标与极限。图上 `axial_stock` 只绑定新面的投影，旧面仅留在来料记录中。
- `distances` 校核任意两个现存面间的距离，可给 `target`。各轴段不得消失，台肩不得翻向或因轴偏而局部消失。未声明切削的轴径和面位置必须保持不变。裸模型对比仍会暂缓判定阶梯结构，需用 `stage` 对照完整路线检查两序各轴段、相邻圆柱、面法向、材料侧及圆环面积。
- `stage` 和 `sequence` 的 `axial_paths` 保留每项的测量起点 `origin` 和终点 `to`。`cut` 来自本序直接加工的轴向尺寸，`check_only` 只核实指定间距。各端的位置分为本序形成、重新加工和沿用。按同一对面重复核验时，`same_span_as` 指向本序第一条对应的记录，序号从 1 开始。即使方向相反也保留各自的起点和目标约束，不新增第二个控制尺寸。不同面间的同值尺寸各自独立。
- `size` 为正，`model_delta` 取终点轴向坐标减起点坐标。复开记录另给出同一纵向视图中的两端投影、图纸轴向 `paper_axis` 和带符号的图上跨度 `paper_delta_mm`，向右和向上为正。翻转工件或旋转视图后按该视图实际方向及比例重新核对。上例从 E 到 D 在模型坐标上为负，若把图上方改为 +X，图上跨度转为正，实物起点仍在 E。
- `shaft_view` 指定可看清本序特征的真实轴端。纵向图追查每个实际端圆及其纸上跨度。被同一轴肩较大圆边遮住的小圆边，需在实体上单独查验。`red_thick` 仅在选用时突出端视图可见的本序圆边、纵向图上本序圆柱的两条原生轮廓及整圆端面的投影。轴肩只在端视图强调。重新选取和复开时核对视图、圆柱面、三维端点、外径和投影位置。观察端被挡住或本序含倒角加工时不启用此突出方式。圆角、异形退刀槽、其他锥面或额外孔口需另核。

来料已有一个名义同轴、无台阶的圆柱通孔时，在上例 `stock.s` 中补入 `"bore":{"feature":"pilot","diameter":[7.99,8.01],"min_wall":1.97}`。孔名与端面、轴肩和外圆名分开。用最小外径减最大孔径，除以二，再扣除从来料到该轴段所有改径可能累积的偏心。上例最小段 j2 的保证壁厚为 (11.98−8.01)/2−0.01 = 1.975 mm。若工艺要求 1.98 mm，应暂缓。省略 `min_wall` 仍须保证正壁厚。

- 来料孔轴线对毛坯外圆轴线的最大偏移可在 `bore` 内填 `"max_offset":0.005`，或填等效同轴圆柱公差带直径 `"coaxial_diameter":0.01`，只选一项。后者折半后进入计算。两项都省略时，`stock_axis.source` 为 `assumed_coaxial`，即假定来料理想同轴。实物偏心未知时须核对来料依据。工步的 `max_offset` 仍指相对上一步的径向偏移，不要重填累计值。该例 j2 含来料和外圆改径后，偏移上限合计 0.015，最薄壁 1.970。来料偏移增至 0.006 即不足。
- `review` 在孔的 `wall_transfer` 下逐轴段输出结果，单位 mm。限内外圆为轴线平行的理想圆柱，直径与偏心可独立取界。令 t 为半径差，e 为累计偏心上限。直段最薄壁保证值 `least_straight_wall` 是 t 最小值减 e。`least_wall` 还考虑倒角和局部铣扁，在各处取最薄值。指定正的 `min_wall` 时再给出能保证它的总偏移上限 `max_offset_for_min_wall`。
- 反过来，只靠完整直段全圆周的最薄壁证明偏心不超过 e，一个充分条件是最薄壁至少达到 t 最大值减 e，见 `min_straight_wall_to_imply_offset`。此例为 (12.02−7.99)/2−0.015 = 2.000。低于该值时还需结合实测直径和轴线复核。此条件不用于单点、倒角、铣扁处、锥度或轴线倾斜，也不替代形位公差检验。模型仍按名义同轴结构核对。
- **本序沿用原孔**。工序可以车短原孔，孔径和轴心须保持。每道都核对单一完整内圆、两端圆环面积和实际跨度，复算每段最薄壁厚。当前轴类模型核对限共轴结构，分段孔、盲孔、中心孔、孔向导或另有孔口记录的结构留待复核。
- 端视图沿 `shaft_view` 观察，未指定时选择常规正投影可见的一端。`sight` 只表示观察方向。原孔留在 `context_only`，不能推断成钻孔工步。纵向图的 `retained_bore` 将两条原生轮廓与端视孔口、背面圆边追溯到同一孔壁，核对孔长、孔径和两端位置。空心端面只在端视图强调本序外缘，避免在纵向图跨空腔画整条粗线。

#### 直壁矩形外圆槽

`turn_groove` 在同一段轴上保留两侧原外圆，形成槽底及两道环形侧壁。需要从已知的 `from` 端面或轴肩量到较近的槽壁 `near`，再从近壁量槽宽到 `far`。起算面可在这段外圆以外。仅给槽宽和槽间距时，整组轴向位置仍可能不定，须补定位依据。刀位坐标要结合刀宽、对刀刃和方向核实，不直接当作槽壁。

例如轴段 `neck` 从 S 到 R。以下工步从 R 起量，原名留在 S 侧，R 侧保留的同径直段另名 `tip`。例中距离和公差仅用来演示输入。

```text
{"method":"turn_groove","feature":"g1","source":"neck","retain":"S","land":"tip",
 "from":"R","near":"A","far":"B","size":[5.98,6.02],"width":[3.95,4.05],
 "diameter":[15.95,16.05],"max_offset":0}
```

- `feature` 是槽底外圆，`diameter` 是底径。可按改径工步给单侧去量范围 `allowance`。若原外径为 19.967 至 20 mm，本例单侧去量为 1.9585 至 2.025 mm。分出的两段继承原外圆的直径和偏心历史。两段都须留下正长度，夹持按保留端重新核算。若在同一次装夹中继续改车保留段的外径，须按工步顺序给中间读回。
- 在 S 到 B 之间继续开槽时，可从 B 量到第二槽的近壁，直接控制槽间距。若依据指定从 R 量到第二槽，保留 R 为起点。每槽的定位和宽度独立登记，宽度组成环的键为工步编号加 `.width`。核实纵向投影时按真实起点追查两侧壁和两段保留外圆。
- 端视图无法显示被较大外圆遮住的槽底。未能覆盖全部加工边的 `red_thick` 请求暂缓。带圆角、斜壁或螺纹退刀结构的槽须另核实际轮廓。

#### 外圆等边倒角

外圆端部和轴肩的凸角用 `chamfer_od` 表达 45° 等边倒角。例如以下工步在轴段 j2 的 E 端加工。输入为单边尺寸极限。只有在已明确的倒角要求下才使用，不根据图像推测尺寸、公差或所有轴端都要倒角。

```text
{"method":"chamfer_od","feature":"c1","source":"j2","end":"E","size":[0.98,1.02]}
```

- 端面、轴肩的位置不变。按去量上限检查原外圆直段、剩余台肩和通孔壁厚。槽口倒角逐侧给出保留段和对应侧壁。随后再车槽，原倒角仍归实体上同一个端面，只有随保留外圆改名时才随之更换所属轴段，记录于 `carried_chamfers`。沿用的倒角两端实圆不得变径或移位。
- `span` 保留端面间的轴向范围，`straight_span` 指剩余圆柱面的实际起止位置。`grip.offset` 从原端面量，近端和远端各先扣除本端倒角占用，再留 `keepout`。例如两平面间距 20 mm、起点 C1.5、远端直角时，圆柱直段为 18.5 mm。若两端还各留 0.25 mm，名义可接触长度为 18 mm，极限须另算。
- `inspect` 读取两条整圆边及其邻面。纵向图从端面一侧的小圆边核对平面位置，从大圆边核对圆柱直段。实际显示斜线的两端必须与同一锥面上两条实圆边的投影唯一吻合，两侧均核实，复开记录为 `chamfers` 和 `straight_lengths`。显示线只用于核图。
- 仅支持同轴外圆上等边直线倒角。缺少完整邻面、按角度加单边距离给定的其他斜面、重切原倒角所在端面或轴径等情况单独复核。保留的实面和固有倒角未确认前不推算标注。

#### 单侧轴端铣扁

从一段已知的外圆出发，沿轴向只铣一个平面。可先车阶梯、孔和等边外倒角。把 `mill_flat` 单列为最后一序，`source` 指已有端部轴段，`end` 指实际轴端，`normal` 指从轴心朝向被铣侧的有符号径向。它必须与棒料轴线正交。此处用一根等径试棒说明。

```json
{
  "units":"mm",
  "stock":{"j":{"kind":"bar","axis":"Z","xy":[0,0],"ends":["A","E"],"diameter":[8,8],"length":[27,27]}},
  "operations":[
    {"id":"turnEnd","locate":["A"],"clamp":["j"],"inspect_from":["A"],
     "steps":[{"method":"chamfer_od","feature":"edge","source":"j","end":"E","size":[1,1]}]},
    {"id":"millEnd","locate":["A"],"clamp":["j"],"inspect_from":["j","E"],"shaft_view":"E",
     "setup_view":{"front":"+Y","up":"+X"},
     "grip":{"feature":"j","from":"A","offset":[1,1],"width":[18,19],"keepout":[1,2]},
     "steps":[{"method":"mill_flat","feature":"F","source":"j","end":"E","normal":"+Y",
               "length":[5,5],"across":[7,7]}]}
  ]
}
```

- `length` 是从端面到铣扁台阶的轴向距离。用 `across` 给出从对侧外圆母线量到平面的剩余高度，或用 `depth` 给出从本侧原母线算起的去量。只给其中一个。宽度只能作为本例几何的推算结果。需独立控制宽度、键槽宽或对称两面时另核。
- 设外径为 D，铣深为 h，端部倒角单边尺寸为 c。等宽段弦长为 2√(h(D−h))，等宽长度为 `length` 减 c。若 h 大于 c，端面弦长为 2√((h−c)(D−h−c))。相等时仅相切。若 h 小于 c，平面距端面尚有 c−h，实际平面长度 `flat_length` 相应缩短。区间跨越这些条件时，`end_contact` 列出所有可能。示例等宽段长 4 mm，最宽约 5.292 mm，端面仅剩切点。
- 须保留轴心、足够孔壁以及台阶后的一段整圆。若夹持或定位在同一外圆，须给出 `grip`，按台阶最远位置预留完整外圆接触带。同一端的铣扁和倒角占用重叠，只扣一次。此处不验夹紧力、周向分度、刀路避让或退刀形状。圆角根部、偏心外圆与后续再车削另外处理。
- `stage` 联合核对退刀台阶、两侧直边、残余圆弧、切点或锥面交线。须用新 `inspect` 的 `end_flat_edges`。显示折线和面的近似包围盒不能给出工序尺寸。平面可单独给 `surface_texture`。保留轴段不重复登记为被铣平面。
- `views` 至少核对正对平面、正对轴端及垂直于这两方向的侧投影。用原生边和两个实际相邻面分辨重合的弦与圆弧。屏幕上双曲线中间点按图纸 0.1 mm 试核，提前结束时仅在转折点附近容许首对显示采样的小幅折返。该阈值只管显示，不改变模型尺寸或制造公差。暂不支持按整圆着色。

#### 同一装夹的多步通孔加工

以下片段可作为上例实心棒料一项独立工序的 `steps`。使用 `"id":"P"`，支承与夹紧在原棒料上，保留 `"shaft_view":"E"`，去掉原有的轴肩校核。示例直径和偏移限值只用于测试。

```text
[
  {"method":"drill","feature":"p","entry":"E","end":"through",
   "diameter":[5.9,6.1],"max_offset":0.02,"min_wall":4.9},
  {"method":"enlarge","feature":"p","entry":"E","diameter":[9.95,10.05],
   "max_offset":0.01,"allowance":[1.915,2.085]},
  {"method":"bore","feature":"p","entry":"E","diameter":[11.78,11.82],"max_offset":0.01},
  {"method":"ream","feature":"p","entry":"E","diameter":[12,12.02],"max_offset":0.01}
]
```

- `drill` 从实心圆料钻通，`max_offset` 相对来料定义的轴线。首钻不计算相对前孔的单边去料。后续按实际方法给 `enlarge` 扩孔、`bore` 镗孔、`ream` 铰孔或 `grind_id` 磨孔，引用同名现存通孔。各次偏移相对上次孔轴，名义轴线不变。改径后，同心单边去料为孔径增量的一半。偏心会使一侧减少、另一侧增加。保证壁厚还须扣除内外圆各次可能累积的偏移。
- `entry` 取真实进刀端的名称，最终孔口正视方向服从最后一次孔加工。方法与方向来自路线。对称圆柱本身不能证明实际钻入方向、所用刀具或工步完整性。先与独立工序卡逐行核对。若模型含未支持的中心孔或其他结构，应暂缓，不能删除实际结构以通过检查。
- 同序对这一孔连续加工时，`review` 先复算计划。联查时，按整道工序的顺序，在每个非末工步后各给一份 `inspect` 读回，末步使用本序完工读回。缺少、错序或尺寸不合的中间记录均暂缓。仅有末态时不能确认被切掉的中间直径。`sequence` 仍以工序为单位，工步证据在相应工序的 `intermediate` 中。
- `machined_bore` 核对最后孔径、两端圆边和纵向内壁。选用 `red_thick` 时只突出当前可见的实际进刀孔口，内孔纵向虚线保持原样。下道只加工外圆或端面时，此孔恢复为 `retained_bore`。

```text
process.cmd stage route.json P stock.json finish.json --same-frame --intermediate drilled.json --intermediate enlarged.json --intermediate bored.json
process.cmd sequence route.json stock.json finish.json --same-frame --intermediate P drilled.json --intermediate P enlarged.json --intermediate P bored.json
process.cmd views route.json P stock.json finish.json finish.SLDPRT --same-frame --intermediate drilled.json --intermediate enlarged.json --intermediate bored.json
```

### 外圆直通键槽

```text
{"method":"keyseat","feature":"K","shaft":"od","direction":"+Y",
 "width":[7.98,8.02],"depth":[4.246,4.348]}
{"method":"grind_od","feature":"od","diameter":[28.008,28.024],"max_offset":0,
 "slot_target":{"feature":"K","depth":[4,4.16]}}
```

本例两道工序分别铣槽、磨外圆。假定开槽时外径 28.40 至 28.50 mm，轴线不变，磨前槽深取 4.246 至 4.348 mm，磨后槽深为 4.00 至 4.16 mm。开槽或检查目标各自选一个控制尺寸。

- `depth` 从同侧理论外圆母线沿径向到槽底。母线已被铣掉，需有可行的测量方案。
- `across_shaft` 从对侧实际外圆母线量至槽底。两种量相加为当序直径。若用跨距作为开槽控制，不能把它当成独立的槽深重复标注。

换径时，保留开槽时的轴心至槽底间距和累计径向偏移。若输入与目标基准相同，理想值随半径增量变化。若更换基准，理想值为两次半径之和减原尺寸。程序反算原控制区间，并分别检查键槽两壁能否保留、实测槽底或槽宽是否被重切。只支持一条居中且沿轴向贯通的矩形直槽。槽底剩余壁厚、对称度、过渡圆角、热后变形等需有独立依据。

铣槽及外磨工序的 `shaft_view` 指定观察槽口的轴端。在铣槽端视图只突出槽底和两侧直边，后续外磨只突出两侧槽口间保留的外圆弧。核对槽口处的外形时使用弦高，避免把少掉的外圆轮廓误算成整轴减径。

### V 形块上按固定高度铣轴槽

当支承外圆就是开槽外圆，且沿对称线从开口一侧进刀时，在铣槽工步内明确给出 `vee_setting`。下例假设来料直径仍为 28.40～28.50 mm，`od` 在 `locate` 内，单独列出夹紧要素。

```text
{"method":"keyseat","feature":"K","shaft":"od","direction":"+Y",
 "width":[7.98,8.02],"depth":[4.2,4.4],
 "vee_setting":{"opening":"+Y","included_deg":90,"height":[30.04,30.05]}}
```

- `height` 是 V 形块两侧直线交点到槽底的对刀高度 H，沿 `opening` 量取。对角平分线固定的一组夹具可给夹角区间。另列 `location_errors` 时，同一定位外圆的夹角需一致。
- 外圆半径为 R，轴心高度 C = R / sin(α/2)。同侧槽深为 C + R − H，对侧跨距为 H − (C − R)。两项共用同一外径。开槽工步给出的 `depth` 或 `across_shaft` 是目标范围，`outgoing.K` 记录对刀条件推得的范围。本例约为 4.23183～4.36254 mm 和 24.13746～24.16817 mm。
- `permitted_height` 是为满足该项目标允许的对刀高度，仍须核对其他要求。按前例磨到 28.008～28.024 mm 时，保留原槽底到原轴心的距离 H − C，另计累计轴偏。磨后槽深约 4.03583～4.12454 mm。外径未变时，`stage` 还用本件读回直径与槽底位置联合核对给定的对刀条件。
- 仅适用于开口背侧的对称支承，其他定位要素限已确认的轴向端面。不能将该外圆同时登记为夹紧面。另给 `restraint` 时，接触点和法向使用工件坐标，须提供同一外圆两侧的理想接触。名义接触几何按相对量 10⁻¹² 核对数值舍入，制造公差不随之放宽。刀柄、夹具实体干涉及夹紧力另核。

### 均匀涂覆与后续磨削

外径增加两倍层厚，内径减小两倍层厚。假定轴线、有效全长及端面不变。若给出涂后直径要求，先反求可接受的涂前直径 `permitted_substrate`，再检查来料两端。涂后状态保留来料与层厚推出的实际范围，不能照抄目标范围。

```text
{"method":"coat","feature":"od","thickness":[0.045,0.055],"diameter":[65.04,65.12]}
{"method":"grind_od","feature":"od","diameter":[65.02,65.03],
 "max_offset":0.001,"remaining":[0.004,0.041]}
```

上例是两个独立工序的工步。若基体直径为 64.95 至 65.01 mm，最大单边磨量 0.051 mm 和最薄初始涂层 0.045 mm 未必同时发生。程序保留基体区间，由磨后外径与基体直径之差的一半直接求余层，并计入累计偏心。本例剩余 0.004 至 0.041 mm。内圆磨削按相反顺序相减。磨后可在 `grind_od` 或 `grind_id` 上用 `remaining` 核对剩余层厚，即使不指定也会检查是否可能露出基体。

- 相同圆柱的涂覆与切削分序核查。暂不处理重复涂覆、槽内涂覆、螺纹孔、局部遮蔽或涂后重切槽。
- 单独 `compare` 仍会报告增材。只有 `stage` 能将指定的涂覆工步与已核对的前后模型对应，逐项核实材料侧、轴线、半径增量和外形变化。几何相符不能证明涂层材料、附着质量或实物是否合格。

### 有效硬化层与磨削余量

```text
{"method":"grind_od","feature":"od","diameter":[37.984,38],"max_offset":0,
 "case_depth":[0.708,0.95],"case_target":[0.5,0.8]}
```

只对给定轴段的外圆或直通内孔作径向核算。若有键槽，只核保留的圆柱面。工步前的直径必须代表热处理后的实际允许区间，不能以热前车削值推定没有变形。首次磨削可给热后磨前的单侧有效层深 `case_depth`。本例若磨前直径为 38.30 至 38.40 mm，单侧磨去 0.150 至 0.208 mm，磨后剩 0.50 至 0.80 mm。内圆磨削用孔径增量的一半。

`case_target` 是本次磨后的要求，可在任一次磨削给出。将余层下限加上累计最大磨量，上限加上累计最小磨量，得到 `case_check.permitted_initial`。若初始层深待定，首次磨削可显式写 `"case_depth":"solve"` 并给本步目标，结果带 `inferred: true`。后续磨削沿用同一初始界面，不重复输入层深。每步确认有余量，再用首末直径和累计径向偏移核总量。无解、上下限越界或可能磨尽时暂停。

此处只算表面法线方向的尺寸链。区间须采用同一种有效层深定义。截面壁厚、过渡区、局部遮蔽、热变形和材料实测需另核。不能与附加涂层的 `remaining` 混用。三维几何和尺寸链都不能证明硬度或渗层合格，`inspection_verified` 始终为假。

#### 有检验资料时核对层深定义

只有上下限时沿用上述尺寸核算，`case_check.basis_declared` 为假。已有检验要求时，将 `case_depth` 和 `case_target` 的区间改成带依据的对象。下例是同一圆柱在两个阶段的假设记录，数值只用于演算。

```text
{"method":"grind_od","feature":"od","diameter":[37.984,38],"max_offset":0,
 "case_depth":{
   "range":[0.708,0.95],
   "basis":{"kind":"CHD","location":"截面A非槽侧","reference":"示例检验卡 R2",
            "scale":"HV","force_N":9.807,"limit":550},
   "traverse":{"specimen":"试片01","points":[[0.70,610],[0.80,570],[0.90,520]],
               "max_spacing":0.10,"zero_correction":[-0.01,0.01]}},
 "case_target":{
   "range":[0.5,0.8],
   "basis":{"kind":"CHD","location":"截面A非槽侧","reference":"示例检验卡 R2",
            "scale":"HV","force_N":9.807,"limit":550}}}
```

- `kind` 区分渗碳淬火的 CHD、表面淬火的 SHD 和渗氮的 NHD。当前只接受已知试验力（N）的维氏硬度及明确的判定值。采用相对心部的判据时，须先按已确认的检验文件确定本截面的限值。此处不设统一阈值，不换算标尺，也不处理总层深或化合物层厚度。
- `reference` 写适用检验文件及版次，`location` 标明截面与测区。同一要素的连续磨削沿用同一层深定义。给出两端依据时要逐项对应，只有一端给依据时暂停。首次反算 `"solve"` 可从磨后要求取得定义，仍然只作方案。程序核对输入的一致性，文件是否适用须另核。
- 有经确认可用直线插值的剖面测点时，可在相应阶段给 `traverse`。每行依次为自当前表面向内的法向距离（mm）与 HV 读数。深度要严格递增，给了 `max_spacing` 时逐段查深度步距。判定值两侧须有读数。只接受一次下降穿越或其间一个恰好等于判定值的点。禁止外推，遇到多个交点或平台须复测。
- `bracket` 为从 1 起算的两个相邻测点序号。`zero_correction` 加到交点深度上，省略时不修正。上例第 2、3 点间交点为 0.84 mm，修正后 0.83～0.85 mm。原始点、试样和对应工步可从 `case_check` 或连续记录的 `layers` 追溯。交点超出所在阶段的范围时提示复核。单条曲线不缩窄整批的设计区间，零点修正也不代表完整测量不确定度。测点间实际压痕距离、制样和金相仍需按检验文件复核。

### 盲孔的有效深度与钻尖

平底盲孔保留 `depth`，锥底盲孔另给 `point_angle`。只给 `depth` 的计划按完整直径端点检查，遇到实际锥底时须补充角度后重新核实。通孔要素本身不接受这两项或 `min_web`。来料和钻孔工步使用相同字段。

```json
{
  "units":"mm",
  "planes":{"base":"-Z","top":"+Z","side":"-X","stop":"-Y","pad":"+X"},
  "stock":{
    "base":{"kind":"plane"},"side":{"kind":"plane"},"stop":{"kind":"plane"},
    "pad":{"kind":"plane"},"top":{"kind":"plane","from":"base","size":[47.98,48.02]}
  },
  "operations":[{
    "id":"drill-H","locate":["base","side","stop"],"clamp":["pad"],"inspect_from":["top"],
    "steps":[{"method":"drill","feature":"H","entry":"top","xy":[12,25],"end":"blind",
              "diameter":[7.98,8.02],"depth":[16.97,17.03],"point_angle":[117,119],"min_web":28,
              "guide":{"bushing_id":[8.013,8.028],"guided_diameter":[7.978,8],
                       "bearing_length":[16,16],"stand_off":[6,6],"max_end_offset":0.10}}]
  }]
}
```

- `depths.H.pilot` 分别给出钻尖高度区间 `point_height`、入口至尖端的区间 `apex_depth` 和最小剩余壁厚 `min_clearance`。对完整同轴圆锥，尖高等于半径除以半顶角的正切。独立极限按最大孔径、最小顶角、最大圆柱深度和最薄壁组合。尖高向区间外侧取整至 10⁻⁹ mm，仅作计算保护。
- 轴向厚度若为 47.98 至 48.02 mm，上例最不利间距约 28.493 mm。把试算要求改为 29 mm 将暂停。图示锥角、切入和超程不提供刀具实参。攻丝余量仍按完整直径处计算，钻尖不能计入有效牙深。
- `stage` 核实普通异型孔向导盲孔的 `HoleDepth`、`HoleDiameter` 和 `DrillAngle`，再交叉检查孔壁两端、实际锥面、特征关联及背面。结果 `drill_point` 中的 `depth` 为实测圆柱深度，`web` 为建模尖端到背面的间距。刀具跳动、丝锥导入、排屑、斜底和局部凹坑须另查。

### 通孔的钻尖越程与背面净空

可在新钻直通孔的 `drill` 工步中加入 `breakthrough`。工步仍填 `end: "through"`，不填孔深。下列为替换上一例整个钻孔工步的试算片段。

```text
{"method":"drill","feature":"H","entry":"top","xy":[12,25],
 "diameter":[6.55,6.65],"end":"through",
 "breakthrough":{"tool_diameter":[6.57,6.59],"point_angle":[117,119],
                 "approach":[1,2],"full_exit":[0.2,0.8],
                 "tip_from_entry":[50.4,50.5],
                 "clear_below":[4.1,4.3],"min_gap":1,
                 "rpm":[480,520],"feed_per_rev":[0.18,0.2]}}
```

- 在同一轴线上使用相对的入口和出口平面。`tool_diameter` 为切削直径，`point_angle` 为刀具顶角（度）。单独输入导向段直径与成孔直径。只排查切削直径上限超出孔径上限的矛盾，孔径能力仍须实测。
- `approach` 为起始钻尖距入口的接近距离，`full_exit` 为完整切削直径越过背面的范围。若工艺资料仅给接近与切出合计，先查清是否含尖高，不能再加一次尖高。
- 给出 `tip_from_entry` 时，从入口量至行程终点的尖端。按最厚壁和最高钻尖查切出下限，最薄壁和最矮钻尖查切出上限。省略时按背面控制全径切出，钻尖伸出量为尖高加切出量，输入须已能保证这种控制方式。
- `clear_below` 是从实际背面至钻尖扫掠范围内最近障碍的轴向净空。与 `min_gap` 同给，扣去尖端伸出后须有正间隙并达到下限。两项都省略时 `backing.status` 为 `unknown`。净空取自输入，未模拟夹具实体、切屑、偏摆及进退刀全程。
- `changes[].breakthrough` 按壁厚上下限计算，`stage` 的 `breakthrough.H` 按模型实测厚度重算。示例最坏净空余量为 1.58 mm，模型若厚 48 mm 则下限为 1.6 mm。可同时给转速（r/min）和每转进给（mm/r），`feed_seconds` 只计匀速单次进给，不含回程。
- `views` 的 `through_openings` 核对图上可见进刀孔口、实体两端整圆、外法向和同一贯通圆柱面。出口来源标记为 `model`，钻入方向仍按工序依据指定。在本序改动端面或后续开槽、铰削等改变孔口时须分序核实。

### 攻丝时分开核对牙深和刀端行程

在已有直底孔的 `tap` 工步内可给 `tap_travel`，仅按已选切削丝锥的轴向尺寸试算。省略时仍按孔的各层终止条件检查，不代表已验证丝锥行程。以下为虚构量值的边界测试，单位 mm。

```json
{
  "units": "mm", "planes": {"top": "+Z", "base": "-Z"},
  "stock": {
    "base": {"kind":"plane"}, "side": {"kind":"plane"}, "tab": {"kind":"plane"},
    "top": {"kind":"plane", "from":"base", "size":[31,31.2]},
    "h": {"kind":"hole", "entry":"top", "diameter":[9.7,9.8],
          "end":"blind", "depth":[12,12.5], "point_angle":[118,118]}
  },
  "operations": [{
    "id":"tap-H", "locate":["base","side"], "clamp":["tab"], "inspect_from":["top"],
    "steps": [{
      "method":"tap", "feature":"h", "entry":"top",
      "size":"M11×1.25", "end":"partial", "depth":[7,8],
      "tap_diameters":{
        "mode":"cut", "tool":"T7", "material":"试料甲",
        "thread_size":"M11×1.25", "thread_class":"6H",
        "basis":"本次模拟试切允许的实际底孔范围", "pilot_limits":[9.7,9.85],
        "minor_basis":"本次模拟工序卡的小径控制范围", "minor_limits":[9.67,9.88],
        "inspection":{
          "feature":"h", "thread_size":"M11×1.25", "thread_class":"6H",
          "basis":"仅有小径的模拟检验记录",
          "minor":{"instrument":"检具甲","range":[9.76,9.81]}
        }
      },
      "tap_travel":{
        "tool":"T7", "basis":"试算给定的轴向尺寸", "thread_size":"M11×1.25",
        "application":"partial_only", "lead_in":[3.1,3.3], "projection":[0.1,0.2],
        "min_gap":0.7, "tip_from_entry":[10.5,11.2]
      }
    }]
  }]
}
```

- 给出刀具标识、依据、与本工步一致的规格。按已核实的适用条件选 `through_only`（必须切出后退刀）、`partial_only`（仅核实了中途退刀）或 `either`。通底孔的局部螺纹也按中途退刀检查。
- `projection` 是刀具最前点至切入锥起始处的轴向距离，无突出部时明确给零区间。`lead_in` 从该处量至第一个完整牙型。两者之和从刀端位置扣一次。所有范围按独立极限组合核对。入口为实际螺纹起算平面，另有沉台、复杂入口、挤压成形等情况需另核。
- 盲底孔以完整圆柱终点为界，不利用钻尖锥体。若示例底孔深度为 12 至 12.5，刀端离圆柱终点还剩 0.8 至 2，完整牙型终点在入口后 7 至 8。对通底孔，需有已核实的壁厚和背面至障碍的可用范围 `clear_below`。两种情况都给正的最小净距 `min_gap`。
- 只有攻通时给 `min_full_exit`，表示第一个完整牙型至少需要越出背面多少。厚件限制最浅行程，薄件限制最深行程。按已选刀具和工况给出，不从公称规格推算。
- `changes[].tap_travel.tip_window` 是满足上述轴向条件的刀端区间。给出包含过冲的实际最深位置范围 `tip_from_entry` 时，另核对两端，输出 `full_from_entry` 与 `remaining`。前者为按刀端位置推得的完整牙型起始刃所在位置。它可以在工件外。后者为至限制位置的剩余距离。缺实际范围时仅给 `window_only`。行程数据不进入零件尺寸和深度链，不证明排屑、刀柄避让、牙型质量或程序可执行性。

### 攻丝前后直径和检验记录

上例 `tap_diameters` 独立于 `tap_travel`。给定值用于测试，不能代替实际工具资料和工件要求。

- `mode` 取切削 `cut` 或挤压 `form`。在 `basis` 中写明与刀具、材料和工况匹配的依据及版本。用 `pilot_limits` 表示该条件下允许的实际底孔范围。程序核对攻丝前最后一道加工得到的孔径，输出上下两端各自的直径余量 `lower_margin` 和 `upper_margin`。钻头公称尺寸、推荐中心值或计算近似值均不能替代有依据的成孔上下限。
- `thread_size` 与攻丝工步一致，`thread_class` 为工件内螺纹公差带。普通公制螺纹可给 M 及直径、螺距和单独的内螺纹公差带。已在规格内给出公差带时两处须一致。只做标记和数值矛盾检查，不查表推算极限，也不判断所有系列代号是否合法。其他系列按同一规格标识匹配，直径仍用 mm。
- `minor_limits` 是攻后小径的独立要求，在 `minor_basis` 给出依据。切削前底孔可能大于小径上限，或挤压前底孔可能不大于小径下限时，先核实工况和数值。通过只说明未发现这些矛盾。挤压后实际小径还受材料流动等影响。不能按切削丝锥的轴向行程核实挤压成形。两种检查一起使用时须为同一支切削丝锥。
- 攻丝后的孔保留 `diameter` 追溯攻前底孔，尺寸链禁止把它当成牙顶小径。引用攻前光孔用 `["incoming","h","diameter"]`，前提是该序开始时已有光孔。攻后用 `["outgoing","h","thread_minor_diameter"]` 读取独立小径要求。上例两者为 9.7 至 9.8 和 9.67 至 9.88。没有给小径要求时暂停该尺寸链。同序钻孔再攻丝时，底孔范围见攻丝工步的 `tap_diameters.pilot`。
- `inspection` 只转录给定检验记录。核对孔名、规格、公差带和检验依据。小径 `minor` 可给量具 `instrument` 和已按本件判定要求整理的读数范围 `range`，或分别给光滑塞规判定。螺纹 `thread` 单独给螺纹塞规判定。两种塞规均用 `instrument`、`go_conforms` 和 `no_go_conforms`，其中布尔量分别表示通端、止端是否符合各自的适用判据。不能以止端进了几扣、钻头规格或三针读数替代两端判定。
- 在 `changes[].tap_diameters.unverified` 分开列出缺少的小径和螺纹检验。上例只有小径记录，仍缺 `thread`。读数越界、资料错配或已给判定未确认符合时暂停。小径读数不替换工序要求，螺纹塞规记录也不换算成实测直径。不据此放行或自动增加尺寸标注。

### 由本序底孔核对下一道攻丝

```bat
process.cmd stage route.json drill-A stock.json drilled.json --same-frame --for-tap tap-B
process.cmd views route.json drill-A stock.json drilled.json drilled.SLDPRT --same-frame --for-tap tap-B
```

- 只有指定 `--for-tap` 时才向后核对。上例 `drill-A` 对应模型 `drilled.SLDPRT`。紧接着的 `tap-B` 为独立攻丝工序，每个待攻孔均须在本序加工过，且有 `tap_diameters`。两序按同名孔、实际轴线、进刀端和前后状态核对。遗漏、错配或超限会暂停这次联查。省略参数时仍可独立核实钻孔。
- `tap_pilots.holes` 按孔列出模型底孔、工序范围、工具允许范围及两端余量。通孔的 `entry_evidence` 为 `route_only` 时，表示入刀方向来自路线，不能据贯穿柱面认定实际从哪端钻入。`record` 表示另有对应孔记录。有切削丝锥行程时同时列出 `planned_tip_window` 和 `model_tip_window`。模型仅为几何复核，不能据单件厚度放宽计划的行程区间。
- 生成工作图时核实进刀视图的可见孔口与实体终止圆边共用同一段孔壁。盲孔还要在侧视核对平底或锥面起始圆与实测深度。锥底孔的 `cone_start` 是全直径段的终点。已通过钻通越程或平底孔测量检查的边可复用，不能重复计数。视图中仍然只有当前的实体与当前加工边。
- `pilot_only` 不能证明后序已攻丝、已检验或已获准加工。攻后的小径、牙深和螺纹塞规记录仍须在对应工序核实。

### 钻套引偏

每个 `drill` 或 `ream` 工步可单独给 `guide`，如上例。钻头和铰刀分步读取。四个区间均用 mm，`bushing_id` 为导向套内径，`guided_diameter` 为实际受导向的刀具部位直径，`bearing_length` 为有效导向长，`stand_off` 为导向出口与工件入口之间的轴向距离。不能用公称孔径推定刀具实测尺寸。通孔需有当前前后端的距离依据，盲孔只计完整直径段。

每个工步的 `changes[].guide` 给出下列量。

- 假设刀具刚直、直导向套两端分别在相反侧接触，取最大直径间隙 Δ、最短导向长 H、最大间距 h、最长有效孔壁 B。距工件入口 z 处的最大单侧偏移是 Δ × (0.5 + (h + z) / H)。
- `radial_offset` 列入口、中截面及末端结果。例中末端为 0.09696875 mm。`end_reversal_span` 指两种相反偏移的总跨度。`axis_drift` 是同一次倾斜在两端的偏移差 ΔB/H。三处偏移相互关联，不能相加。
- 可单独指定 `max_end_offset` 和 `max_axis_drift`。由此反求本项所需的最小导向长 `required_bearing_length`，若实际下限不足则暂停。若单边限值不超过 Δ/2，单纯加长钻套无法满足。
- 这是导向间隙的一项几何估计。钻套安装误差、衬套配合、定位、磨损、挠曲与切削过程须另核。不能把它直接当作位置度、孔距公差、铰孔相对底孔的实际偏心或选用钻套的批准值。

## 可选的工序检查

- `groups` 为圆周孔组数组。每组给出本序孔名列表 `members`、拟合阈值 `tolerance` 和可选定心轴要素名 `axis`。仅有两孔必须有独立实测轴线。实测分度另按孔心重算，禁止从名义孔数推断均布。
- `pins` 形如 `{"round":"a","diamond":"b","relief":[1,0]}`。`relief` 为销头减窄的方向。基本输入只核对共面孔的名义让位方向。给出 `fit` 后还核对以下间隙。
- `restraint` 含 `required` 和 `contacts`。前者从 `Tx Ty Tz Rx Ry Rz` 选本序必需限制的分量。后者按实际独立定位接触给出 `{"on":"base","at":[10,5,0],"normal":[0,0,1]}`。位置和法向采用相同工件坐标系。仅在刚体、接触保持闭合、无摩擦的理想条件下判断。重复约束提示依赖关系，不能单靠点数断定夹紧充分。浮动元件先换算等效约束，辅助支承不代替定位。
- `chains` 按名称保存本序的尺寸链。沿用 `chain` 输入，还可用 `bind` 从本序来料或出料提取区间。例如在上述 OP10 中加入 `"chains":{"removal":{"terms":[["a",1],["b",-1]],"bind":{"a":["incoming","top","size"],"b":["outgoing","top","size"]},"target":[0.88,1.12]}}`，改动任何一侧的尺寸都会重算去料区间。方向和系数须由测量关系确定。
- `bind` 依次给出阶段 `incoming` 或 `outgoing`、要素名、测量量。支持 `size`、`diameter`、`depth`、`thread_depth`、`thread_minor_diameter`、`counterbore_depth`、`counterbore_back_height`、`counterbore_diameter`、`width`、`across_bore`、`across_shaft` 和 `axis_to_floor`。同一测量在链内复用同名。外部给定量另放入 `ranges`，禁止手填覆盖已引用的区间。不要把已由其他环推得的结果再作为独立误差相加。

### 直通底孔锥镗与内锥测量

板件只含一个已给孔心的单层直通底孔。单列最后一道锥镗，约定从大端 `entry` 向小端 `exit` 收缩。底孔可从任一端加工。两端由 `planes` 和板厚唯一确定，`xy` 沿用底孔位置。最薄侧取小端最小半径减去来料最大半径和偏心上限，最厚侧从大端反算。角的两种定义都要检查，`half` 指母线与轴线的夹角，`included` 指两条相对母线的夹角。直径差除以锥长得到直径锥度，再除以二才是半角的正切。角度显示近似值，极限比较使用有理数包络。

```json
{
  "units":"mm",
  "planes":{"L":"+Z","S":"-Z","side":"+X","other":"-X"},
  "stock":{
    "L":{"kind":"plane","from":"S","size":[24,24]},
    "S":{"kind":"plane"},"side":{"kind":"plane"},"other":{"kind":"plane"},
    "H":{"kind":"hole","entry":"S","end":"through","xy":[3,-4],"diameter":[9.8,10]}
  },
  "operations":[{
    "id":"bore-cone","locate":["S","side"],"clamp":["other"],"inspect_from":["L"],
    "setup_view":{"front":"+Z","up":"+Y"},
    "steps":[{
      "method":"taper_bore","feature":"H","entry":"L","exit":"S",
      "large_diameter":[24.99,25.01],"small_diameter":[10.99,11.01],
      "angle":{"kind":"half","limits_deg":[16.2,16.35]},"max_offset":0.04
    }],
    "taper_gauge":{
      "feature":"H","from":"L","method":"successive_balls",
      "large":{"diameter":[21.2,21.2],"top_depth":[-5.6,-5.6]},
      "small":{"diameter":[12.8,12.8],"top_depth":[13.6,13.6]}
    }
  }]
}
```

`taper_gauge` 可省略。两球先后分别从大端落座。球顶伸出端面为负，沉入为正。球心深度为球顶深度加半径。两球半径差除以球心深度差得到半角正弦。上例两次球心深度为 5 和 20，切点在大端以内 7.968 和 21.792。切点必须严格位于两端之间。该模型不适用直孔中同时相切的两球。

三坐标读数可将 `inspect_from` 改为 `["S"]`，再用以下对象替换上例的 `taper_gauge`。按距同一检验端面的深度从近到远排列。输入垂直于轴线的两个截面上**未补偿的测球中心轨迹直径**。坐标机已输出接触面直径时禁止重复补偿。

```text
{"feature":"H","from":"S","method":"probe_centers","probe_diameter":[2.4,2.4],
 "near":{"depth":[6,6],"path_diameter":[12,12]},
 "far":{"depth":[18,18],"path_diameter":[19,19]}}
```

同一轴向截面的内径补偿为测球直径除以半角余弦。两种方法均可给同一零位修正区间 `zero_correction`，默认零。修正值加在两次原始深度上，在深度差中相消。反算两端直径、角度和切点区间，缺少实测不补造读数。该计算采用理想正圆锥，量球就位、测杆可达性、形状误差及测量不确定度仍须另核。

使用当前版 `inspect` 提取两端真实圆边。核对孔前后六个外平面、端面剩余材料、圆边和同一完整锥面。进刀视图同时核实大小端，侧视图由两条原生母线的四个端点复核直径和锥长。指定装夹方向时保留主视，进刀端正好在背面时增加后视。选用 `red_thick` 只突出入口视图的两条圆边。锥孔径向变化不按单一直径记录。局部锥面、锪口、钻尖、有残留直壁或其他孔层的情形单独复核。通用 `compare` 不自动认定锥镗。

### 同一端面读数的双球测孔

可在工序上加一个 `ball_gauge`，独立核对本序钻、镗、铰或内圆磨削后的单层直通孔。平底盲孔另见下节。须确认两球相切，在同一轴截面内分别贴住相对孔壁。只适用于两球近端、球心和远端次序相同的情形。示意输入中 `h` 由上端进刀，孔径范围 9.7 至 9.8，工序壁厚 9.98 至 10.02。`base` 是列入 `inspect_from` 的下端检验平面。可从两端中的任一端测量。

```text
"ball_gauge": {
  "feature": "h", "from": "base", "contact": "opposed_in_diameter",
  "near": {"diameter": [5.31,5.31], "top_depth": [0.5,0.5]},
  "far":  {"diameter": [6,6], "top_depth": [4.055,4.055]},
  "zero_correction": [-0.2,0.2]
}
```

`top_depth` 是从同一检验平面沿孔轴向内，到各球靠近该面的极点的有符号读数。球顶突出时为负。每只球的直径和读数给独立上下限。若两次读数均需加上同一个零位修正量，可填 `zero_correction`，不填时按零修正。它影响接点所在的高度，在两读数之差中抵消。

令近球直径为 a，远球直径为 b，远、近球顶之差为 h。球心轴向间距为 `h+(b-a)/2`，孔径为 `(a+b)/2 + √((a-h)(b+h))`。示例的球心间距为 3.9，反算孔径为 9.75。两处球心须严格落在对应的圆柱段内，反算的全部范围必须落入本序孔径范围。不可用沉孔台阶、带键槽的断续孔壁或螺纹层替代完整圆柱。

`stage` 用 `ball_gauge.inferred` 保留读数反算结果，用 `ball_gauge.model` 单独给出模型孔径对应的理想球心间距和两球最外端间距。原生复开按进刀侧投影核实孔口，回到同一圆柱的两端辨认检验起点，再换算球心轴向坐标。检验起点可以与进刀面相反。原生孔壁只证明模型几何，现场是否保持相切、对径、可读和稳定支承仍需检验依据，`contact_verified` 保持为假。不会把量球或推算尺寸写入工作图。

### 平底盲孔以底面支承远球

本序未开槽的完整平底盲孔，可从进刀面量近球顶，再从同一平面量到实际孔底。只有确认远球落底时才用这一组输入。下例的孔径范围为 7.98 至 8.02，孔深 16.97 至 17.03。通孔、钻尖、沉孔及退刀槽均不能充当支承平底。

```text
"ball_gauge": {
  "feature": "h", "from": "top", "contact": "opposed_in_diameter",
  "near": {"diameter": [6,6], "top_depth": [8,8]},
  "far": {"diameter": [4,4], "seat": "flat_bottom"},
  "bottom_depth": [17,17], "zero_correction": [-0.008,0.008]
}
```

`bottom_depth` 为底面深度读数，远球不再另填球顶读数。近球顶到平底的总跨度 H 等于底面读数减近球顶读数。两球直径为 a、b，孔径按 `(a+b)/2 + √(H(a+b-H))` 计算。上例 H 为 9，反算孔径为 8。零位修正仍需计入底面深度与球心位置。反算结果不能代替实测孔深或模型孔径。

原生工作图从入口找孔壁和孔底圆边，并要求侧视图读回同一条终止边。核对实际平底面积、法向、轴向坐标与深度。`seated_openings` 保留两端几何，`ball_gauge.depth_view` 指向孔深所在的视图。若深度投影与其他孔重叠，保留 `needs_review`，由本件依据判断是否需要另选视图。

### 以已有轴线核对孔心坐标

可以在某一道工序中增加 `hole_coordinates`。以下片段表示从本序同一进刀端看，原点选已有的轴线 o，坐标 X 正向从 o 指向另一条已有的轴线 pin。

```text
"hole_coordinates":{
  "origin":"o","positive_x":{"toward":"pin"},
  "mode":"incremental","max_radial_error":0.01,
  "points":[{"feature":"p","xy":[12,8]},{"feature":"q","xy":[-2,10]}]
}
```

- `origin` 和 `toward` 取本序未改动、可见的直通孔或外圆轴线，均与孔轴平行。也可以直接给 `"positive_x":"+X"` 等带符号、平行于进刀面的模型方向。从进刀端正视，X 正向逆时针转 90° 为 Y 正向。已有装夹、定位销和检验依据仍各自保留。
- `absolute` 以原点为共同起点。`incremental` 的首点起于原点，以后从前一指定点累加。示例中 p 的目标为 (12, 8)，q 为 (10, 18)。按输入次序逐个核对，保留零位移前的方向，`reversed_axes` 标记方向反转。该顺序仅用于坐标核实，不生成刀路。
- `max_radial_error` 为本次输入与孔心的平面距离上限。先检查计划，再按实测模型重算基准与目标。该限值不替代位置度或机床精度。换向间隙不按累计行程折算。
- 在 `views` 的同一视图内核实基准圆和进刀侧孔口，沉孔取大孔入口。原生模型圆心读至 10⁻⁹ mm 后重算 `native_mm` 并单独复核限值。按图面圆心、视图比例及纸面正向反算 `coordinate_mm`，只在核对投影时考虑读数舍入。数值精度仅描述计算，不能推定实物测量精度。工序图不添加孔位表。

### 圆周孔的角向起点与等分

`inspect` 遇到整周等距的贯穿平底沉孔阵列时，先从当前配置读取原生阵列、唯一的孔向导种子和实际成员。一个入口包含大径、平肩及小径。按实面邻接逐肩配对，再核对大径深度、通径、两端承接面、各段外包范围和实体定心轴。以实际孔心复核分布圆及角间距，数量含种子。若同圆另有螺纹孔或普通孔，分别检查每组的数量和角度。分布圆上的总孔数不能作为某种孔的数量。

上述自动继承仅适用于单向、单种子、未跳项且整圈可以核实的标准贯穿沉孔。种子选择在只读状态下不可读、分段被后加工切断、缺孔肩、改分度或缺实体轴时，保留待核项，不按大径单独继承。复开后核对新面号在本次实体中的归属，再比较入口、各段端点、直径、深度和阵列来源。工序卡仍决定本序做底孔、扩孔还是保留至下序。

```text
{"members":["h4","h1","h5","h2","h3"],"axis":"hub","tolerance":0.001,
 "indexing":{"count":5,"first":"h1","zero":"+X","start_deg":12,"sense":"ccw",
             "diameter":[85.999,86.001],"max_error_deg":0.001,
             "order":["h1","h2","h3","h4","h5"],
             "machine":{"zeroed_at":"zero","ratio":40,"circles":[15,16,17,18]}}}
```

上面是一项 `groups` 输入。仅在已明确等分、定心轴与角向基准时使用 `indexing`。混在同一分布圆上的不同孔系分别建组。一般不等分孔保留各自角位置，不填写此项。

从实际进刀端看，`zero` 是模型中已确认的带符号零位方向。沿 `ccw` 逆时针或 `cw` 顺时针从零位到首孔 `first` 的角度为 `start_deg`。按全周 `count` 等分，核查首孔、逐孔角差 `max_error_deg`、每个孔心对应的分布圆直径区间 `diameter` 及所有站位的唯一性。输入数组可以乱序。若给 `order`，须与实际角序逐孔相同。结果另给至下一孔的实测弦长，最后一孔回到首孔。角度单位为度，孔心拟合阈值仍用 mm。上述量均不能代替位置度验收。

可选 `machine` 只核等分运动。若工件转一周需手柄转 40 圈，明确给 `ratio` 为 40，`circles` 列出实际可用孔圈。直接分度则只给盘上孔数 `direct` 和 `zeroed_at`。已对准首孔时取 `first`，从零位起算时取 `zero`，此时须用同一孔圈同时满足初始转角和每步分度。示例中需一整转加 15 孔圈 5 个孔距，之后每步 8 整转。起始孔本身不计作一个孔距。差动分度、机床实际正反向、消隙、夹紧和加工能力另核。

原生复核时，在本组进刀视图中重取轴线对应的外圆或单层直通孔圆边和全部成员孔口。以投影变换后的模型零位方向，核查每个孔的图上角度和相对圆心的位置。结果见 `indexed_patterns`。不依赖颜色判孔。

### 一圆一菱的间隙

已知两孔、夹具实测依据和削边形状时，可在 `pins` 内增加 `fit`。各尺寸均为 mm。直径用极限尺寸，孔径直接取来料。

```text
"fit": {
  "round_diameter":[15.98,15.99], "diamond_diameter":[15.91,15.93],
  "hole_pitch":[99.96,100.04], "pin_pitch":[99.98,100.02],
  "land_width":4, "max_axis_variation":0.04
}
```

两孔中心距按同一平面上的孔心算，例中名义值为 100。`land_width` 是沿两销连线方向量取的有效圆弧带最大宽度。只支持完整直通孔、自由配合的圆柱销和两段对称圆弧的理想削边销。按最大孔距差减去圆销处保证可用的单边间隙，取非负余差 u。设圆弧带宽为 b，销半径为 r，孔半径为 R。圆弧端部偏移后用 `r² + bu + u² ≤ R²` 检查。其余轮廓须另有让位依据。

圆销处单侧最大偏移取最大直径间隙的一半，任意边接触下的轴心全变动范围取整个间隙。可选的 `max_axis_variation` 限制后者。按名义孔距和两孔直径间隙估算单向和双向转角，单位为度。未核实销的其余轮廓、倒角、轴线倾斜、插入长度、夹紧力和弹性变形。不得把转角估计当作公差或装夹批准。

## 刀具通过与避让

### 通过直孔铣削超过半圆的凹槽

`process.cmd access access.json` 按孔轴方向插入缩颈刀头，完全穿出后再横移，以圆弧插补加工孔后的肋板。下例用毫米，假定刚性圆柱刀柄与刀颈，刀轴平行于孔轴。刀具尺寸和净距仅供演算。

```json
{
  "method":"undercut",
  "passage":{"state":"before_tap","diameter":[10,10],"length":[12,12],"side":[0,0],"up":[1,1]},
  "arc":{"radius":[6,6],"lip_height":[2,2],"first_face":[20,20],"tip_depth":[30,30]},
  "cutter":{"head_diameter":[8,8],"head_width":[3,3],"neck_diameter":[3,3],
            "neck_length":[29,29],"shank_diameter":[8,8],"stickout":[37,38]},
  "min_radial_gap":0.2,"min_axial_gap":1
}
```

- 通道必须是可核实尺寸的光孔 `plain` 或攻丝前底孔 `before_tap`。已攻丝 `threaded` 时暂停，另查牙面保护及实际净空。`side`、`up` 从凹槽圆心量至通道中心，分别为横向、向上的有符号偏移范围。在垂直于刀轴的截面里，开口向上，`lip_height` 为槽口平面高出圆心的距离，须大于零且小于圆弧半径。
- 通道入口为轴向零点。`length` 给出孔长，`first_face` 是通道后第一片待加工肋的近端位置，`tip_depth` 是刀头前端最大深入位置的范围。`head_width` 是刀头轴向厚度，`neck_length` 只计缩颈长度。可选的 `stickout` 从前端量至夹头。缺少时 `stickout_checked` 为假，不能用刀具总长代替。
- 先核对沿轴线直进的刀头径向净距及剩余横移空间。居中横移时，刀头前后各分得剩余轴向空间的一半。计算凹槽圆弧上的最大刀心偏移，检查通道在运动中能否容纳刀颈。判断粗柄是否进入通道，并在需要时单独计算刀柄的径向净距。
- 示例中刀心最大偏移 3 mm，刀颈最小净距 0.5 mm，刀柄始终退在孔口之外。若将颈长改为 13 mm，刀头和刀颈仍可通过，但粗柄会进入通道，径向干涉 2 mm。`neck_length_threshold` 是保持刀柄退在入口外的长度界限，`threshold_inclusive` 表示能否取等号。轴向和径向净距限值省略时仍须避免相切。
- 范围取独立极限。只核对直孔通道和指定的横移空间，不判断其他障碍、夹具、退刀、刃形、实际让刀与刚性，也不下发机床指令。

## 法兰孔与背面轴颈

用 `process.cmd access flange.json` 核对轴向直孔能否在同轴法兰的环形台肩内完整切出。孔从法兰大端面进入，背面轴颈和外缘都取钻孔这一序的实际轮廓。下例为合成尺寸，单位 mm。

```json
{
  "method":"flange_exit",
  "flange_diameter":[84,84], "hub_diameter":[52,52],
  "bore_diameter":[36,36], "hole_diameter":[8,8],
  "pitch_diameter":[64,64], "equal_count":6,
  "pattern_shift":0.4, "hole_shift":0.1, "min_gap":1.5
}
```

- `pitch_diameter` 为分布圆直径，`hole_diameter` 为该序圆孔直径。孔组整体平移上界 `pattern_shift` 和单孔相对本站的独立偏移上界 `hole_shift` 均按径向距离输入，分别取得依据。已计入分布圆范围的误差不重复计。没有偏移时两项明确填零。
- 从孔心到法兰轴线的距离先按分布圆半径和两种偏移取极限。向内扣除孔半径与轴颈半径，向外用法兰半径减去孔心距与孔半径。给出 `bore_diameter` 时另核中心孔。各 `gap` 都须为正，且不得小于选给的 `min_gap`。即使不指定最小值，相切也暂停。负值表示越界的径向量，不能当作切入深度。
- `relation` 区分始终有间距 `clear`、相切 `tangent`、孔口横跨边界 `straddles`、整个孔口都在边界不允许的一侧 `outside_land`、无正间距 `no_clearance` 和一部分组合可能接触 `possible_contact`。孔的远侧也在同一方向核算，见 `opposite_margin`。
- 已确认同径等分时才给 `equal_count`。以相邻孔心弦长下限扣两次单孔偏移和孔径上限，孔组整体平移不改变孔距。省略时不核相邻孔。例中轴颈最小间距 1.5，外缘最小间距 5.5，孔间最小间距 23.8。将分布圆改为 58 后，即使进刀面孔口仍完整，出口也会跨过轴颈。
- 本项仅检查输入尺寸下的环形区域，不推断有无中心孔或均布关系。其余孔组、非同轴台阶、根部圆角、直径随深度改变的孔、偏斜、背面支承及刀具越程均另核。若出口被台阶截断，不得按均匀板厚核准贯穿。不得自行移动孔、车小轴颈或改图。

## 台阶面盲孔的刀端与局部深度

用 `process.cmd access stops.json` 对照同一盲孔的工序记录，检查从指定零面量到刀端的有符号轴向坐标。输入限于同一轴线、局部壁厚已知、开口平整的圆孔。各极限独立组合。以下为虚构尺寸，用于检查计算边界。

```json
{
  "method":"blind_stops", "units":"mm", "datum":"top", "entry":"ledge",
  "entry_at":[-3.04,-2.96], "feed":"-Z", "wall":[20,20.2],
  "pilot":{"diameter":[6.4,6.5],"point_angle":[90,90],"depth":[13.8,14.2],"min_web":2.5},
  "chamfer":{"radial":[0.4,0.7],"included_angle":[90,90],
             "flat_diameter":[0.6,0.7],"cutting_diameter":[9,9.2]},
  "tap":{"size":"M8×1.25","depth":[8.9,9.3],
         "travel":{"tool":"t","basis":"synthetic","thread_size":"M8×1.25",
                   "application":"partial_only","lead_in":[2.4,2.5],"projection":[0.2,0.3],"min_gap":1}},
  "observed":{"pilot":[-20.3,-20.2],"chamfer":[-6.5,-6.4],"tap":[-14.83,-14.77]}
}
```

- `datum` 为记录采用的坐标零面，`entry` 为实际孔口面，`entry_at` 是孔口相对于零面的有符号坐标区间。`feed` 给出进刀轴向，如 `-Z` 或 `+X`。局部尺寸自孔口沿进刀方向取正。孔口即零面时给 [0,0]。同一偏置只算一次。
- `wall` 给孔口到局部背面的厚度，不含台阶高度。`pilot.depth` 量到完整圆柱终点，锥底另按实际顶角和直径折算尖高。保留的最小底厚从钻尖算起。
- 可选 `chamfer` 适用于攻丝前同轴直锥倒角刀。`radial` 从底孔圆柱壁沿半径量，给出刀尖平面直径、完整切削直径和刀具顶角（度）。孔口的径向倒角量、轴向长度和刀尖进深分别核对。平尖不能进入底孔、刃径不足或刀尖进入锥底时需另核。
- 可选 `tap` 按切削丝锥的实测切入段和端部突出量折算，字段同 `tap_travel`。完整牙型终点从孔口面算起。已倒角时，不能把到该终点的距离直接当成全部可啮合长度。丝锥净距量到钻孔的全径终点。若仅有扣除倒角后的啮合长度，先确认起算位置。
- `observed` 只填已有刀端记录，不填局部深度。缺项列入 `unobserved`。每个工步的 `tip_coordinate_envelope` 是各零件可能的刀端坐标总范围。`common_coordinate_window` 是所有独立极限下同一个刀端坐标还能满足要求的交集。上例钻尖总范围为 −20.49 至 −19.96 mm，能保证各组合的交集只有 −20.36 至 −20.09 mm。交集无法确认、坐标记录超出交集或底厚不足时暂停。
- 仅用于复核轴向尺寸关系。孔径、牙型合格性、夹具干涉、对刀偏差、轴向弹性变形和排屑空间仍需另行核对。结果不生成机床指令，不把刀端坐标写成图面深度。

## 台阶背面、平底圆凹与预钻余厚

`process.cmd access web.json` 按与孔轴平行的方向核对局部剩余壁厚。入口为同一平面，背面可由相互平行的直线分段，再叠加指定位置的平底圆凹。直线分界沿横向须覆盖整个孔宽。以入口为深度零点，沿垂直于分界线的方向量位置。长度单位为 mm，顶角用度。

```json
{
  "method":"drill_web","center":[0,0],"stations":[[-12,-12],[-3,-3],[12,12]],
  "zones":[{"name":"slot","thickness":[9,10]},{"name":"boss","thickness":[15,16]}],
  "tool":{"bottom":"flat","diameter":[10,10],"depth":[6,7]},
  "pre_drill":{"max_offset":0.1,"tool":{"bottom":"cone","diameter":[6,6],
               "depth":[2.4,2.5],"point_angle":[90,90]}},
  "min_web":1.5
}
```

- `center` 是成孔轴线坐标范围。`stations` 按坐标递增给出各分界范围，首尾也要给出，预钻及成孔的整个投影均须严格在内。每对相邻分界对应一段 `zones`，`thickness` 从入口量到该段的背面。按相互独立的上下限核算，分界相切时两侧都查。
- `tool` 给直径和深度。平底用 `flat`，锥底用 `cone` 并给实际钻尖顶角。锥底默认 `depth_to` 为 `shoulder`，表示全径深度。深度已包含尖高时明确给 `tip`。按读回或工艺文件确认起止条件。`full_diameter_depth` 与 `apex_depth_upper` 分别给出全径深度范围与最深尖端位置。`web_lower` 是局部轴向余厚的保守下界。`web_depth_limit` 按输入的深度定义反求界限。要求 `min_web` 为零时也不得贯穿。
- 加工平底前若先用锥尖钻，给出 `pre_drill`。两次进刀从同一面开始，轴线平行，`max_offset` 是两次孔心间距的上界。同轴时填零。检查预钻的余厚，并按最小成孔和最大预钻核对侧壁、平底两处能否完全去除预钻痕迹。`flat_floor_depth_limit` 沿用预钻给定的深度定义，只约束平底不留锥坑，未计必需的精加工余量。
- 示例的槽底段余厚下界为 2 mm，预钻的侧向和底部余量下界分别为 1.9 和 0.5 mm。将预钻深度上限加至 3.1 mm，余厚仍足，但平底可能留下 0.1 mm 深的锥坑。
- 仅核对所给截面的轴向余厚。斜面、交孔、螺纹牙型、斜向最短距离、钻尖横刃和偏摆须另核，不能据此更改尺寸或放行。

### 背面有平底圆凹

```json
{
  "method":"drill_web","center":[0,0],"transverse":[0,0],
  "stations":[[-14,-14],[14,14]],"zones":[{"name":"base","thickness":[22,22]}],
  "pockets":[{"name":"P","center":[3,3],"transverse":[4,4],
              "diameter":[4,4],"thickness":[11,11]}],
  "tool":{"bottom":"cone","diameter":[8,8],"point_angle":[90,90],
          "depth_to":"tip","depth":[8,8]},"min_web":5
}
```

- 沿分段方向给 `center`，再沿正交方向给 `transverse`。成孔与各圆凹统一坐标原点、正向和入口平面。给 `pockets` 时必须给横向坐标。每处 `thickness` 都从该入口直接量到各自的背面或凹底。直槽、台阶和圆凹相叠时，局部余厚取各处计算结果的最小值，不累加凹深。
- 先求两组孔心范围在平面上的最短距离。预钻孔心可在 `max_offset` 半径内偏移，按一次径向偏移计。用距离平方核对是否可能接触，不能仅查钻尖轴线。钻头侧缘与圆凹相切时也保留该凹底。只需在各覆盖区离钻轴最近处求最大深入量。
- 当深度给到全径端时，按直径上限及顶角下限求该处最大附加尖高。给到尖端时，按顶角上限求该处离尖端的最小轴向退距 `setback_lower`。不将同一钻尖的全径深度和尖高分别取不相容的极限。
- 例中两轴相距 5 mm，圆凹半径 2 mm，钻尖侧面在距轴 3 mm 处进入圆凹的投影范围。给到尖端 8 mm 时，全径深 4 mm，该处深入 5 mm，余厚 6 mm。若 8 mm 量到全径端，该处深入 9 mm，仅余 2 mm，不能满足 5 mm 要求。以上只作演算。

## 装夹方向和投影

当工艺图或装夹记录已明确零件姿态时，在对应工序给出 `"setup_view":{"front":"-Y","up":"+Z"}`。`front` 是由模型指向观察者的轴向，`up` 是图纸上方所对应的模型轴向。二者须为正交的正负 X、Y 或 Z。此例中从 Y 负侧看，Z 正向朝上，从 +Z 进入的孔口出现在俯视图。本序的指定不传给后续装夹。未提供时沿用模型前视与上方，不能据此断定机床姿态。

图纸中的 F、R、U、B、L、D 表示装夹后的主、右、俯、后、左、仰视图。按第一角投影布置，右视图在主视图左侧，俯视图在主视图下方。`feature_views` 是加工要素对应的图纸视图，`model_views` 是创建该视图时引用的模型标准视向。`basis` 依次给出纸上向右、纸上向上和观察者方向。建图、重开和换目录后均用实际视图变换核对三个方向、比例和对齐位置。

原生试排向各实体分别读取 ±X、±Y、±Z 极点，求整件外形的跨度 `span_mm` 和外接长方体中心 `center_mm`。两者按模型轴次序记录，专用于布置视图。面的包围盒仍用于几何识别，不得拿来代替量取工序尺寸。先确定本序所需视图，再按整组投影和间隔选择比例。小件在既有的 5∶1 以上还可按 10∶1、20∶1、50∶1 放大。须读回图纸上的实际变换、各视图边界和图框净空，任何一项不满足均需复核。

明确装夹后，只需看一侧的进刀口时优先使用该侧投影，双面有要求时分别保留。对只有两端面、同轴直通孔、单一外圆、至多一个直通键槽的直套，若主视图沿径向且本序只需一个轴向端视图，可用这两张视图表达。复杂结构另行评审。当前不会改变模型的保存朝向或自动写入任何生产标注。

### 只读核对斜面和遮挡

全平面、单实体直边件用当前 `inspect` 提取 `planar_edges`。每条边保存两个三维端点、实际长度和两侧面的几何特征。按相邻面检查实体连通性。每面有一条外轮廓，可有多条互相分离的内轮廓，如方窗、异形直边孔口和盲腔。每条轮廓独立闭合，外环包住所有内环，按相反绕向扣除内环面积。不能在外边与孔口之间补虚构的连接棱。

旧报告缺边、出现曲面或非直边、同一几何对应多个面、同面轮廓交叉相切或嵌套、净面积或法向不符时停止本项核对。一个投影中的封闭内框可能对应通窗、盲腔或不同深度的轮廓，要结合侧视、背面和三维邻面核实。

```bat
process.cmd project part.json --front=-Y --up=+Z
process.cmd project before.json after.json --front=-Y --up=+Z --same-frame
```

单件的 `views` 列出六向投影。在各视图的 `basis` 上，以模型原点为零点，沿图面向右和向上的方向量取 `line_mm`，`edge_mm` 始终记录模型坐标中的整条来源边。投影在交叉和重叠处拆段，深度较近的边优先，按各段与遮挡面的前后关系记录 `visible` 或 `hidden`。截点不能表示为有限小数时保留分数。拆段数不能用于推算实体边数或软件的线条数。

当前直边端点以毫米保留七位小数。若一个交点因截取精度偏离同面其余顶点，用各相邻实面的法向和每面至少两个其他端点复算。仅在法向比例可核实、至少三组独立平面有唯一稳定交点、其余面也全部通过该点、每个坐标改变量严格小于半个记录末位时采用。否则保留读数。复算不改模型，结果的 `plane_intersections` 同时列出从零起的输入序号、原读数和参与计算的交点。原生显示仍须匹配原读数和同一对相邻面。此精度只适用于解析读回数据。

比较两件前必须核实原点、方向和单位相同。看图能区分的方向列入 `distinguishing_views`。`changes` 分别给出增加、消失、实虚线变化和仅来源边改变的区间。最后一种不会单独改变图面外观，这类视图列入 `only_source_changed`，不能沿用原边的关联。若 `same_lines` 为真，仍可能存在实虚线变化。结果仅供审查视向，不识别加工方法、推定尺寸、改变标注或代替 `stage` 及原生视图复开检查。

在 `edge_projection.edges` 中按最后一件的实际直边查视图，先用 `edge_mm` 和相邻两面 `faces` 核实对象。三角斜面在三个方向上出现的斜线可能分别来自三条棱。

- 各视图的 `line_mm` 保持三维首尾顺序。翻到另一侧后，第一个点可能在右侧。`kind` 分为实长 `true_length`、缩短 `foreshortened` 和积聚为点 `point`。长度给上下界。整条可见的方向在 `fully_visible`，其中保持实长的在 `true_and_visible`。
- 每个 `runs` 区间的 `fraction` 都从三维首点 0 量到末点 1，可以跨视图对照。`visible` 和 `hidden` 分别是这条边的实线和虚线。`masked` 表示投影与更近的边重合，显示由 `nearer_edge_mm` 和 `nearer_style` 决定，不能据此认定远边可见。端视积聚成点时没有线段。
- 比较两件时，`extent` 只比较三维直线段的重合范围。整条相同为 `same_extent`，完全落在较长旧边内为 `shorter`，由多条旧边连续覆盖为 `joined`，只覆盖一部分为 `partial`，没有正长度重合为 `new`。`before` 按本条成品边给共有比例和前件来源，`changed_before` 则反过来按发生变化的原边给留存范围。相同范围的边也要核实相邻面及实际绑定，不能当作同一模型引用。

在 `material.solids` 中按输入顺序核对顶点、边、面数和体积。仅适用于经上述校核的封闭壳体。分析按读回坐标执行，不能把投影交点或虚线的断点算进实体。两份报告共用坐标系时，还给出以下空间比较。

- `common_mm3` 是同时位于两实体内的体积。`removed_mm3` 只在前件内，`added_mm3` 只在后件内。即使两件等体积，后两项也可能均非零。若打算仅靠去料从前件获得后件，先排查后件超出来料的部分、模型坐标、读回精度和实际工序。零新增量也不能证明刀具可达或余量合格。
- `before_faces` 和 `after_faces` 按各面几何特征索引。平面用 `normal_ratio` 与点坐标的点积等于 `offset_mm` 表达。法向绝对值最大的分量归一到 1，`area_mm2` 给实面积的包围区间。只有共面且外向一致的面积才计入保留。每一行的 `common_fraction` 以本行的整面为分母，`by_face` 分列另一件各面的贡献。例如开槽后原面只剩左右各四分之一，前件这行共保留一半，后件两行则各有全部面积可追到原面。
- 空间交集按有向平面投影逐段积分。计算基于读回坐标的有理数值，不合并相近的面。面顶点在记录精度下无法严格共面时，`material.status` 为 `hold`，不推定共有体积。该项独立于视图检查。保留面积只说明几何重合，材料来源、实际接触和要求是否沿用均须另核。

在 `face_projection` 中逐面核对最后一件。索引与 `material.after_faces` 相同，匹配按模型面几何进行。

- `principal` 为平行于一个主投影面的面，`inclined` 为单斜面，`oblique` 为复斜面。先查三组相对的视向。单斜面有一组会积聚成线，复斜面三组都不能反映实形。以 `edge_on` 查积聚方向。若轮廓计算的法向与实面读回对平行关系的判断不同，保留待核。
- `facing` 只列朝向观察者且投影有面积的方向。`projected_area_mm2` 为遮挡前的投影面积。按面积比较未受遮挡的方向，最大者列入 `largest_clear_views`。没有完全露出的常规方向时保留空列表。面积大仍可能缩短，不能当作实形。
- `normal_view` 给出沿面法向正看的几何。图面右、上与朝观察者方向分别用三个 `ratio` 字段表达，均为方向比。可用常规视图时 `role` 给出该视图，斜面为 `null`。此时若要表达实形，还须判断是否需要斜视图及如何索引。此步骤不创建斜视图。
- `face_outline` 为外轮廓，有内环时在 `inner_outlines` 中分别列出。各环均以外轮廓第一个模型顶点为局部原点，保留每个 `model_mm` 与平面内 `x_mm`、`y_mm` 的包围区间。不要将被遮挡的边界当作可见线。在 `normal_view` 中用 `area_mm2` 和 `visible_area_mm2` 的上下界核对实面面积及正对该面能看到的部分。常规方向的 `visible_area_mm2` 则按投影面度量。
- `blocked_by` 保留每个前方实面单独遮住的比例。同一片区域可能被多面遮挡，比例不可相加。`frontmost_by` 只计最靠近观察者的面，各项与 `visible_fraction` 之和为 1。例如两道凸台都遮住后壁同样的三分之二，实际仍露出三分之一。只有完全没有面积遮挡时才给出 `unobstructed`，仍须另查轮廓重线、刀具和夹具的空间。
- `thickness` 按三组相反视向列出实体占据的投影面积 `footprint_mm2`。在 `layers` 中按视线穿过的分离材料段数 `intervals` 分列面积。沿各方向对所有材料段积分的 `material_mm3` 必须与实体体积相等。`between_mm3` 只计同一条视线上材料段之间的空隙，随视向变化，不能当成封闭空腔体积或本序去料量。分区内深度顺序冲突、入射与出射不成对或体积不符时，`face_projection` 保留待核。

### 核对同一个模型里的两个实体

`inspect` 的 `solid_count` 包括隐藏的实体。两个全平面直边实体分别存入 `planar_bodies`，每组都要通过单实体的边界、面方向、体积和连通性检查。两个实体不能共用扫描面。按几何记录分组，顺序与 CAD 返回次序无关。旧报告缺少分组时重新读取模型。面接触的面积按双方实面相交部分计算，扣除窗口。即使六个视图完全相同，分开的压板和一体凸台也须按实测实体数区分。此项不适用于曲面、装配体或三个及以上的实体。

```bat
process.cmd project pair.json --bodies --front=-Y --up=+Z
process.cmd project pair1.json pair2.json --bodies --same-frame --front=-Y --up=+Z
process.cmd project pair.json --bodies --front=-Y --up=+Z --native pair.SLDPRT --six-views
```

`body_pairs` 按输入模型的次序给出两实体各自的体积和最高维度的接触。先查体积干涉。共有体积大于零或无法按读回精度确定时停止。共有体积为零时再分以下情况。

- `face` 为相反法向的共面区域。按 `patches` 核对两个面、贴合面积上下界和各自面积被覆盖的比例。此时只列有面积的接触。
  - 每对面按 `regions` 分开核对各片贴合范围。沿有宽度的接触带连通才合算，孤立点或线不把两块接触面连在一起。每片列出三维边界段 `boundary_mm`、面积上下界 `area_mm2` 和占本对面接触总面积的比例 `fraction`。同一片可以有内孔。边界只表示两面的交叠范围，不能拿来新增实体棱或标注。
  - 本对面及每片均给出模型坐标系的面积中心 `centroid_mm`。`centroid_location` 指该中心相对所算范围的位置，`inside` 为内部，`boundary` 为边界，`outside` 为外部或孔中。一个案例是 40 × 8 mm 的平压板居中跨过宽 20 mm 的窗口，窗口在另一方向覆盖压板宽度。两端各接触 80 mm²，总面积中心落在窗口内。这里的面积中心不表示实际压力中心，也不指定夹紧点。
- `line` 按 `segments` 给出三维接触段及长度上下界。棱可以落在另一个面的内部。遇到凹面时按实际边界截断，间隙两侧分列。
- `point` 只有孤立接触点。它和线接触都在 `points_mm` 列出没有落在接触段上的点。`separate` 表示没有接触。

`views` 给出同时观察两个实体的结果。仅当两条棱在空间共线且具有重合长度时才在重叠端点处分段。用 `projection_spans` 将拆分或共享的 `span_mm` 追到每一条原棱的完整 `edge_mm` 与两侧面。原生复查时，两组不同的相邻面必须各自匹配已核验的实体。两条同位棱返回同线型、同一显示区间时只比较一次，并在 `coincident_spans` 计数。同一来源重复、混用两实体的面或局部区间错位均不通过。

所有结果限于按模型读数进行几何复核，`single_solid` 保持为假。接触线不能当成实体连接，贴合面积也不能直接当成夹具有效接触面积、夹紧依据或合并许可。两件比较只查视图差异，不为这类模型办理单件工序核验或放行。

### 保存全平面件的待审投影

未指定 `--native` 时，`project` 只读报告，不启动 SOLIDWORKS。要核对实际显示，在末尾明确指定与最后一份报告匹配的 SLDPRT。本节以下三个例子用于上述全平面直边件，等厚件和半剖的核对方法见后文。

```bat
process.cmd project part.json --front=-Y --up=+Z --native part.SLDPRT
process.cmd project before.json after.json --front=+Y --up=+Z --same-frame --native after.SLDPRT
process.cmd project part.json --front=-Y --up=+Z --native part.SLDPRT --six-views
```

- 默认按装夹方向建主、右、俯三个第一角法视图。比较两件时绘制后一件，只有当三个视向均看不出变化、其他常规方向能区分时，才自动增补一个能区分的方向。六向都看不出区别时保留比较结果，不能判定两件完全相同。可指定 `--six-views` 一次核实全部方向。
- 对两实面相交形成的特殊曲线边，只有两面均为平面且不平行、交线方向正确、实际边长等于端点间距、有限边的端点和内部取点都沿该直线连续单向排列时才接受。端视积聚成一点时检查该点位置，不按一段线计长。
- 先用实体极点确定位置和比例，建图后按各视图实际占用的范围复查。越界时先整组平移，保持对齐。确实放不下或视图重叠时，按下一个较小比例重新排布。视图外框不用于量取实体尺寸。
- 保存前、复开后和异目录试开时核对每个视图的模型、配置、转换方向、投影边两端和相邻面。相同实体边的同一种线型可在同一段范围内拆分或合并。双实体同位棱按上节验证。缺段、同源重复线、实虚分界或关联错误均不通过。
- 输出的 `native` 给出工作副本、检查报告和原生显示预览。图中不加尺寸、加工标记或检验符号，不能代替工序图、加工批准或正式交付。交叉孔的原生检查用 `views`。

### 等厚件的轮廓交点与孔心位置

```bat
process.cmd project profile.json --profile --front=+Z --up=+Y
process.cmd project profile.json --profile --front=+Z --up=+Y --level-direction horizontal
process.cmd project profile.json --profile --front=+Z --up=+Y --native profile.SLDPRT --six-views
```

- 输入一份排除读回问题的单实体 `inspect` 报告。观察端必须正对完整平面，另一端有相同外形，直壁或圆柱壁贯穿全厚。外环可有直线、圆弧和整圆，内环限完整圆孔。先核相邻两面、边长、弧中点、走向及正反两面闭环净面积。
- `transitions` 分别列出各弧的结果。小于半圆且两端各有唯一相切直边时，沿两边向修剪掉的部分延长，取稳定交点 `virtual_sharp`。只有一侧相切时，另一端只给出肩部位置。须另有依据明确经过该端点的构造线方向。在图上沿水平取 `horizontal`，沿竖直取 `vertical`。构造线须垂直于该端的直壁，且交点须落在两弧端沿该方向的范围内。此时另列为 `level_intersection`。缺方向、无相切、交点超出上述范围时只列原因。实尖角保留为实边接点。
- 坐标以模型原点为零，正向为主视图的右方与上方，背面也换回同一坐标系。每条边都能通过 `walls` 追到正背面各自的相邻面组合。仅有两个同类交点或仅有两个等径孔、且连线沿图面坐标轴时分别计算 `construction_span` 或 `opening_span`。两者同向时，`construction_minus_opening_center_mm` 给出沿该轴的交点中点坐标减孔组中点坐标。两侧有真实平直外缘才核算各自相对外缘中点的偏移。孔心到各实缘所在直线的垂距只供复核。孔的用途、加工次序、对称关系、定位基准与应标尺寸均须另外确定。
- `--native` 生成无标注试图，默认主、右、俯、后四向。以正背面投影实边独立复算交点与孔心，侧向视图核实厚度。保存前、复开与换目录后均核对。需要时用 `--six-views` 补齐其余两向。保留待审状态。

### 直通键槽的轴向剖面

```bat
process.cmd project hub.json --keyseat-section --front=+X --up=+Y
process.cmd project hub.json --keyseat-section --front=+X --up=+Y --native hub.SLDPRT
```

- 使用本序的单件 `inspect` 报告。限同轴等径轴或套、整段居中的直通矩形键槽。沿槽宽观察，剖切面通过主轴线和槽底中线。例中主轴沿 Z，槽开在 Y 方向。允许旋转图上方向、反向观察。核实槽底与两壁的法向、长宽、面积和保留圆弧。断续槽、孔口倒角、圆角、偏心、带锥度或额外孔记录需另核。轴向剖面只用于分析单件，装配图上是否剖开须按对象和画法另定。
- 先按 `slot_on` 确认内孔或外圆。设被开槽圆柱半径为 R，槽宽为 2b，轴线到槽底的距离为 F。跨距为 R + F，对应孔槽 `across_bore_mm` 或轴槽 `across_shaft_mm`。从原圆柱理论母线量的深度为 |F − R|。`junction_projection_mm` 为槽侧与实际圆弧交线相对轴线沿槽深方向的投影 √(R² − b²)，`side_height_mm` 为槽侧实际高度。孔槽实壁比理论深度高，轴槽实壁比理论深度矮。改径后要重新求交线。工序尺寸、公差与轴心偏移仍按路线核算。
- `material` 按每个材料区域给出切面边界与面积。`rear_visible` 单独列出后槽壁交线、两端槽侧及仍在视线内的孔口圆弧。按模型端点与图上端点追线，跨过孔口的投影可能小于孔径。不得把槽口交线当作量取孔径的母线。若有内孔，`minimum_wall_mm` 按实体几何计算，孔槽核对槽底两角至外圆，轴槽核对槽底中央至内孔。无内孔时不报告对孔余厚。此值不含制造误差，也不代表强度合格。
- 加 `--native` 时回到原零件，逐边校验两相邻面及边上三点，再剖开临时实体。核对各块材料的完整轮廓、面积、剩余体积和后方可见边。在同一法向上仍要逐点核实深度，不能把原槽侧壁算成新切面。结果只供复核，不写入图纸或加工参数。

### 直槽与圆凹的中心纵剖

```bat
process.cmd project channel.json --channel-section --front=-Y --up=+Z
process.cmd project channel.json --channel-section --front=-Y --up=+Z --native channel.SLDPRT
```

- 输入一份当前工序的 `inspect` 报告。矩形实心板有一条贯通两端的等深直槽和同侧一个平底圆凹。主视沿槽宽方向，图上竖直方向平行于圆凹轴线。剖切面通过轴线，沿槽长剖开。圆心在两壁之间，允许偏心。圆凹须跨过两壁或位于槽内且比槽深。相切、只跨一壁、附加孔、倒角、圆角、贯穿板底或其他未解释面需单独复核。
- 先查 `opening_side` 和 `cut_plane_depth_mm`。坐标基于图面右、上、朝观察者三个方向，单位为模型毫米。按 `section_boundary` 顺序确定切到的材料，再查 `rear_visible` 的纸面端点、模型端点、曲线类型和两个相邻面。后方可见边不围成剖切材料。换向后 `near_chord_mm` 和 `rear_chord_mm` 对调，不能拿整圆直径代替后壁交线宽度。
- 圆凹跨两壁且较深时，槽底与圆凹侧壁交线在剖后仅显出两小段。圆凹较浅时，后方还可见一段凹底直边。两底平齐时，不在材料边界上重复画线。圆凹完全位于槽内时，后壁连续。输出限于本视向的几何，不能由此判定加工先后或深度标注的起算面。
- 附加 `--native` 时，按源件及相邻面回查每条后方边，在临时实体中去除前半部，核对剩余体积、剖切面积、切面轮廓及保留边的端点、中点和实长。通过朝向和深度共同区分剖切面和原槽壁。`native.rear_edge_lengths_mm` 为保留边实长，`native.rear_projected_lengths_mm` 为对应投影长度。此模式不保存改动，不创建图纸和标注。

### 沿轴查看法兰孔、缺口和空隙

先用本版 `inspect` 分别读取有台肩的来料和本序实体，再按两者共用的坐标系指定观察端。例中从 −Z 端看，图面向上为 +Y。

```text
process.cmd project blank.json cut.json --flange --same-frame --front=-Z --up=+Y
```

- 来料为一个有完整同轴通孔的直台肩回转件。支持本序单独切出的平行圆柱孔与从外缘打开的圆柱缺口。两道法兰之间可能有细轴颈。先核实原有半径和端面，再读取每条实边的圆心、半径、两端、中点、转角和相邻面。按实际弧段展开孔壁，校验各层材料、交线、表面积及前后体积差。没有这些记录须重新读取。
- `stations` 按实际孔心和直径分组。投影坐标 `center_uv_mm` 用指定方向的图面右、上两轴表示，原点沿用模型原点。`layers` 从观察端排序，`depth_mm` 从这一端的最外端面量起。整圈孔壁记作 `full`，外缘缺口为 `open`，原来就没有材料为 `air`，投影范围内仍有材料未切为 `uncut`。缺口列出本层真实圆柱面及夹角。反向观察时层序和坐标随之变换。
- `full_spans_mm` 只合并轴向紧邻且连续完整的圆柱段，`full_length_mm` 为这些段的长度之和。`cut_length_mm` 同时包含切出开口的长度。假设两段完整壁为 0～6 和 20～30 mm，合计 16 mm。若后一层从圆周边缘敞开，完整壁只剩 6 mm，两层实际去料的轴向长度仍为 16 mm。第一次至最后一次接触材料的跨度、刀具行程和有效孔深须分别核实。
- `open` 只描述实际开口。图上明确要求的缺口、从另一端钻通时误切出的槽须结合本件加工要求判别。看见整圆不能据此断定实际入刀端。在 `access` 中按完整台肩提出的 `flange_exit` 检查仍要求整圆。此处不推断加工顺序、夹具、孔深标注或合格性。
- 不接受相切或无法可靠区分的边界、相交或同轴改径的多孔、影响中心孔的切除、孔向导、斜面、圆角及钻尖。超出范围时另核。只读分析不生成工程图。使用 `--native` 的原生核对另见适用结构的说明。

### 同轴通孔件的轴向半剖

```bat
process.cmd project turned.json --half-section right --front=+Z --up=+Y
process.cmd project turned.json --half-section right --front=+Z --up=+Y --native turned.SLDPRT
```

- 用当前 `inspect` 提取单实体通孔件。实面必须由完整同轴圆边组成，轴向每一段只有一层材料。可包含内外台肩、锥面、内槽以及与端面和圆柱相切的四分之一圆弧。偏心、侧孔、盲底、键槽、断续边、孔向导记录、圆角处壁厚存疑或附加实体均停下复核。
- 先指定主视观察端与图上方向。轴线竖直时选 `left` 或 `right` 指定图上剖开的一半，水平时选 `top` 或 `bottom`。从轴端观察时不能作此纵剖。输入一个零件，不组合其他投影模式。
- 图上坐标用模型毫米，原点和方向随装夹投影。沿 `section_boundary` 顺次追踪材料边界，每段有实面摘要。圆弧保留圆心和半径。分界 `divider` 用对称中心线表达，不把它加入材料轮廓。孔内台肩从两条实测圆边之间取截面，后方可见部分 `rear_visible` 自轴线延至小口。未剖侧保留外形 `exterior` 和可见轮廓 `outer_rims`。圆角与圆柱相切处不额外补台肩线。
- `section_area_mm2` 只包括剖开一半的材料。先逐面核对相邻关系和面积，再核对完整回转体的体积、表面积。加 `--native` 后，将模型只读重开。核实摘要、配置和剖切方案，在独立的未保存空白零件中建切块，只对两个临时实体副本切除近侧四分之一。再核对剩余体积、两切面的法向、面积以及每条边的两端、中点、长度和圆弧参数。报告中的 `geometry_checked` 仅指几何通过。该命令不保存切块、不创建工程图或标注，也不决定剖面线排布和工序要求。

### 矩形件交叉孔

来料为六平面矩形件，已有一个轴向直通圆孔。本序在与它垂直的方向上增加一个有整圆入口的直孔，两轴须相交。用当前版本的 `inspect` 重新读取两件。可先单独查本序的六向投影。

```bat
process.cmd project after.json --front=+Y --up=+Z --bores
```

以下为自建试件示例，尺寸单位为 mm。来料的 Z 向通孔直径 20，沿 +Y 面朝内新增直径 14 的孔，其轴心的 X、Z 坐标分别为 0、17。沿孔轴以外的两个模型轴按 X、Y、Z 的顺序填写 `xy`。装夹面仅代表此例的输入。

```json
{
  "units":"mm",
  "planes":{"top":"+Z","base":"-Z","front":"+Y","back":"-Y","side":"-X","clampside":"+X"},
  "stock":{
    "base":{"kind":"plane"},
    "top":{"kind":"plane","from":"base","size":[40,40]},
    "front":{"kind":"plane"},
    "back":{"kind":"plane","from":"front","size":[52,52]},
    "side":{"kind":"plane"},
    "clampside":{"kind":"plane","from":"side","size":[72,72]},
    "b0":{"kind":"hole","diameter":[20,20],"end":"through","entry":"top","xy":[0,0]}
  },
  "operations":[{
    "id":"OP20","locate":["base","back","side"],"clamp":["clampside"],
    "inspect_from":["base","side"],"setup_view":{"front":"+Y","up":"+Z"},
    "steps":[{"feature":"b1","entry":"front","method":"cross_bore","intersects":"b0","diameter":[14,14],"end":"into_bore","xy":[0,17]}]
  }]
}
```

- 每序单列一个 `cross_bore`，`intersects` 指向原通孔。`into_bore` 表示全径交到原孔为止，远面没有开口，要求新孔最大直径不大于原孔最小直径。`through` 表示穿过工件，在相对端面也有完整孔口。仅靠两个出口无法判定从哪侧加工，`entry` 由工序指定。
- 先核实原孔直径、轴心、两端开口及外形。逐条检查相贯边的两侧孔壁、参数端点、采样和轴截面交点。沿两孔公共法向看，等径正交时对照半椭圆的直线投影。异径正交时用大小半径 R、r 求曲线顶点到中心的距离 √(R²−r²)，近等径也按曲线复核。与实际轴线偏置、断边、缺失孔口或装夹可能干涉的情形分开处理。
- 原生待审图检查各孔的正视圆边及内部相贯线的分支、细虚线和覆盖范围。显示折线允许的偏差仅用于检查软件显示，不能放宽实体或工艺公差。明确指定高亮时只改变本序入口圆边。工件交通不证明刀尖、全径行程、对壁避让或夹具让刀已核清。`tool_travel_verified` 维持为 `false`，不产生孔深或放行结论。

## 本序加工边

工序可选 `"highlight":"red_thick"`。只在当前待审工作图的指定投影内改变本序原生边和轮廓的线色、线宽。未指定时沿用原显示。该选项仅适合已有工艺依据的显示方案和试件验证。用户未确认颜色时保持默认。

- 钻孔、镗孔、铰孔、内圆磨削和直通孔涂覆选实际入口边。已有直通键槽时选保留的内圆弧。单层平底沉孔选外口及环形台肩的内边。新插槽仅选四周轮廓中属于本序的两个侧边和槽底边。外圆车削、外圆磨削和外圆涂覆须在工序给出 `shaft_view`，取 `planes` 中轴线方向的端面名，如 `"shaft_view":"top"`，只选该端外圆与实端面的交边。
- 以本序模型和配置为准，验证整组目标唯一后才设置。读回轮廓时逐一核对原生边的三维端点或圆心、直径、圆弧范围、入口深度和两侧邻面。比对所有视图中具有该颜色或线宽的实体，发现未保存、额外边、视图错配或模板样式冲突时不登记为通过。
- 线宽用 SOLIDWORKS 的 `swLW_THICK2` 档，实际打印宽度取决于文档。该选项只指出本序切削边界，不能代替确定剖切方案、定位、夹紧、尺寸、公差、表面质量或审批。

## 指定方向的定位误差

可在工序内用 `location_errors` 分别核对不同尺寸。下例中在外圆上用 V 形块支承，孔的位置从同一外圆的负向母线量取。第二项以通孔上固定方向贴靠的圆销定位。各项独立，按实际装夹选择。

```text
"location_errors": {
  "height": {"work":"cross", "on":"od", "datum":"od", "point":"minus",
             "locator":"vee", "included_deg":90, "direction_deg":0},
  "offset": {"work":"slot", "on":"pilot", "datum":"pilot", "point":"axis",
             "locator":"seated_pin", "pin_diameter":[11.94,11.98],
             "direction_deg":30, "max_variation":0.05}
}
```

- `work` 取本序加工要素，`on` 取本序来料的定位要素，`datum` 取量取所依的来料圆柱。`point` 中 `axis` 为轴线，`minus` 和 `plus` 为沿量取正方向的负、正侧母线。两要素不同时，核对平行轴向，必须另给 `axis_span` 表示沿量取方向的相对轴位全变动量。两轴在图上同心也不能默认为零。
- `vee` 按理想对称外圆支承。夹角为 α，`direction_deg` 为从 V 形块顶点朝开口的对称线与量取正方向的夹角 θ。轴心投影取 D cos θ / (2 sin(α/2))。同一外圆母线的 ±D/2 与该项共用一个直径变量，合并后再取极值。
- 同一块已测 V 形块用一个实际 `included_deg`。比较多个夹具时可给夹角区间，如 `[89.5,90.5]`。程序对夹角和直径的组合取极值。支承两侧不对称或角平分线也变化时须另作分析。
- `free_pin` 为任意边接触，不给方向角。`seated_pin` 按确定的孔心偏移方向与量取正方向的夹角取单边间隙的投影。两者都须给销径区间，使用单根实测销时可给相等上下限。只检查完整单层通孔。已有一圆一菱时，圆销径和配合方式必须一致。
- 圆销处的 `axis_projection` 只计孔轴相对销轴沿指定方向的投影。`minimum` 和 `maximum` 是有符号的极限位置，`peak_abs` 为相对销轴的最大绝对偏移，`span` 为两个极限位置之差。可用 `max_axis_offset` 单独限制绝对偏移。该值不含异轴和母线误差。
- 示例中若另取孔径 30 至 30.021、销径 29.980 至 29.993 mm，沿贴靠方向投影，极限位置为 0.0035 至 0.0205 mm，全幅为 0.017 mm。若固定使用一根实测 29.980 mm 的销，全幅变为 0.0105 mm，但最大绝对偏移仍为 0.0205 mm。
- `variation` 是上述理想条件下横截面内平移分量的全变动量。只在给了本分量限额 `max_variation` 时判限。三角投影为近似值时标记 `estimated_trig`，以内部精度比较，贴近限值时转人工复核。量取方向、角平分线和顶点保持不变。装夹转角在远端产生的位移、支承误差、夹紧变形和切削误差须另算。单项满足不能代替整项工序能力评定。

## 极值法

```json
{
  "terms":[["cut",1],["after",0.5],["before",-0.5]],
  "ranges":{"before":[24.7,24.8],"after":[25,25.04]},
  "target":[28,28.2],
  "solve":"cut",
  "reported":{
    "basis":"演算用工序卡",
    "component":[27.92,28.01],
    "closed":[28.02,28.18],
    "meets_target":true
  }
}
```

`terms` 中每一项是量名和有符号系数。同一个量复用同名，合并系数后计算。独立误差用不同名称。给全所有 `ranges` 时正算封闭环，可加 `target` 检查是否落在许可范围。只缺一个组成环时用 `solve` 反求满足整个目标的允许区间。结果以精确十进制文本或分数显示，不能直接四舍五入放宽上下限。该例可用区间为 27.90 至 28.03 mm。反算时可给正值 `increment` 指定数值步距。`permitted` 保留数学允许区间，`on_grid` 给出按步距向内收紧的区间，`closed` 用收紧后的值回代。区间内不存在满足步距的数值时返回不可行。仅剩一个数值也不证明设备有达到零公差的能力。统计法、非线性及角度链另行评审。

### 核对工序卡或计算书

- `lower_margin` 等于复算下限减目标下限，`upper_margin` 等于目标上限减复算上限。负值表示该端超出。即使 `budget` 为正，仍需核对公差带的位置。
- 可在 `reported` 中给出资料出处 `basis`、原载封闭环极限 `closed` 和原结论 `meets_target`。正算在 `ranges` 提供组成环，反算在 `reported.component` 给出资料中的待求环区间。端点保持原单位和符号。对缺少极限的数据不作结论。
- 上例的原载范围比允许范围窄，代回后的 `reported.recomputed_closed` 为 28.02～28.18 mm。若把 `component` 的上限改为 28.04 mm，实际封闭环上限为 28.21 mm，超出 0.01 mm。程序保留原数值，另列 `closed_matches` 及 `decision_matches`。物理范围、原载结论或步距不符都会暂停，`calculated_feasible` 保留原链自身的可行性。
- 在工序 `chains` 中也可核对资料。用 `bind` 指向实际工序前后的孔、轴、键槽等。图与文字有冲突时分别核算，查清生效依据前不合并为加工要求。不得依据单个模型或单件读数推断整批公差。

## 间接测量与单件复核

换测量基准后，整批保证区间外的读数可能仍对应合格的设计尺寸。用 `recheck` 把间接读数与同一件的其余实测量合并，不改变整批工序公差。下面设设计要求为总长减去量具读数，单位均为 mm。

```json
{
  "terms":[["overall",1],["gage",-1]],
  "target":[4.90,5.10],
  "ranges":{"overall":[24.95,25.05]},
  "indirect":"gage",
  "readings":{"gage":[20.12,20.12],"overall":[25.02,25.03]}
}
```

- `ranges` 仅填间接量之外的所有组成环的已知范围。`readings` 至少含间接量，按同件的测量依据填上下限，已知精确值可填两次相同值。不同测量共用的量保持同名。只有实测依据支持精确值时才取零宽区间。
- 整批 `batch.guaranteed` 是 19.95 至 20.05。该区间内任一数值都能在其他组成环的全部允许组合下满足目标。若不存在这样的区间则为 `null`。`batch.possible` 是 19.85 至 20.15，仅表示存在能满足目标的组合。两区间均含端点。
- 仅测得 20.12 时，`closed` 为 4.83 至 4.93，结论为 `remeasure`。按 `further_checks`，若总长复测范围完全落在 25.02 至 25.05 内，该链可以满足目标。每个复测范围只针对单独收紧这一项、其余范围保持不变的情况。
- 加入示例中的同件总长后，`closed` 为 4.90 至 4.91，`finding` 为 `within_target`。全区间与目标无交集时为 `outside_target`。两区间仅在边界相触且仍存在超限可能时保留复测。若其他实测量超出原范围，`conflicts` 单列并暂缓，不截去超出部分。所有结果仅用于复核该尺寸链，不能据此报废、放行或放宽工序控制。

## 尺寸链的统计估计

```json
{
  "terms":[["Y",1],["X",-1]],
  "ranges":{"X":[11.8,12.2],"Y":[39.4,40.6]},
  "statistics":{
    "variables":{"X":{"mean":12,"sigma":0.05},"Y":{"mean":40,"sigma":0.12}},
    "half_width_sigma":3,
    "independent":true
  }
}
```

用 `chain` 正算。各组成环需给出同一单位的实测均值与标准差，不从公差等级或上下偏差推测分布。示例的单侧倍数为 3，全宽为 6 倍标准差，结果均值 28 mm、标准差 0.13 mm。估计范围 27.61 至 28.39 mm，极限范围 27.2 至 28.8 mm。即使前者落在要求内，`target` 仍按后者判断。

- 每个量先合并有符号系数。独立性已知时明确给 `independent`。有相关性时删除该项，提供 `"correlations":[["X","Y",0.6]]`。每对不同量应给一次，包含零相关项。程序核对相关矩阵半正定。正相关在两项相减时减小方差，在两项相加时增大方差。
- `mean` 和 `variance` 保留确值，方差单位为 mm²。`sigma_bounds` 是标准差的数值包围区间。`rounded_outward` 指平方根无法写为有理数时使用了上界。`interval` 仅用于分析波动，未给分布时不计算合格率。
- 只有统计量时可省 `ranges`，输出 `estimate_only`，不可给 `target` 或反算 `solve`。保证全数互换仍按极限法执行。不把统计假设用于签发图纸。
- 直肩阶梯轴与轴套的 `distances` 单项也可加 `statistics`。量名沿用该项 `terms` 中未抵消的名称，`stock` 指棒料长度，`1.2` 指第一序第二工步的轴向尺寸。它们只在本条路线有效，变更工序时需重新核对。

在上述算例另给 `"target":[27.48,28.52]`，在 `statistics` 里加 `"capability":{"stable":true,"normal":true,"independent_samples":true,"subgroup_size":4}` 时，可单独复核封闭环的过程能力。

- `stable`、`normal`、`independent_samples` 分别表示已有依据支持过程稳定、封闭环尺寸近似正态和各次取样独立。它们与同一件中各组成环之间的相关性是两回事。没有证据就不填这组能力分析。前提不满足或方差为零时，不报告指数。
- 双侧规格只取 `target`。按单件标准差算 Cp、下侧 Cpl、上侧 Cpu 和两侧较小值 Cpk，保留均值相对规格中心的有符号偏移。超出一侧规格时 Cpk 可为负。各指标的两个端点只包围数值计算结果，未包括抽样误差和量具不确定度。
- 选给 `subgroup_size` 时，按已提供的过程标准差 σ 和固定样本数 n，以过程均值为中心另算均值图的三倍标准误控制限。单侧距离为 3σ/√n。例中 Cp、Cpk 均为 4/3，均值图控制限为 27.805 至 28.195 mm。按原极限仍不能保证全数互换。`half_width_sigma` 只控制前述波动区间。能力指标与均值图均不写入图样，不判定单件是否合格。

## 正弦规垫块高差

用 `process.cmd fit sine.json` 在装夹方案已知时计算两端垫块的高度差。下面用一条母线直接贴放外锥，沿另一条母线找平。

```json
{
  "method": "sine_bar", "reference": "cone_generator",
  "roller_spacing_mm": [130, 130], "taper_ratio": [2, 5],
  "stack_difference_mm": [49.999, 50.001], "max_error_mm": 0.001
}
```

- `roller_spacing_mm` 是两滚柱中心距的下限和上限。假设滚柱等径、两端由同一平面起算。高差等于中心距乘正弦规倾角的正弦。低端也垫块时，须从高端垫块高度减去低端高度。不得用正弦规外形长度或工件锥长代替中心距。
- `cone_generator` 取全锥角。`cone_axis` 用于工件轴线已由夹具保持与规面平行、沿母线找平的情形，取半锥角。`taper_ratio` 为直径差与轴向距离之比，写作两项正数 [分子, 分母]。也可删去该比值，分别给出 `large_diameter_mm`、`small_diameter_mm`、`axial_length_mm` 三组上下限。由直径差除以两倍轴向距离得到半角正切。示例中半角正切为 1/5，全角正弦为 5/13，理论高差为 50 mm。
- 单面斜度用 `plane_slope` 与 `slope_ratio` [高差, 水平距离]。已明确规面相对平台的设置角时用 `setting_angle` 与 `angle_deg` [最小角, 最大角]。计算范围为 0° 至小于 90°，实际可用范围按量具和夹具核实。V 形块承托锥面时另算规面设置角，不能直接套母线或轴线布置。
- 可选 `stack_difference_mm` 为实际高差范围。`stack_error_mm` 取实际值减理论值，正值表示垫高。只有给出允许绝对误差 `max_error_mm` 才校核全部独立组合是否满足，不能保证则为 `hold`。各输入区间表示独立变化，输出高差端点向外包围，判定用舍入前的界。计算不核实接触、量具校准、指示表读数或工件合格性。

## 孔轴直径配合

### 单独核实一个孔或轴

已有明确的公称尺寸、公差带和适用版次时，用 `process.cmd fit zone.json` 单独查表。无需补造配对件或间隙。下面是一个轴的查表与复核示例。

```json
{
  "method": "zone", "role": "shaft", "nominal": 36,
  "table": {"reference": "GB/T 1800.2-2020 表 23", "zone": "js7"},
  "limits_mm": [35.9875, 36.0125]
}
```

- `role` 用 `hole` 或 `shaft`。`JS` 与 `js` 分别按表 7 和表 23，公差带对称于零线。上例的全宽为 25 μm，两端相对公称尺寸各偏 12.5 μm。不要把 `j`、`J` 当成 `js`、`JS`。
- 只查表可省去 `limits_mm` 和 `deviations_um`。此时 `reference_only` 表示已取得表中范围，没有验证外来数值。若另有摘录的分段，在 `table` 同时写入 `over` 和 `through`。
- 核对原有尺寸时，`supplied` 保留输入的尺寸和偏差，`table.expected_limits_mm` 和 `table.expected_deviations_um` 是查表结果。版次、表号、分段或偏差不符以及不在支持范围时单项核对暂停。不得用查到的数值覆盖原图，也不能据此放行。

### 孔与轴的配合

用 `process.cmd fit fit.json` 复算明确给出的孔径与轴径极限。统一按孔径减轴径记录有符号差，负值表示过盈。下例的配合要求为演算数据。

```json
{
  "method": "limits",
  "nominal": 34,
  "hole": {
    "deviations_um": [0, 25],
    "table": {"reference": "示例图样 B 版所附公差表", "zone": "H7", "over": 30, "through": 50}
  },
  "shaft": {"limits_mm": [33.965, 33.981]},
  "target_mm": [0.015, 0.065],
  "reported_gap_mm": [0.019, 0.060]
}
```

- `nominal` 为共同公称尺寸，单位 mm。孔和轴分别给出极限尺寸 `limits_mm` 或相对公称尺寸的极限偏差 `deviations_um`，从小到大排列。两者同时给出时，换算后须一致。
- 可在任一方附上所用表的出处及版本、代号、尺寸分段。检查 `over < nominal ≤ through`、孔轴大小写及部分代号的偏差方向。
- 明确填写 `reference` 为 `GB/T 1800.2-2020`，可附表号，如 `GB/T 1800.2-2020 表 6`。在 0 < 公称尺寸 ≤ 500 mm 范围，核对孔 H、JS、K、M、N、P 和轴 f、g、h、js、k、m、n、p 的 5 至 8 级，检查分段、表号和上下偏差。核对相符的一侧标记 `table_values_verified: true`。其他版次、来源、代号或范围保留为未核表值。
- 250 < 公称尺寸 ≤ 315 mm 的 M6 孔按 [GB/T 1800.1 表 2 脚注 b](https://hnjdviewfile.36ve.com/files/59/course/7a577079-e820-3cef-a5ff-7087a5f4901d/resource/435fb34d98fadc44bf710adcf901b695.pdf#page=22)取上偏差 −9 μm。超过 50 mm 的 m8、n8 轴在表 25 中为空格，引用这两格时返回 `conflict`，不推算数值。M8、N8 孔另查表 9。
- 分段包含公称尺寸但与表不符、表号或偏差不符时，`check` 为 `conflict`。保留所给值计算的 `gap_um` 及各侧的 `expected_deviations_um`，双方都能查表时另列 `reference_gap_um`，暂停判定。工序中的同类冲突也须先解决。程序不自动指定版本、改写图样或选配。
- 最小差用最小孔减最大轴，最大差用最大孔减最小轴。例中为 19～60 μm。可用 `reported_gap_mm` 对照原资料的结果。两端颠倒或数值不符时保留所报值和复算值，暂停判定。
- `target_mm` 是要求区间。两端余量分别为 0.004 和 0.005 mm，总带宽有余仍需两端都能满足。反算的 `permitted_lower_deviations_um` 假定另一方不变、本方公差带宽度不变。本例只调整轴时允许下偏差 −40～−31 μm。孔和轴的反算结果不能同时套用，也不表示存在对应的标准代号。
- 默认只核对直径。尺寸最大实体极限不等于实际作用尺寸。形状、轴线相对位置、有效长度和材料要求需另核。温度影响按下节单独给定。

### 工作温度下的直径差

在 `limits` 或工序的每个 `diameter_fits` 项中可增设 `thermal`。以下是虚构算例，参考温度下的孔径为 40.010～40.020 mm，轴径为 39.940～39.950 mm。

```json
{
  "method": "limits", "nominal": 40,
  "hole": {"limits_mm": [40.010, 40.020]},
  "shaft": {"limits_mm": [39.940, 39.950]},
  "thermal": {
    "model": "free_linear", "reference_c": 20,
    "basis": "演算用平均线膨胀系数，两件各自均温且可自由变形",
    "hole": {"alpha_um_per_m_k": 10, "temperature_c": [80, 80]},
    "shaft": {"alpha_um_per_m_k": 20, "temperature_c": [100, 100]},
    "target_mm": [0.010, 0.041]
  }
}
```

- `reference_c` 为所给直径对应的参考温度，温度用 ℃，系数用 μm/(m·K)。`basis` 说明两件材料、系数来源与适用温区、均温和自由变形依据。系数必须适用于给出的整个区间。不能从牌号猜测或自动填入温度。
- 两件始终同温时，删去孔、轴内各自的温度，在 `thermal` 内给一个共用 `temperature_c` 区间。各自给区间表示允许独立组合，定值时将上下限填成相同值。其他关联方式、温度梯度、受力或相互约束的尺寸变化另核。
- 各个极限直径分别乘以 `1 + α × (T − Tref) / 1000000`。共温取两个端点，独立温度取四个组合。输出 `thermal.minimum` 和 `thermal.maximum` 记录产生最小、最大差值的实际温度组合及自由直径。例中参考孔轴差为 60～80 μm，温变后为 20.086～40.108 μm，在给定范围内。若把工作上限收紧到 0.040 mm，会超出 0.108 μm，不能提前取整判合格。
- 外层 `target_mm` 限定参考温度下的直径差，内层只限定工况，两者分别核对。未填内层目标时只计算，`target_checked` 为假。若有目标，`permitted_reference_diameter` 分别固定配对件全范围反算本件参考直径。保留精确分数，`whole_micron_limits_mm` 仅示意按整微米向内取值的范围。某侧为 `null` 表示无解，单独 `min_mm` 为 `null` 时只需严格大于零，整微米范围为 `null` 时无整微米值可选。两侧不能同时调。
- 工序核对本序区间，另有图样要求时核对整条公差带，`stage` 和 `sequence` 读回模型后再按本件直径复核 `model_thermal`。抽样数据、圆销定位及原表核对仍对应参考温度。模型直径不代替实测。该结果无法判断接触压力、变形、装配可行性或安全温度。

### 独立定心后的圆销角向定位

仅在 `fit` 的 `limits` 输入中，已知工件轴线由其他定位元件精确定心，孔、销轴线平行，且各项误差独立时，可把 `hole` 当作偏心孔、`shaft` 当作角向定位圆销。另给以下字段。示例数值只为说明。

```text
"angular_locator": {
  "mode":"fixed_round",
  "work_radius_mm":[50,50.003],
  "pin_radius_mm":[50,50],
  "datum_error_arcmin":[-2,2],
  "allowed_error_arcmin":[-6,6],
  "max_span_arcmin":10
}
```

- 两个半径均从定心轴起算，分别到孔心和销心。`fixed_round` 中的销心半径范围为固定销的位置极限，必须每种组合都能装入。`radial_slide` 中同一字段表示可自由调整的径向行程，逐件可在行程内选点，滑动方向须通过定心轴。不要把制造偏差当成浮动量。定心误差、销的切向游隙、削边销、压紧后单侧接触或其他约束需另算。
- 先以最小孔轴直径差的一半对照最不利径向错位。不能保证装入时不报角向结果。通过后按最大单边间隙，在两段半径范围内用余弦定理求两半径的最大夹角。核对端点和区间内相切的位置。单侧角度给包围区间，双侧游动及总变动量取保守上界。最大单边间隙须小于两段的最小半径。
- `datum_error_arcmin` 是已换算到被控方向、由基准不同等引入的有符号误差范围，单位为角分，未含本销的游动。按同一零位展开，不跨周取模。将它叠加双侧游动后，分别核对可选的有符号允许区间 `allowed_error_arcmin` 和全变动量限额 `max_span_arcmin`。仅在有明确分配依据时填限额。计算不替代夹具实测或工艺批准。

### 从本序成形直径核对配对件

在工序中按配合名称给出 `diameter_fits`。例如磨削后的 `od` 是外圆，须提供配对孔的范围。内孔应提供配对轴。工步完成后的实际工序区间来自本序状态，包括均匀涂覆和磨削的直径变化。

```text
"diameter_fits": {
  "journal": {
    "feature":"od", "nominal":65,
    "hole":{"deviations_um":[40,50]},
    "target_mm":[0.010,0.030]
  }
}
```

若给出本方图样公差带，程序同时检查工序范围是否处于该带内、整组图样极限是否满足要求。未给本方公差带时，只按工序区间核算。`stage` 和 `sequence` 还用本件模型直径及配对件的完整范围复算 `model_fit`。保留整批极限，配对件未被实测。螺纹、复合孔及锥面需另核实际配合段。

## 冲裁刃口尺寸与间隙

在 `strip` 确认本序实际切边后，用 `process.cmd fit die.json` 单独核算一个法向尺寸。先从制件图取极限 `work`，明确保留材料及尺寸两端。落料 `blank` 以凹模为基准件，冲孔 `pierce` 以凸模为基准件。下例为虚构的圆孔配作数据，所有长度用 mm。

```json
{
  "method":"die_span", "basis":"试算孔 H，按给定制造条件和本件测量范围",
  "operation":"pierce", "work":[8,8.16], "endpoints":"diameter",
  "master_tolerance":0.018, "wear_fraction":0.75,
  "clearance":{"per_side":[0.025,0.035]}, "max_offset":0.002,
  "manufacture":"matched", "master_reading":[8.107,8.110],
  "mate_tolerance":0.008
}
```

- `basis` 标明尺寸和依据。真实圆直径用 `diameter`。其余按坐标从小到大输入两端。保留材料朝外的法向与测量方向一致用 `+`，相反用 `-`。仅均匀磨损时保持不动的中心才用 `center`。两端必须可按法向平移，斜边投影、不均匀磨损、拐角圆弧过渡须另核。
- 将三个方向按 +1、−1、0 处理，后端减前端得 `wear_coefficient`。例如落料外宽 `["-","+"]` 增大，槽宽 `["+","-"]` 减小，外缘到稳定中心 `["-","center"]` 只变一侧。系数为零时只给方法、依据、工序、制件极限、两端和 `master_tolerance`。以制件中值对称分配制造公差，无法单凭这个尺寸判断刃口间隙。
- 制造公差输入**全宽**。尺寸增大时从制件上限减去 `wear_fraction` 倍制件公差，向上分配基准件制造公差。减小时从下限加起，向下分配。系数、制造等级和间隙须有工艺依据。`wear_to_work_limit` 只描述该尺寸达到制件极限前的最小法向退让余量，不能用于预测寿命或放宽初始间隙。
- `clearance` 在单边 `per_side` 和两倍单边 `two_sides` 中选一项。`max_offset` 是单边间隙另需预留的双向偏差上界，例如已核实的相对偏心上界。理想对中明确填 0。按基准件与配件之差除以有符号的磨损系数，再计入该偏差。每条对应刃边的统一偏置假设及实际位置仍须核实。
- 独立加工 `independent` 取基准件全制造区间。配作 `matched` 按 `master_reading` 实测区间含测量不确定度核算，缺测或测值越界则暂停。`permitted_mate` 是按极值反算的配件允许范围。指定 `mate_tolerance` 时从最小允许间隙侧排入全宽，也可改给 `mate_limits` 校核一组已有极限。两项都省略时只反算，不判定配件。`gap_checked` 表示已核算一组配件极限，仍需看 `status` 和 `reason`。

上例凸模制造范围为 8.102～8.120，按本件测量得到凹模允许范围 8.164～8.173。放入 0.008 的制造公差后，单边间隙极值为 0.025 和 0.0345。独立加工时用凸模全公差重新核算。同名义值的齿宽、槽宽、中心距须分开处理。此检查不验证空间轮廓、整套模具装配、回弹和冲裁质量。

## 尺寸抽样与历史控制限

`process.cmd fit samples.json` 按原始顺序检查毫米读数。下例为虚构尺寸。四组的均值均为 20 mm，单件上下限为 19.98 和 20.02 mm。

```json
{
  "method":"samples",
  "groups_mm":[[19.99,20.01],[19.98,20.02],[20.01,19.99],[19.98,20.02]],
  "limits_mm":[19.98,20.02],
  "reported":{"means_mm":[20,20,20,20],"ranges_mm":[0.02,0.04,0.02,0.04],"resolution_mm":0.01}
}
```

- 每组 2 至 10 个观测且各组等大时，用 `groups_mm` 核对均值图与极差图。连续单件用 `individuals_mm` 核对单值图与相邻两件的移动极差图。移动极差记在后一个读数处。组号、件号从 1 起算。不得重新排列数值或把一件模型当多件实测。
- 不给 `limits_mm` 时，`outside_spec` 为 `null`。有规格时，列出每一处越界的组号、件号、方向和超出量。正好在界上不计越界。此处只比较读数，尚未计入测量不确定度、抽样接收方案或量具适用性。
- 可给 `reported` 中的均值、极差或两者。按报数步距核对每个值是否可能由原读数就近取整得到，半步相等时允许两端。计算始终使用原读数。记录矛盾与实际超差分列。
- 初步估计至少需要两组或两个单值。极差法的标准差用平均极差除以 d₂，单值的移动极差按两件查表。均值的标准误除以组大小的平方根。仅核对三倍标准差以外的点和超出 D₃、D₄ 所定界限的极差。平均极差为零时单列待查。无信号不能证明过程稳定。
- 有经确认的历史基准时，另加 `"baseline":{"reference":"试切批次 A","subgroup_size":2,"center_mm":20,"mean_range_mm":0.03,"tail_mm":[20.001]}`。按原基准判本次数据，禁止把新点并入后再定界。组大小须一致。已知前后连续时可给最多七个紧邻的历史均值或单值 `tail_mm`，按从早到晚排列。单值首项仅在有前一读数时计算跨批移动极差。
- 明确采用附加判异规则时加 `"weco":true`。在同一侧检查连续 3 点中至少 2 点越过 2σ、5 点中至少 4 点越过 1σ 以及连续 8 点偏离中心线。这里的 σ 随单值或组均值调整。只报在本批终止的完整窗口。增用规则会增加误报。
- `screening` 保留所用系数。极差法的均值控制限按 d₂ 公式计算，另与直接查 A₂ 表比较。极差按 NIST 表计算，另核 MIT 表中不同的 D₄。判断受表值精度影响时列出 `mean_sensitive`、`range_sensitive`。需复核原始记录、舍入和现场选用的表。
- 单独估算当前过程能力时，提供双侧规格、原始样本及 `"capability":{"stable":true,"normal":true,"independent_samples":true,"sufficient_data":true}`。各项由使用方按实际证据填写。未满足、原表有疑点或出现控制图信号时不报指数。能力使用单件标准差。不能用旧的控制界限计算本次样本能力。
- 在 `limits` 配合或工序的单个 `diameter_fits` 项中，可加 `"samples":{"role":"shaft","individuals_mm":[65.024,65.026,65.025]}`，内孔改为 `hole`。直接使用对应直径范围，不另给抽样规格。保留按样本实际极值和配对件完整公差带得到的 `observed_fit`，与整批极限和 `model_fit` 分开。读数超差、有判异信号或表值冲突时留待复核，不据此改图或签发。

### 按样本标准差复核

对同一特性、相同条件下的等大子组，明确选用 `"chart":"Xbar-S"`。组内至少两件。下例演示如何从经核实的等大历史子组判别新点，数值只供演算。

```json
{
  "method":"samples","chart":"Xbar-S",
  "baseline":{"reference":"试切记录 B","subgroup_size":3,
              "means_mm":[9.99,10,10.01],"std_mm":[0.009,0.010,0.011]},
  "groups_mm":[[9.99,10,10.01],[9.98,10,10.02]],
  "reported":{"std_mm":[0.01,0.02],"resolution_mm":0.001},
  "reported_limits":{"mean_mm":[9.980,10.020],"std_mm":[0,0.026],"resolution_mm":0.001}
}
```

- 样本方差按组内偏差平方和除以 n−1 计算。用各组标准差的算术平均值除以 c₄ 估计单件标准差。适用前提包括独立观测和近似正态，需另查量具、工序分组和分布。这里的双端点只包围计算误差。标准差图的负下限取零。原始极差仍列出，但不拿它替代标准差。
- 没有原始历史读数时，按例子逐组给出 `means_mm` 和 `std_mm`，或给 `center_mm` 和 `mean_std_mm` 两个历史平均值。均值极差图对应使用 `ranges_mm` 或 `mean_range_mm`。这些数据仅作历史基准，不算进本次样本，也不自动接续连续点规则。只有紧邻的历史数据才另给 `tail_mm`。历史汇总已舍入时须另核原始精度。
- `reported` 比较从新读数复算的各组统计量。`reported_limits` 单独核对原表控制限，按原表标明的下限、上限排列，均值或单值用 `mean_mm`，标准差用 `std_mm`，极差或移动极差用 `range_mm`。上下限反写时原样报告 `reversed_limits`，不调换后直接放过。系数表或舍入差异同样要复核。
- 输出按组号分别列 `mean_signals`、`std_signals`。若计算区间跨越判断边界，或 A₃、B₃、B₄ 保留三位小数会改变判断，列入 `mean_sensitive` 或 `std_sensitive`。连续点判断接近计算边界时另列 `zone_sensitive`。这些信号只用于复核过程。

## 逐件修配或选择垫片

`fit` 的 `repair` 与 `shims` 分别用于已明确采用逐件修配或按实测空位选择垫片的装配工艺。按 `chain` 的写法提供 `terms`、`target` 和除调整件之外的 `ranges`。`link` 指定唯一调整件。其他环按相互独立的极限计算。以下为虚构示例。

```json
{
  "method":"repair", "link":"pad",
  "terms":[["pad",1],["ref",-1]],
  "ranges":{"ref":[80,80.12]}, "target":[0.02,0.05],
  "width":0.09, "min_removal":0.06, "max_removal":0.24
}
```

`repair` 只支持去料使该环长度减小。合并后的系数为 +1 时封闭环减小，为 −1 时封闭环增大。给出最低去料量 `min_removal`，并在修前公差总宽 `width` 与现有修前区间 `stock` 中选一项。前者反算能满足要求的最低备料区间，后者核对现有备料。若指定 `max_removal`，还会核对可用去料量。示例的修前区间为 80.20 至 80.29 mm，逐件测量后至少去掉 0.06 mm，最不利组合需要 0.24 mm。`after` 以每件只去除必要材料为前提。仍须核实剩余壁厚、接触质量、刮研条件与测量能力。

```json
{
  "method":"shims", "link":"ring",
  "terms":[["seat",1],["gear",-1],["ring",-1]],
  "ranges":{"seat":[60,60.14],"gear":[52.9,53]},
  "target":[0.04,0.14], "width":0.03
}
```

`shims` 只支持厚度增加使间隙减小的单片垫片。按片厚总公差 `width` 推算等公差分组，或以 `groups` 直接提供各组的片厚区间并校核。每组的 `accepts` 是选该组内任一片都能合格的空位范围。先求这些范围的并集，再与装配前的空位区间比较。不能漏掉中间空档。示例有 0.24 mm 的空位变动，每组覆盖 0.07 mm，至少分四组。超过 1,000 组时只显示首尾区间、级差和数量。实际选择要核实测量不确定度、经济性、采购分级和可供数量。

这些结果只作工艺评审。不能用逐件修配可达替代完全互换的校核，不能将最大修配量当成每件统一切深。两个示例均假定实测量准确、去料可连续调整。生产时需对测量误差和工序能力另留预算。

## 命令与边界

在仓库根目录使用以下命令。使用本地已安装的 Python 3.10+ 运行 `review`、`chain`、`recheck`、`parting`、`fit`、不带 `--native` 的 `project`、`compare`、`stage`、`sequence` 无需启动 CAD。

```text
python process.py review route.json
python process.py chain chain.json
python process.py recheck readings.json
python process.py parting stock.json
python process.py fit fit.json
python process.py inspect OP20.SLDPRT
python process.py inspect OP30.SLDPRT
python process.py compare before.json after.json --same-frame
python process.py stage route.json OP30 before.json after.json --same-frame
python process.py sequence route.json stock.json OP10.json OP20.json OP30.json --same-frame
python process.py views route.json OP30 before.json after.json OP30.SLDPRT --same-frame
```

`before.json`、`after.json` 分别代指两次 `inspect` 给出的报告路径。先核实坐标原点、方向和单位，再传 `--same-frame`。没有配准时不自动平移或旋转。主轴为 Z 时孔心坐标取 X、Y，主轴为 X 时取 Y、Z，主轴为 Y 时取 X、Z。

### 无路线时比较台阶、贯通槽和矩形型腔

`compare` 可先区分同一矩形板料上的一种局部加工。前后板料边界须一致，直接沿用两份报告的同一模型坐标。结果中的 `panel` 记录前后结构和实际几何差，不推测使用了什么刀具或夹具。

- `block` 为完整方料。`land` 是两边切低、中间保留贯通直台的结构。`channel` 是中间切低、两边保留的贯通直槽。`pocket` 为四角同半径、四壁和底面完整的封闭矩形型腔。角部的四个四分之一圆柱必须有对应的范围、圆心、轴向、半径、面积和材料侧，不计为四个孔。
- `normal` 为加工侧朝外方向。`floor` 是底面在该轴上的坐标，`depth` 从加工侧外表面量取，`web` 是底面至相对外表面的余厚。`spans` 按坐标递增给出每对侧壁的位置，台阶取中间保留宽度，槽和型腔取切去区域的宽度。
- 从整料切出轮廓后，`removed.depth` 给出本次增加的切深。同类结构再加工还核对各侧的单边去料，按低坐标侧、高坐标侧分别给出。内圆角变大时另核旧空腔是否被填回。相同宽度、相同外包尺寸均不能排除局部材料增加。含倒角、斜壁、多个型腔或其他混合特征时不套用这一结论。

### 按路线验证台阶、贯通槽和矩形型腔

以下假设方料已经备好，铣一处圆角型腔。两向宽度分别由左侧边距和相对中线偏移确定。例中刀心间距是已核实的实际轨迹间距。所有长度单位为 mm。

```json
{
  "units":"mm",
  "stock":{
    "bottom":{"kind":"plane"}, "top":{"kind":"plane","from":"bottom","size":[12,12]},
    "left":{"kind":"plane"}, "right":{"kind":"plane","from":"left","size":[60,60]},
    "near":{"kind":"plane"}, "far":{"kind":"plane","from":"near","size":[44,44]}
  },
  "planes":{"bottom":"-Z","top":"+Z","left":"-X","right":"+X","near":"-Y","far":"+Y"},
  "operations":[{
    "id":"P1", "locate":["bottom","left","far"], "clamp":["near"], "inspect_from":["top","left"],
    "setup_view":{"front":"-Y","up":"+Z"}, "highlight":"red_thick",
    "steps":[{
      "method":"mill_pocket", "feature":"cavity", "entry":"top",
      "depth":[2.98,3.02], "min_web":8.95, "radius":[3,3],
      "spans":[{"from":"left","width":[29.98,30.02],"margin":[14.98,15.02]},
               {"from":"near","width":[23.98,24.02],"center_shift":[-0.01,0.01]}],
      "tool":{"diameter":[5,5],"center_spacing":{"X":[24.99,25.01],"Y":[18.99,19.01]}}
    }]
  }]
}
```

- `mill_land` 和 `mill_channel` 只用一个横向宽度，不给 `radius`。前者核中间保留宽度，后者核贯通槽宽。以上三类均须明确六个外表面及三向尺寸。加工侧 `entry` 不得用于本次定位或夹紧。还需按实际夹具核实接触位置、避让和可达性。
- `margin` 从指定外侧面量到邻近侧壁。`center_shift` 从料宽中点起算，正方向是从指定侧面朝料内。每个方向只给其中一种。除宽度和定位外，还核对两侧实际边距。深度从 `entry` 起算，最小余厚为来料厚度下限减去深度上限，必须为正且满足可选的 `min_web`。
- 可省略 `tool`。已知刀径时可单独核对槽宽或内圆角的几何限制。仅在两侧直壁都由同一把刀的侧刃生成、刀补和实际刀心轨迹已明确时给 `center_spacing`。凸台取轨迹间距减刀径，槽和型腔取间距加刀径。轨迹反推的宽度区间须在要求范围内。`stage` 再与实测宽度核对，保留各向共同可行的 `compatible_diameter`。只知道程序坐标时省略间距，刀路另核。此项不验证下刀、转角负荷或刀柄避让。
- 同一轮廓分步加工时沿用相同要素名。给出各步完成后的深度、定位和宽度，以及各步对应的模型读回。实际去料可为加深、移壁或改变圆角。缺少中间状态、局部添料、没有实际切除或同一工步混用不同形状时暂停。
- `views` 保留装夹主视、正对入口和能读出底厚的投影，重复视向合并。分别在 `panel_plan` 和 `panel_profile` 读回宽度、深度、底厚和各边图上坐标。封闭型腔前后底边可能重合，必须至少找到一条原生底边并核对两邻面。核对直线端点和四分之一圆弧，打开加工边突出时只处理本序变化的可见边。封闭型腔只加深时应省略 `highlight`，仍需在侧投影核对底面。需要剖视时保留待审。

#### 从同一端面直接定位两壁

已有两道同起点的受控尺寸时，用下例替换 `spans` 中对应方向的对象。由近到远按距 `from` 的正距离给出两壁位置。不要再给 `width`、`margin` 或 `center_shift`。

```text
{"from":"left","wall_positions":[[14.9,15.1],[44.5,45.5]],"opposite_margin":[14.8,15.2]}
```

`station_difference` 是两壁位置相减的极值范围，本例 29.4～30.6 mm。可选的 `opposite_margin` 从远壁量到另一端，单独校核。它不参与前述减法。若总宽确为 60 mm，远壁须同时落在 44.8～45.2 mm，故可实现的 `width` 收窄到 29.7～30.3 mm。若声明的来料宽度有一部分根本配不出指定边距，路线提示复核来料。此项只检查几何可行性，各受控位置仍须由 `stage` 按实际零件逐一核对。

`panel_plan` 分别保存纸面实边反算的宽度、两侧边距以及给定的同基准位置。边距依模型坐标从小到大排列，两壁位置按指定端面由近到远排列。投影旋转或换向后重新核对对应的原生外缘和侧壁。台阶凸台以两侧低面外缘为边距起点，不能把凸台顶边当成整料边缘。

### 条料原边、落料和同时冲孔

`strip` 对应条料上的一个工位。用 `normal` 指定板面 I 的法向，`feed` 指从 A 到 B 的进给正向，`width_direction` 指 C 到 D 的宽度正向。三者为正交主轴方向。按同一工件坐标系配对工序模型，送料机在各工位之间的移动须先消除。以下为合成的练习条件。

```json
{
  "units":"mm",
  "stock":{"S":{"kind":"strip","normal":"+Z","feed":"+X","width_direction":"+Y",
    "ends":["A","B"],"sides":["C","D"],"skins":["I","O"],
    "length":[34,34],"width":[12,12],"thickness":[2,2]}},
  "operations":[
    {"id":"C1","locate":["O","A","C"],"clamp":["I"],"inspect_from":["A","C"],
     "highlight":"red_thick","cutting":{"basis":"试片数据","shear_mpa":240,"factor":1.1},
     "steps":[
       {"feature":"h","method":"pierce","entry":"I","diameter":[4,4],
        "along":{"from":"A","size":[18,18]},"across":{"from":"C","size":[4,4]}},
       {"feature":"S","method":"blank","entry":"I","edges_kept":["C","D"],
        "along":{"from":"A","offset":[4,4],"span":[26,26]},
        "across":{"from":"C","offset":[0,0],"span":[12,12]},
        "outer_length":[70.84,70.86],"net_area":[283.97,284.01],
        "ligaments":{"basis":"试片净距和轮廓偏移预算","edge":1.7,"outline_shift":0.2}}]}
  ]
}
```

- 矩形来料可先分序 `pierce`。最后一序用 `blank` 留下落料件，同一工位同时冲出的孔在这一步之前列出。单独冲孔后再落料要拆成两序，保留冲孔后的中间模型。条料每序只核一个冲入面，落料后只核一件保留的实体。
- `along`、`across` 规定外接范围相对进给端和侧边的近侧偏距与全跨度。`edges_kept` 明列本序沿用的直边来源，整周落料填空列表。与条料边相切的单个点不算保留边。可选 `outer_length` 为整圈外周长，含保留边，单位 mm。`net_area` 为扣除全部孔的净面积，单位 mm²。闭合外环两个方向各须走过至少两倍跨度，周长不得小于外接矩形对角线的两倍。实际剪切长度可能低于该下界。
- `review` 只核路线、范围和必要条件。用 `inspect` 取得两个板面的真实轮廓，再用 `stage`、`sequence` 核对。支持直线和圆弧组成的一个闭合外环、独立圆形通孔、等厚且垂直的侧壁。两面轮廓须与每块侧壁对应。用边的两个实际端点及弧中点辨别截取区间，不按投影重合推断短弧。图形来自本序模型，未指定的形状尺寸仍需对图核实。
- `shearing.ligaments` 以本序成形后的圆孔边为起点。含前序孔和原边。按 `shearing.axes` 列出最近边、位置及可辨认的接点。直边只取有限段，圆弧核对起点、终点和实际中点。等距的整段同心圆弧用 `concentric` 表示，不任取一个接点。`model_gap` 为模型读回净距，平方根无法精确写成有限小数时取下界，精度受原始读回限制。
- 需要按条件检查时，在 `blank` 步给 `ligaments`，注明 `basis`。孔边至落料外轮廓最小净距 `edge` 与 `outline_shift` 成对填写。后者为外轮廓相对模型向孔靠近的位移上界，须覆盖轮廓制造、定位、原边尺寸及必要的读回偏差，统一以首端、首侧为坐标起点。以孔心至有限轮廓的最近距离减去孔位矩形内最大移动量、最大孔半径和该上界，得到保守下界。仅检查当前模型可省去这两项。
- 两孔及以上可另给 `between` 表示孔边之间最小净距。孔心同起点时抵消共用尺寸，按两方向的最短间距及两孔最大半径核算。孔心距、孔口净距和条料搭边分开。以上限值用 mm，由本序资料给定，程序不按板厚自动设值或决定模具方案。保守下界不足时暂停复核，不能据此直接判废。
- `shearing.lengths` 中，`blank` 和 `pierce` 参与本序剪切，`kept` 和 `prior` 分别为原边及先前冲出的孔。冲孔序只列新冲刃长。落料序的 `gross_ratio` 与 `net_ratio` 分别取外轮廓包围面积、去孔净面积，分母为本次输入的矩形条料面积。它们不能直接代表整板排样。
- 只在平刃、同工位同时剪切、单位刃长载荷相等的前提下，按实际刃长与各段线重心计算 `pressure_center`，坐标顺序见 `axes`，原点为模型原点。给出有依据的 `cutting` 时，用系数、实际刃长、厚度和抗剪强度的乘积估算 `shear_force_n`，单位 N。未包含卸料、推件、顶件等附加载荷，不作设备选型。多工位同时受力还要引入工位位置和实际载荷。
- `views` 读回板厚及冲入侧实边，复算刃长、净面积与压力中心投影。选用本序突出显示时，保留边和旧孔保持普通线宽。两次复开须与首次读回一致。

### 平板冲孔和单道直角折弯

`sheet` 从矩形等厚平板开始。可分多序冲圆孔，最后按已确认的展开依据折弯一次。准备各阶段模型，按来料、冲孔、折弯的顺序交给 `sequence`。示例中的补偿量和最小间距仅用于计算演示。

```json
{
  "units":"mm",
  "stock":{"S":{"kind":"sheet","fixed_normal":"+Y","return_normal":"+X","width_direction":"+Z",
    "ends":["A","B"],"sides":["C","D"],"skins":["I","O"],
    "length":[96,96],"width":[20,20],"thickness":[2,2]}},
  "operations":[
    {"id":"P1","locate":["O","A","C"],"clamp":["I"],"inspect_from":["A","B","C","D"],
     "highlight":"red_thick","steps":[
       {"feature":"a","method":"pierce","entry":"I","diameter":[4,4],
        "along":{"from":"A","size":[12,12]},"across":{"from":"C","size":[7,7]}},
       {"feature":"b","method":"pierce","entry":"I","diameter":[6,6],
        "along":{"from":"B","size":[10,10]},"across":{"from":"D","size":[9,9]}}]},
    {"id":"B1","locate":["O","A","C"],"clamp":["I"],"inspect_from":["A","B","O"],
     "steps":[{"feature":"S","method":"fold90","fixed_length":[60,60],"return_length":[40,40],
       "inner_radius":[4,4],"development":{"basis":"试片记录","bend_allowance":[8,8]},
       "min_bend_gap":20}]}
  ]
}
```

- 三个方向分别是固定翼内表面朝向、折后回折翼内表面朝向和从 C 到 D 的板宽方向。固定翼自由端 A 在回折翼法向的正向，B 是另一端。I 为折后内板面，O 为外板面。装夹方向可用 `setup_view` 指定，实际接触仍须确认。
- `pierce` 保留板料。每个孔从指定板面冲入，同序入口须一致。沿板长和板宽分别从检验面起算到孔心。核对孔间和孔边的极限净距。分序模型须保留已经冲出的孔。圆柱壁无法单独证明冲入方向或毛刺侧。
- 两翼外长都量到外板面延长形成的理论尖角。给定固定翼外长，以回折翼外长范围验收。展开长等于两翼外长之和减去折弯扣除量。直角等厚折弯的扣除量等于两倍外半径减去折弯补偿量。补偿量沿中性层计算，使用 `k_factor` 时为 π ×（内半径 + K × 板厚）/ 2。展开依据 `basis` 必填，`k_factor`、`bend_allowance` 和 `bend_deduction` 只选一项。实际工艺数据应来自已核准的试片、材料及模具组合。
- 示例沿 A 向 B 的两切点在 54 和 62 mm，中心线在 58 mm。孔 b 距 B 始终为 10 mm，折后距固定翼外板面 30 mm，孔边至弯曲区 21 mm。孔口不得触及弯曲区。可用 `min_bend_gap` 给出到切点的额外要求，未给时只验严格分离。
- `stage` 和 `sequence` 以同一模型坐标系和固定端为前提。核对两处板厚、内外弧同心相切、翼长、孔径和各孔相对所属自由端与侧边的位置。在对应平板有原生折弯特征时，还要由草图变换还原两端点，核对线长及线位。核实该折弯实际启用的展开方法和局部覆盖参数。原生展开表、方程、多道折弯、孔向导复合结构或不明确的特征留待复核。无原生信息时只做几何检查，`native_line_checked` 为假。
- `views` 在冲孔序核对入口投影、侧视轮廓和已有原生折弯线，在折弯序核对两翼正投影和折弯轮廓。选用 `highlight` 时只突出本序新孔入口或折弯内外弧。建图及两次复开都从图面实边反测，工作图保持未标注、待审。

### 角形型材的单翼加工

适用于已下好料的直角型材。以下为虚构的三道工序，单位 mm。运行 `review` 核对范围，再用 `sequence` 按顺序提供毛坯、钻后、铣两角后和铣缺口后的四份读回。单序可用 `stage` 或 `views`。

```json
{
  "units":"mm",
  "stock":{
    "blank":{
      "kind":"angle","sides":["left","right"],"width":[79.99,80.01],
      "legs":[
        {"inner":"front","outer":"back","normal":"+Z","tip":"top",
         "thickness":[7.98,8.02],"length":[52.98,53.02]},
        {"inner":"shelf","outer":"floor","normal":"+Y","tip":"toe",
         "thickness":[8.98,9.02],"length":[47.98,48.02]}
      ]
    }
  },
  "operations":[
    {"id":"A1","locate":["back","floor","left"],"clamp":["shelf"],
     "inspect_from":["floor","left"],"setup_view":{"front":"+Z","up":"+Y"},
     "highlight":"red_thick",
     "steps":[{"method":"drill","feature":"pivot","entry":"front",
       "diameter":[11.98,12.02],"end":"through",
       "across":{"from":"left","size":[45.98,46.02]},
       "along":{"from":"floor","size":[32.98,33.02]}}]},
    {"id":"A2","locate":["back","floor","left"],"clamp":["shelf"],
     "inspect_from":["top","left","right"],"setup_view":{"front":"+Z","up":"+Y"},
     "highlight":"red_thick",
     "steps":[{"method":"round_corners","feature":"pair","entry":"front","radius":[6.99,7.01]}]},
    {"id":"A3","locate":["back","floor","right"],"clamp":["front"],
     "inspect_from":["right","toe"],"setup_view":{"front":"+Y","up":"+Z"},
     "highlight":"red_thick",
     "steps":[{"method":"mill_notch","feature":"opening","entry":"shelf",
       "radius":[8.99,9.01],"across":{"from":"right","size":[44.99,45.01]}}]}
  ]
}
```

- 两翼各自给出内面、外面、自由端面和内面法向。`length` 从另一翼的外面量到本翼自由端，`thickness` 沿本翼法向量取。`sides` 沿余下的型材轴从小坐标排到大坐标，两端间距为 `width`。不再另列 `planes`。
- `entry` 选当前翼的实际加工侧。`across` 从指定下料端面起量到孔心或缺口中心。孔的 `along` 可从另一翼内面、外面或本翼自由端起量，起算面须在 `inspect_from` 中。起算面变化时重新核定尺寸链，不能仅平移公称值。示例的通孔贯穿约 8 mm 的单翼，不能从整件约 48 mm 的外廓推断钻深。
- 每序加工一项。每翼可各有一孔、一对等半径相切的外圆角、一个以自由端边为直径的半圆缺口。孔、圆角和缺口不能相交或切穿相邻侧边。圆弧需有实际柱面、角度、厚度和保留面证据。缺口的 `remaining_mm` 依坐标从小到大给出两侧直边的余长，包含外圆角时扣除圆角切去的直边长度。
- 在 `angle_plan` 核对正视加工面的实体边和位置，在 `angle_profile` 核对翼厚。指定高亮时仅着色本序加工的圆或弧。保留原来的定位轮廓。既有加工面发生移动或消失、额外切除、孔入口与记录不符时保留已核实工序并停下。
- 例中两翼内面直接相交。若来料为贯穿两端的等半径相切内圆角，在 `stock.blank` 增加 `"root_radius":[2.95,3.05]` 一类经确认的正半径范围。内根未知时先核实截面。漏报、误报、刀路中途改变半径、局部切断圆根或内面未在切点结束均需复核。外形长宽和翼厚相同不足以判断截面相同。
- 带圆根时，`min_root_clearance_mm` 是本序加工轮廓与内根切点之间沿翼长方向的最小直面余量。以上例添加该半径范围，孔心从底面起量时下限为 32.98 − 9.02 − 3.05 − 12.02/2 = 14.90 mm。从台面起量无需再扣底板厚度。孔、外圆角和半圆缺口都要保留正余量。实体结果 `root_clearance_mm` 由实际切点反算，内面进刀还在 `angle_plan` 复测两端。端视图 `angle_profile` 核实圆心、两处切点和 `root_radius`。
- 此路径限平直两翼、等截面且外形不变的下料件。铸造斜度、内外双圆弧折弯过渡、复合孔、多孔和端面再加工另核。保留直面仍需核实夹具接触、刀具包络和加工可达性，不生成未经确认的标注。

#### 角形料的钻套避让

单翼 `drill` 可使用前述 `guide`。例如给 A1 的工步加以下字段。这里放大了外形以演示接近内根的情形，数值只用于演算。

```text
"guide":{
  "bushing_id":[12.01,12.03],"guided_diameter":[11.99,12],
  "bearing_length":[24,26],"stand_off":[2,2.2],"min_chip_gap":2,
  "body":{"outside_diameter":[42,42],"max_center_error":0.1,"min_gap":1}
}
```

- 仍按单翼厚度核算导向引偏。`min_chip_gap` 可选，按本工序指定的最小轴向排屑间距与 `stand_off` 下限比较。切屑形状、钻削和铰削不同，不能默认采用固定倍数。
- 可选 `body` 适用于导向出口与实际前端齐平、轴线沿进刀方向、前端为平面的直圆柱包络。按实际外径上下限、钻套轴线相对所给孔位的最大径向偏移、所需最小空间净距核对，单位均为 mm。偏移不含已经纳入孔位范围的同一项误差。台阶、斜面、开槽和突出衬套另核。
- 内面进刀，沿翼长从孔心到相邻翼内面扣除最大外半径和偏移得到 `side_margin`。它是投影距离。若端面间距和该值都小于圆根半径，按端缘到圆弧的最近距离判断。端缘已越过相邻翼自由端时还要核算端部。外面进刀以外侧平面为界。相切、交叠或不能满足指定下限时暂停。
- `changes[].guide.body.stock_gap_lower` 按独立极限算，`geometry.actual[].guide.body.stock_gap_lower` 使用模型截面、入口和孔心重新计算，后者仍保留外径、偏移和端面间距的输入范围。`limiting_surface` 指示起限制作用的表面。按未局部切除的完整截面计算，跨边悬空、借已有切口让位等情况可能保守。没有 `body` 不核实外形。导向、排屑和净距检查均未核实钻模板、夹紧件、刀柄或整机行程。

### 圆环单侧径向孔

对已车好内外圆的直圆环，每个工位单独保留加工后的模型。此例用虚构的两个对侧孔演示。按 `review` 检查范围，再用 `sequence` 依次提供毛坯、第一孔、第二孔的 `inspect` 报告。缺少四条端面圆边或内外相贯线的旧报告须重新提取。

```json
{
  "units":"mm",
  "stock":{"blank":{"kind":"ring","axis":"Z","ends":["base","top"],"outer":"od","inner":"id",
    "outside_diameter":[47.98,48.02],"inside_diameter":[25.98,26.02],"length":[17.98,18.02]}},
  "ring_indexing":{"count":2,"view":"+Z","first_side":"+Y","sense":"ccw",
    "machine":{"direct":24,"zeroed_at":"first"}},
  "operations":[
    {"id":"R1","locate":["base","id"],"clamp":["top"],"inspect_from":["base","id"],
     "setup_view":{"front":"+Y","up":"+Z"},"highlight":"red_thick",
     "steps":[{"method":"radial_drill","feature":"pin1","entry":"+Y","end":"to_bore",
       "diameter":[9.98,10.02],"along":{"from":"base","size":[8.97,9.03]},
       "breakthrough":{"tool_diameter":[10,10],"point_angle":[90,90],"approach":[1,1],
         "full_exit":[0.5,0.5],"rpm":[600,600],"feed_per_rev":[0.1,0.1],"minimum_opposite_gap":2}}]},
    {"id":"R2","locate":["base","id"],"clamp":["top"],"inspect_from":["base","id"],
     "setup_view":{"front":"-Y","up":"+Z"},"highlight":"red_thick",
     "steps":[{"method":"radial_drill","feature":"pin2","entry":"-Y","end":"to_bore",
       "diameter":[9.98,10.02],"along":{"from":"base","size":[8.97,9.03]}}]}
  ]
}
```

- `axis` 给出圆环轴向，`ends` 按该轴坐标从小到大列出两端。每道工序正对本次加工侧，`up` 沿圆环轴线，`along` 从已声明的检验端面量至孔心。入口侧以外圆位置命名，进给朝向轴心。内孔定心还需核实夹具接触、心轴让位和实际角向零位。
- 只认相互垂直的主轴方向及其反向，每侧最多一孔。通孔须沿半径穿过一侧环壁并终止于内孔。两条相贯线须分别与内外圆及同一孔壁闭合相交。两侧孔口对齐仍须分别交接。孔轴偏离环轴、斜孔、复合层、多个轴向排和可能串通的孔另核。普通孔清单可能为空，差异结果查 `ring.added`。内外圆之间的实际进刀顺序取自工序，实体只证明几何。
- 可选 `ring_indexing` 指定全组两或四个等分工位，孔径和轴向要求相同。按 `view` 朝工件看，`first_side` 为第一个孔，`sense` 为工件上孔位的排列方向。钻套固定时工件转动方向相反。示例直接分度每次跨 12 个孔距。分度只核对首孔对准后的运动关系。没有分度要求时省略此项。
- `center_wall` 是中心处壁厚。外半径 R、内半径 B、孔半径 r 时，`full_exit_from_tangent` 从外圆切平面算到孔的整个圆周进入内孔，距离为 R − √(B² − r²)。以名义值 24、13、5 为例，中心厚 11，全径处要走 12 mm。以真实圆边、孔壁和相贯曲线核实，面包围盒不能代替交点。
- 可选 `breakthrough` 的 `radial_travel` 按指定刀具直径复算。钻尖位置 `tip_from_entry` 由外圆切平面起量，`full_exit` 是全径进入内孔后的附加行程。另计接近和锥尖，`feed_seconds` 只含给定转速下的进给。对侧整圈内壁按未切除状态保守核对钻尖和全径刃口的轴向余量，均需为正且不小于 `minimum_opposite_gap`。前序孔不能默认为退刀空间。
- 如有同轴且在本工位连续的实心轴，可在 `breakthrough` 中给出 `"mandrel":{"diameter":[10,10.01],"max_center_error":0.02,"min_gap":0.5}` 核对其最大包络。未给心轴时标为未知。开槽心轴、台阶、钻套、刀柄等另查。
- `views` 原生读取正视图本序外圆相贯线，反算孔径和轴向孔位，另从轴端投影核实内外径。仅指定 `highlight` 才突出当前入口。未给装夹、检验和标注依据不放行。

### 圆端底板与两片立耳

`fork_stock` 用于六面方料加工圆端底板和两片立耳。长度轴从底板圆端指向耳板齐平的端面，高度轴从底面指向耳顶。剩余模型轴的负、正侧分别代表两片耳板，可以厚度不等。示例以毫米给出，均为练习参数。按先后顺序核对四个状态变化。

```json
{
  "units":"mm",
  "stock":{"body":{"kind":"fork_stock","length_axis":"+X","height_axis":"+Z",
                   "length":[112,112],"width":[44,44],"height":[64,64]}},
  "operations":[
    {"id":"K1","locate":["bottom","end"],"clamp":["+Y"],"inspect_from":["bottom","end"],
     "steps":[{"feature":"body","method":"fork_profile","deck":[16,16],
               "lug_length":[48,48],"walls":{"-Y":[10,10],"+Y":[12,12]}}]},
    {"id":"K2","locate":["bottom","end"],"clamp":["deck"],"inspect_from":["bottom","end"],
     "steps":[{"feature":"body","method":"round_lug","port":"-Y"}]},
    {"id":"K3","locate":["bottom","end"],"clamp":["deck"],"inspect_from":["bottom","end"],
     "steps":[{"feature":"cross","method":"drill","port":"-Y","diameter":[15.98,16.02],
               "from_end":[23.95,24.05],"from_bottom":[39.95,40.05]}]},
    {"id":"K4","locate":["deck","end"],"clamp":["+Y"],"inspect_from":["bottom","deck"],
     "steps":[{"feature":"body","method":"face_bottom","remove":[4.99,5.01],
               "deck":[10.99,11.01],"hole_heights":{"cross":[34.94,35.06]}}]}
  ]
}
```

- `fork_profile` 保留原底面、宽度、长度和总高。圆端直径等于底板宽度。给出本序保留的底板厚度 `deck`、两片耳板的共同长度和各自厚度。`round_lug` 按实际外侧 `port` 加工一处直径等于耳长的半圆顶。两耳内侧面、肩面、顶面分别用 `inside.-Y`、`shoulder.-Y`、`top.-Y` 等标识。修圆后原顶面不再可用。
- `drill` 在一片耳板或底板上开一个直通孔。两向孔位先从 `end` 量 `from_end`。耳孔再从当前 `bottom` 量 `from_bottom`。底孔取 `port: "pad"`，再用 `from_low_side` 指定从宽度轴负侧起算的距离。底孔由台面一侧进刀。另序 `bore` 或 `ream` 复用原孔名，仅给出新直径。材料中断处分别量壁厚，即使两耳同轴也逐侧加工。第二耳钻孔时可按明确要求给 `max_axis_offset`，检查平行孔心在独立位置范围内的最大距离。该值不能替代图样形位公差或功能检具。
- `face_bottom` 核对切去厚度、剩余底厚和可选的换基准孔高区间。每个已有耳孔的高度减去同一次铣底量。已有底孔随底板变薄而缩短。与孔心相对关系无关的共同平移不能重复加到两孔偏移量。
- 视图正对本序加工侧，`setup_view.up` 可旋转。用投影量取孔位和板厚，区分端面上的完整圆弧和侧投影成直线的圆弧。读取模型边、相邻面和几何深度。没有原生孔口记录时，入口方向只由工序给定。仅支持平行于坐标轴的上述轮廓和完整孔壁。工序检查保留夹具接触待核状态，实际装夹、刀具通过性和钻尖避让仍需依据。

### 连续核对

`sequence` 依次接受路线、来料报告和每道工序结束后的 `inspect` 报告。示例对应三道工序。实际顺序以路线为准，跳过中间状态会失去对应依据。每一份中间报告既是本序完成状态又是下一序来料，只输入一次。先按 `stage` 的同一套规则核实相邻两序，再对照交接处的要素和记录。未能核实时返回 `hold`、首个受影响工序和原因，保留已核实的部分。

- `states` 从 0 开始记录来料、各序模型摘要、配置和模型读回量。`operations` 用 `incoming`、`outgoing` 引用对应序号，列本序控制项和可复算的去料量。同一模型摘要和配置不能给出互相矛盾的几何证据。
- 轴类工序在连续记录中保留各序的 `axial_paths`。设有双球检验的工序保留 `ball_gauge` 的读数反算结果和模型预测值。它们都只对应当前一道工序。
- 轴键槽的 `depth` 读槽底至理论外圆母线，盲孔的 `depth` 读孔的有效深度。轴槽和孔槽与其圆柱在同一条链中出现时，`shared_keyseats` 记录共用的原始外径或孔径、槽底及轴偏对该链的贡献。磨前磨后的差值中，同一槽底位置可抵消，轴偏只计发生变化的部分。统计估计仍使用明确提供的统计参数。
- 例如轴槽磨前深度减磨后深度，再减去外径变化量的一半，可核对两次测量基准的关系。轴心不变且槽底没有重切时，该值应为零。只作计算校验，不在图上重复标注。更换槽、轴或孔时不得沿用原引用。
- `stage` 和 `sequence` 在 `chains` 中保留计划，在 `measured_chains` 中按模型量复算已绑定的尺寸链。实测环在 `readings`，未绑定的独立区间列为 `assumed`。反算时只重算其余环的合计，不凭一件的读数放宽允许极限。原有设计或工序极限继续由 `review` 核对。
- `layers` 按工件的原始基体或热后磨前模型追踪，核对起止轴心的合成偏移。涂层剩余厚度来自直径差与偏移。有效硬化层只能用给定或反算的初值减去累计去料量，保留条件说明。缺少中间基准模型时单列。模型无法证明实际材料、硬度和层厚检验已经合格。
- 只读核对不生成图纸，不开启 SOLIDWORKS。仍需用 `views` 对指定工序核对真实边、视图和两次复开。

### 实体支持范围

`planes` 将已命名的平面绑定到模型外端，如 `+Z` 是 Z 最大处。直肩阶梯轴与上述通孔轴套按 `bar`、单孔平板整段锥镗按 `taper_bore` 单独核实。圆端底板与两片立耳按 `fork_stock` 逐片核对加工范围。直圆环按 `ring` 核对端面及各工位的单壁径向孔。条料落料按 `strip` 核对原边和新冲轮廓。平板冲孔及直角折弯按 `sheet` 逐序比对。已下料的直角型材按 `angle` 路径核对单翼通孔、外圆角与自由边缺口。其他自动联查和建视图目前限主轴方向的简单板或直套，支持完整单层直通圆柱、具有独立孔特征的平底盲孔、普通孔向导的完整锥底盲孔、通孔入口的一层平底沉孔和有两侧壁、平槽底、剩余圆弧证据的单个居中直通键槽。斜孔、其他截锥或螺纹孔、多重台阶、局部缺面以及未能唯一配对的移心孔先留待复核。工序计划可表达的范围大于几何自动核对范围。几何提取的精度只用于候选匹配，不能代替制造或计量公差。

平底盲孔须有完整圆柱壁、同轴盘形平底和从真实入口量取的独立特征深度。平底沉孔须有一个环形台肩、共轴且首尾相接的两段完整孔壁，以及分别指向外入口与台肩的原生孔记录。实际深度由壁段端点与平底位置复算，同时核对原生特征和来料。仅有换算候选、截断的面或同轴重合不构成深度证据。孔向导只给一条复合记录、孔壁相交或记录有冲突时停留在 `hold`。

对贯穿孔，圆柱面本身不证明从何处进刀。`entry_evidence` 为 `record` 时已有同向孔口记录，为 `route_only` 时由本序路线指定。矛盾的孔口记录会阻止建图。按本序孔口、键槽所在孔或轴及受控端面的 `view_from` 组织第一角投影，必要时增加后视、左视或下视。复开时从实际视图变换核对朝向。

本序有盲孔或通孔沉台时，`depth_views` 比较两个垂直孔轴的视向。每个视向取图上保留的径向坐标和最大孔口宽度。优先选孔壁投影完全分开的方向。`min_gap` 是模型上的投影净距，负值表示范围重叠。两个视向均有重叠或有不同轴向的孔时标为 `needs_review`，需结合原生显示复核。

即使两张侧视都拥挤，也应尽量让孔底边能独立辨认。比如[相邻盲孔和沉孔的原解图 29](https://vecindae.com/wp-content/uploads/2024/12/EJERCICIOS-RESUELTOS-PIEZAS-Y-CORTES-NORMALIZACION.pdf#page=21)中，孔底与台肩等高。程序用圆柱段终止圆的轴向坐标 `stop_station` 比对其他平行孔，沉孔按肩部外圆，锥底按全径终点。反向进刀先换回模型坐标，普通通孔无内止口。对投影范围相接的等高圆边，`coincident_stops` 分孔记录类型、坐标和重合长度。优先让遮住目标边的总长度 `covered_mm` 最短，重叠区只算一次。接着比较同位终止边数量、错开的终止边最小间距 `axial_gap`、孔壁重叠数量和净距。间距均按模型毫米计算。

目标边全长重合时，另将两侧较靠前的孔分开计算（`nearer_mm`）。若一个方向被完全挡住，`read_from` 给出可优先试用的相反视向。保留指定装夹主视及进刀面，必要时增加一张对向投影。四向都被挡住则标出 `section_review`，常规投影暂停，另核剖切。此处只比较几何，不能保证缩放后的线条能分辨，也不能据此自动建立剖切或标注。

`views` 把建议轴向映射到实际装夹后的 `depth_targets`。视向正反相对时，横向分隔距离相同。已指定装夹方向的简单板件，如本序全部为同一入口的孔、每孔都能由主视和另一张常规投影清楚表达深度，保留这两张对齐视图。重叠待查、混合工步或需第三个方向时保留完整投影。

核对记录里的 `depth_edges` 来自图纸实际显示的原生边，检查圆心、直径、孔壁、相邻锥面或平面，以及入口到终止边的图上跨度。重复显示段按同一三维边处理，钻尖顶点不计入圆柱段。首次建图、保存复开和异目录复开各核一次。此项无需启用红色加工边，也不写入尺寸。

`views` 在 Windows x64 上用独立的 SOLIDWORKS 2021 实例。调用前按需要执行 `process.cmd doctor` 和 `process.cmd setup --template "空白模板.drwdot"`。程序核对原生配置、内容摘要、视图、重建与同目录引用。只在新目录内生成待审工作副本。退出码 3 表示本序待处理或链不满足，2 表示输入或环境问题。退出码 0 也不代表生产批准。
