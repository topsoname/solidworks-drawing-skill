# 按实例决定装配剖切范围

先查装配关系和用途，再查剖切平面。读图约定见[华东理工大学《装配图》](https://jxjy.ecust.edu.cn/jpkc/gczt/book/pdf_8.pdf)及[常用螺纹紧固件示例](https://courses.gdut.edu.cn/pluginfile.php/671535/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6-%E7%AC%AC2%E8%8A%82%E7%B4%A7%E5%9B%BA%E4%BB%B6.pdf#page=16)。同一个环件装在螺母下压紧，或装在两轮毂之间隔开轴向距离，作图处理不同。仅凭内外径或文件名无法确认。

```json
{"evidence_checks":[{"id":"A-A","kind":"section_scope","normal":[0,1,0],"point":[0,0,0],
 "parts":[{"name":"joint-1","role":"bolt","point":[60,0,0],"direction":[0,0,1]},
          {"name":"ring-1","role":"washer","point":[60,0,16],"direction":[0,0,1]},
          {"name":"ring-2","role":"spacer"},
          {"name":"journal","role":"solid_shaft","point":[0,0,50],"direction":[1,0,0],
           "reveal":["socket","keyseat"]}]}]}
```

- 用 `python scripts/review_plan.py --input check.json --details`。列平面确实经过的实例。平面给法向和面上一点，回转件给装配坐标系中的轴向和轴线上一点，球给球心，尺寸均为毫米。键按长度方向和对称中心定位。核对首稿时才加 `shown`，取 `cut`、`uncut` 或 `local`。先解决 `issues` 下的用途不明、斜切和偏心问题。
- `washer` 专指紧固用垫圈。`ring` 表示用途待定。`reveal` 列本视图需要交代的内部构造，触发局部剖。实心轴可用 [shaft_axis](local-rules.md#从实体截取剖面与断口) 继续求横孔和键槽的边界。`rib`、`web` 的方向为厚度法向，`tooth` 给轮轴。它们只决定局部区域，不能据此把整个轮体或箱体排除。
- 按零件的实际归属决定剖面线。一体的螺纹凸台跟随本体，独立螺钉按紧固件处理。横剖销要剖，纵剖实心销通常不剖。剖切方向改变时重算该视图的范围。[装配图表达法](https://courses.gdut.edu.cn/pluginfile.php/671547/mod_resource/content/0/10-2%E8%A3%85%E9%85%8D%E5%9B%BE%E7%9A%84%E5%9B%BE%E6%A0%B7%E7%94%BB%E6%B3%95.pdf)
- 一个实例同时有需剖的本体和按实心纵剖处理的杆端时，先核实适用画法。对已经确认的直线全剖，可在下述 `section_members` 方案加 `"solid_ends":{"link":[{"id":"stem","role":"solid_rod","axis":"Z","xy":[6,24]}]}`。该实例按 `piece` 或 `housing` 参与剖切。端部用途可选 `pin`、`solid_rod`、`solid_shaft`。给模型轴向和目标视图中的实料点，单位为投影前的毫米。程序核对端面、母线、实体截面和偏离剖切面的空腔。用 `report["solid_ends"]["link"]["regions"]` 铺剖面线，`solid_ends` 内的 `limits` 是细波浪线的分段三点弧。完整轮廓仍取共同消隐的结果。单件离线检查可将同一列表放到 `sections` 的 `full` 请求中。此项计算局部分界，不写入原生工程图。遇到斜切、横孔、空心或选择不明时保留待审。普通一体凸台不自动套用此处理。
- 新建的常规装配剖视图用 `alternate=True` 开启 [SOLIDWORKS 相邻组件自动剖面线](https://help.solidworks.com/2021/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrSection~SetAutoHatch.html)。已有指定图案的视图保留原设置。程序从实际剖面块核对完整直圆柱和套筒的范围、面积及有无剖面线。查看横剖的 `transverse_checked`、圆环的 `annuli_checked` 和纵剖实心件的 `bars_checked`。启用交错后还比较同件各块的一致性和已证实相邻的剖面线角度、间距或图案，返回核对过的实例对 `hatch_contacts`。未列入的复杂轮廓仍需查实际图面。
- 仅限已获准写入的装配工程图工作副本。在脚本环境已载入 `scripts/engine`、确认实例名和用途后，直线全剖的范围可按下例一次写入。准备计划时从母图剖切线、子图法向、配置和实体圆柱面还原装配位置。无唯一轴线、配置未解析或需要局部剖的项不自动改变范围。

```python
import native_section_scope as scope
plan = scope.prepare(view, {"ring-1":"washer", "ring-2":"spacer", "pin-1":"pin"}, alternate=True)
# require_copy 是调用方核对工作副本路径和当前文档的回调
changed = scope.apply(doc, view, plan, require_copy=require_copy)
# 同批其余项目完成后统一重建。重开取得同名视图后再读一次
result = scope.verify(view, plan)
```

按实例[读取实际排除集](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrSection~GetExcludedComponents.html)。核实 `excluded`、`issues` 和 `local`，不可把范围核对当成整张图验收。另查局部剖、遮挡和零件之间的实际干涉。跨层子装配、全局紧固件排除、所有实例联动和需清空最后一项的旧视图保留原件。2021 实测空数组不能清空最后一项。新图先定范围再建标注，空集保留初始状态。

## 滚动轴承的剖面线

先按配套关系分组。推力轴承轴圈和座圈归入同一组，不能直接照搬普通相邻件交错规则。按 [GB/T 4459.7-2017](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=43E31287F183E9E15FEA56C31BFF1B6B) 第 4.3 条处理国内图样。其他制式的题目另判。

```json
{"evidence_checks":[{"id":"thrust","kind":"bearing_section","method":"prescribed",
 "rings":["r1","r2"],"rolling":["b1"],"accessories":["s1"],
 "shown":{"r1":[[45,2],[45,2]],"r2":[[-45,2]],"b1":[null],"s1":[[45,3]]}}]}
```

- 规定画法 `prescribed` 下同套套圈通常同向同间隔，滚动体留白，附件以方向或线距区分。只有已确认省略无歧义时才设 `omit_confirmed:true`。通用画法 `general`、特征画法 `characteristic` 的轴承符号区域不加剖面线。
- 不给 `shown` 时只出方案。读回时按实例列出每个剖面块的图面角度和垂直线距（mm），`null` 表示已查明留白。例中只调整 r2。按 `changes` 修改后重新读回，未识别块在 `unread`，不能作为留白通过。
- 直线全剖的 `section` 或立体半剖的 `plan` 可加 `"bearings":[{"id":"thrust","rings":["r1","r2"],"rolling":["b1"],"accessories":["s1"]}]`，列全同一组实际实例，其余件按原流程。程序统一套圈样式，保留滚动体并处理前后遮挡。只适用于实体规定画法。
- 原生直线全剖可把同一列表传给 `scope.prepare(view, roles, bearings=groups)`。只列剖到的实例，滚动体按实例排除。重建和复开用 `scope.verify` 比较原生图案、角度、比例。复杂沟道等无法匹配的剖面须核查 `bearings` 内的 `unread`。[SOLIDWORKS 2021 剖面线接口](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFaceHatch.html)按只读使用，图面真实线距不可用属性比例冒充。

## 直线全剖保留哪些实例

用全部已就位的装配实例生成一次投影。剖切面后面的螺钉或销即使只露出一角也可能是可见轮廓。不要从剖面线反推参与投影的实例。

```json
{"section":{"kind":"section_members","id":"A","view":"F","at":0,
 "roles":{"base":"housing","drive":{"role":"solid_shaft","point":[0,0,0],
 "direction":[1,0,0],"reveal":["keyway"]}},"projected":["base","drive"]},
 "models":{"base":"base.step","drive":"drive.step","stud":"rear.step"}}
```

- 用 `python scripts/check_stack.py cut.json`。每个 STEP 只含一个已就位的实体。用 F、B、L、R、U、D 指定实际视向。`at` 是全局垂直于切面的坐标值，反向看仍用同一值。前视 F 从负 Y 看向正 Y。仅对穿过的实例要求提供用途。
- 首次省略 `projected`。如已有消隐输入清单才传入它，按 `repair` 的增减重算。后侧 `rear` 原样保留，近侧 `removed` 去除。与剖切面相贴的零件按材料所在侧判定。
- 在内存中调用 `report, scene = section_members.prepare(section, bodies)`。把返回的实体一起消隐，不能分别投影叠图。用 `sectioned` 查剖切材料，`whole` 保留整件。`local` 仍要在整件上按实际开口补局部剖，未唯一决定的 `unresolved` 会停止生成。此步骤只处理基本方向直线全剖，不替代原生视图或剖面线复核。
- 同一纵剖面内如有贯穿实心件的横杆，先把主轴、螺杆、销或实心手柄逐件登记。给出各自的真实轴上一点与轴向，程序从实体找横孔，复核两侧孔壁和杆体材料。只支持与基本视向正交的两条互相垂直的轴。按[装配图画法](https://courses.gdut.edu.cn/pluginfile.php/671547/mod_resource/content/0/10-2%E8%A3%85%E9%85%8D%E5%9B%BE%E7%9A%84%E5%9B%BE%E6%A0%B7%E7%94%BB%E6%B3%95.pdf#page=8)保留杆身，连接关系需要揭示时只在孔旁局部剖。横截的销和螺栓单独按截面处理。
- `cross_rods` 为 `matched` 时，按所列实例调用 `result, outer, inner = shaft_crossing.prepare_window(section, bodies, host, insert, side="left")`。单侧取实际半剖侧，整宽省略 `side`。两套场景各自整体消隐，练习图可用 `window_paths(result, overhang=0.3)` 的 `clip` 切换到孔内图形，`patches` 填两侧材料，`waves` 画波浪线。外伸量按图线宽度和比例换至模型毫米，仅遮住孔口原线。不得描出闭合遮罩边或把装配切面上的原有接合面填上剖面线。缺杆、多个候选、相交、非等径贯穿或另件遮挡时保留待核项。在原生工程图中仍须单独核实局部剖及装配关联。
- 实心杆端有横通孔，里面装的是轴套时，登记 `solid_rod` 的真实轴线和 `bush` 等配合实例。检索 `eye_seats`。识别到 `matched` 后用 `result, outer, inner = rod_eye.prepare_window(section, bodies, host, insert)`。用 `rod_eye.window_paths(result, scale)` 的 `inside` 同时裁剪内景和 `material` 剖面，`wave` 画在杆身完整的圆柱段上。轴套按自身的剖切状态保留，杆身不通长填线。孔或套筒不完整、存在其他遮挡或不能定位唯一剖界时单列复核。

## 轴和轮毂共用的骑缝孔

发现轴颈和轮毂内孔边缘均有纵向缺口时，先在装配位置配对。不能按两个完整孔计数，也不能要求两个圆弧恰好各占 180°。顺序为确认同一配合圆柱、同一条孔轴、轴向共同范围，然后在实物上核对两片圆柱壁和两侧结合面。

```json
{"shared":{"id":"joint","kind":"split_bore","axis":[1,0,0],"shaft":"s","hub":"w"},
 "models":{"s":"shaft.step","w":"wheel.step"}}
```

- `python scripts/check_stack.py joint.json` 输入两件已就位的 STEP。可选 `origin` 是主轴上的一点。每个 `bores` 结果代表一个共同开口。两个零件的特征仍分别保留。孔轴经过 `center_mm`，方向与给出的装配轴一致。站位取装配坐标沿该方向的有向投影。
- 用 `shaft_extent_mm` 和 `hub_extent_mm` 追查各自圆柱面的轴向范围。`confirmed_bands_mm` 只给圆周连续且两侧存在配合面的范围，端部倒角会缩短它。不得把这段长度写成钻深、牙深或旋合长度。螺纹、合加工、通盲分别查工艺依据。有间隙、错位、缺壁或多段中断时查 `issues` 和 `review`。
- 在上面的全剖 `section` 对象内加 `"split_pairs":[{"id":"joint","shaft":"drive","hub":"wheel"}]`，`models` 中也给出相应实例。已确认的 `solid_shaft` 角色给出主轴方向和轴上一点。剖切面同时通过主轴和孔轴时，程序把开口放入实心轴的 `local`，保留轴的其余部分不剖。偏离孔轴时提示另选剖面。横剖仍按实际切到的材料处理。

## 先算轴向位置

多个零件沿同一方向装配时，先按装配图定好方向和径向位置，再沿这个方向统一列出止挡、端面和有效区间。将下例保存为 `fit.json`，用 `python scripts/check_stack.py fit.json`。也可以把 `stack` 的值直接放入 `review_plan.py` 的 `evidence_checks` 数组。

```json
{"stack":{"kind":"axial_stack","id":"hub","anchor":["shaft",0],
 "parts":{"shaft":{"seat":[22,39],"stop":22},"key":{"land":[0,10],"start":0},
          "hub":{"slot":[0,10],"end":16},"ring":{"face":0}},
 "relations":[
  {"id":"contained","a":["key","land"],"b":["shaft","seat"],"inside":true},
  {"id":"engaged","a":["key","land"],"b":["hub","slot"],"inside":true},
  {"id":"shoulder","a":["shaft","stop"],"b":["key","start"],"gap":0},
  {"id":"press","a":["hub","end"],"b":["ring","face"],"gap":0}]}}
```

- `anchor` 指定一个实例原点的装配坐标。其余数值为各自原点起算的局部毫米数。沿同一正方向量取，标量是端面或点，二元组是有效段。检查键与两个槽时分别量取，扣除不适用的端圆、退刀或倒角。有效牙段另算。
- 有向距离 `gap` 为 B 减 A，贴合或标记对齐取 0。也可给上下限，例如 `[1,null]` 表示至少留 1 mm。`inside` 要求 A 完全落在 B 内，也可写两端最小留量。`overlap` 给两段至少搭接的长度。
- 例中键和轮毂原点均为 22，环为 38。去掉止挡关系，键和轮毂可在 22 至 29 之间移动。只接受 `unique` 的确定值。`unresolved` 分别列各实例范围，极端位置未必能同时取到。`conflict` 列造成矛盾的一组关系。核图时才在 `stack` 内加 `"compare":{"hub":20}`，核实 `discrepancy` 和 `corrections`，切勿用首图反推止挡。
- 要查实物时安装与 STEP 预判相同的 OCP 依赖，在 `stack` 同级加 `"axis":[1,0,0]`、`"models":{"shaft":"shaft.step","key":"key.step","hub":"hub.step","ring":"ring.step"}`、`"contact":["press"]`。每个文件一个实体，文件路径相对于 JSON。各自原点沿轴的实际坐标默认 0。已在装配位置的文件须用 `current` 按实例给齐当前原点坐标。径向位置和角度保持原状。
- `solved` 核对唯一解，`as_drawn` 核对给定方案。检查穿入体积和指定零距离处相向端面的实际接触面积。标记对齐不用列入 `contact`。轴端坐标一致也可能完全错开，名义过盈和简化螺纹的重叠须单独核对。面积只代表该截面存在面接触，仍需确认接触的是目标区域。只读试算，未判断压紧力、承载、装拆路径或工艺公差。

### 总长能不能唯一确定

先查尺寸界线具体落在哪两个面。轮缘间距离、轴肩间距离用 `checks` 分别核对，含外露键头的整机包络用 `overall`。独立复算零件总长和分段，缺一段可按所标总长反求，不以示意图像素比例替代。把两侧的异向局部坐标都换到同一轴，再比较参考图。若仍有差异，保留冲突链和差值，不改动零件尺寸去凑参考值。

给每件加一个覆盖实物两端的局部区间，放在 `parts` 中。在 `stack` 内用 `overall.spans` 逐件引用。突出箱体的螺钉、盖、轴和轮毂也应列入。例如下面的套筒在轴上有轴向游隙。

```json
{"stack":{"kind":"axial_stack","id":"length","anchor":["shaft",0],
 "parts":{"shaft":{"outer":[-6,54],"tip":54},"sleeve":{"outer":[0,12],"end":12}},
 "relations":[{"id":"endplay","a":["shaft","tip"],"b":["sleeve","end"],"gap":[-1,0.2]}],
 "overall":{"spans":{"shaft":"outer","sleeve":"outer"},"reported_mm":60.1}}}
```

此例轴长 60，套筒最多伸出 0.2，故 `length_mm` 为 [60,60.2]。图上读出的 60.1 只用于核对。即使落在范围内，也不能靠它补出止挡。按 `variable_pair` 找变化的外端，回查伸出量、台肩、隔圈厚度和装配间隙。只有 `fixed` 才能直接采用，若还有零件位置待定则单独标记。未给上界会返回 `null` 和缺少相对限制的一对实例。

最短、最长各给出一组满足轴向关系的位置，不能用不同状态下的两个极值拼成一个长度。带模型时自动沿共同轴读取全部实体的实际投影范围，扣除当前位移，另列 `model_overall`。声明区间与实体不合时暂停采用结果。这些是轴向几何界限，配合、干涉与装配工况须另核。

### 核对装后间距

先用 `relations` 的已知接触定位。同一位置的其他要求放进 `stack.checks`，每项沿正向量 B 面减 A 面。不得把待查间隙当成已知定位。示例中已知两端面装好相距 4.6，密封件自由厚度为 5。

```json
{"stack":{"kind":"axial_stack","id":"cap","anchor":["body",0],
 "parts":{"body":{"stop":10,"seat":5.4},"cap":{"base":0}},
 "relations":[{"id":"shoulder","a":["body","stop"],"b":["cap","base"],"gap":0}],
 "checks":[{"id":"packing","a":["body","seat"],"b":["cap","base"],"free_mm":5}]}}
```

`gap_mm` 是所有已知关系下可达到的间距范围。保留两端面的联动，不拿各自的极限位置直接相减。`compression_mm` 的正值表示要压短多少，未给设计允许的装后间距时提请确认。已有依据才在该项加 `gap`，如 `[0,null]` 仅限不得穿入。逐项读取冲突量和涉及的原关系。各自可行还要查 `joint_conflict`，防止多项不能同时满足。未解决的核对项不能作为通过试装的依据。

## 孔系穿过多件时的配准

先确认这些孔确实属于同一安装或钻削关系，并从止口、检具或装配约束取得公共轴。程序在同一装配坐标中逐孔比较。钻套外圆和被钻孔直径可以不同。不会为使结果吻合而平移、旋转某一件，也不会仅凭四角共圆认定为圆周孔系。

```json
{"models":{"guide":"guide.step","part":"part.step"},
 "register":{"kind":"plate_register","id":"holes","axis":[0,0,1],"origin":[0,0,0],
 "uniform":true,"plates":[
 {"name":"guide","diameter":10,"inside":24,"outside":80,"count":4,"pcd":60},
 {"name":"part","diameter":4,"count":4}]}}
```

两个单实体已在各自装配位置时用 `python scripts/check_stack.py plates.json`。给 `diameter` 实体圆柱段直径。必要时用 `station` 指定轴向截点距原点的有向距离，取完整圆柱段内部。多圈同径孔用 `seed` 指定本圈一个实孔轴上的三维点，不用待核的 `pcd` 选孔。角度起点可用垂直于装配轴的 `zero` 向量。也可在 `evidence_checks` 里直接放 `register` 的内容，在各项用 `"centers":{"孔名":[x,y,z]}` 列全已确认的平行孔轴。此时不提供文件、截点和种子。

原生 SOLIDWORKS 会话可直接复用当前已解析的顶层零件实例。名称换为实际实例名，调用 `plate_register.occurrences(spec, components, runner.call, runner.vector)`，其中 `spec` 为上例的 `register` 对象。已扫描实体可调用 `read_groups(spec, models, frames)`，在 `models` 按实例给出本轮的 `faces`，`frames` 逐实例提供点和方向到同一坐标系的两个变换函数。坐标为毫米。

- `registration` 按实际孔轴列出对应、漏位和多余位置。存在同角度错位时只给候选旋转量，具体方位看防转结构和装配要求。
- `common_pcd_mm` 是两侧独立量到的共同直径。先解决 `issues`。名义数字与实测冲突时追溯适用版本和设计依据。内外边距只相对所给的同心圆计算，缺口、台阶及最小保留壁厚另查。几何比对精度不能用作位置度。
- 在 SW 2021 中创建圆周中心符号组前，程序按孔心角排序，避免先跨直径选对角孔造成末孔漏关联。对轮廓简单且留白足够的四孔均布组可沿径向连接。复开核实原孔口成员、中心、分布圆、实际连线和角向尺寸。

## 从同一装配位置画分解练习图

准备已摆在同一装配坐标系中的单实体 STEP，每个实例一份。先确认装配顺序和真实接触轴。把下例保存成 `order.json`，用 `python scripts/draw_exploded.py order.json study.svg`。需 OCP 和 NumPy。

```json
{"models":{"cap":"cap.step","body":"body.step","pin":"pin.step"},
 "plan":{"eye":[-1,-1,1],"scale":0.5,"axis":[1,0,0],"base":"body",
 "layers":["cap",["body","pin"]],"lift":{"pin":[0,0,1]},"gap_mm":3,
 "links":[{"id":"journal","a":"cap","b":"body","at":[0,0,20]},
          {"id":"guide","a":"body","b":"pin","at":[21,0,35],"over":true}]}}
```

沿 `axis` 由负到正列 `layers`。同层可列多枚螺钉，程序只把投影会遮挡的错开。指定 `lift` 可将同层的销或啮合件沿另一方向移开，避开穿过该层的系统线。位移由当前观察方向、轮廓和图面净距确定，输出 `movement_mm`。这是图解位移，拆装先后和运动干涉需另核。

每条 `links` 以装配坐标中的真实接合点 `at` 为起点，可用同轴的 `to` 指定另一端。只有系统线必须经过外轮廓才能看清指向时才用 `over`。检查折点是否指回真孔口及两组并排连接在投影后是否同线。换视向时 `eye` 的三个分量分别选 1 或 -1。

默认图幅随图形调整。可设 `paper` 为 [420,297]，`margins` 为左、上、右、下留边。超出时返回所需尺寸，保留指定比例。`resolution` 为每毫米灰度采样数，设为 0 可只画矢量线。练习图与实际装配体都留在本机。

### 多个装配方向

不同轴的部件先找各自安装的父件。每个实例只放一次，沿原轴分开，子件继承父件的平移。把上面方案的 `layers`、`axis`、`lift` 和 `links` 换为 `branches`。为并排孔指定一组真实连接点。销沿另一方向抽出时，把它接在实际配合的实例上。

```json
{"models":{"block":"block.step","arm":"arm.step","bush":"bush.step","pin":"pin.step"},
 "plan":{"base":"block","eye":[1,-1,1],"scale":1,"gap_mm":2,
 "paper":[420,297],"margins":[32,15,15,15],"keep_clear":[[266,259,410,287]],
 "branches":[
   {"part":"arm","parent":"block","axis":[0,0,1],"at":[[10,0,8]],"jogs":[[24,0,0]]},
   {"part":"bush","parent":"arm","axis":[0,0,1],"at":[[28,0,14]]},
   {"part":"pin","parent":"block","axis":[0,-1,0],"at":[[10,0,8]],"min_mm":15}],
 "auto_jogs":true}}
```

- `at`、`min_mm` 和 `jogs` 用装配坐标及实际毫米，`gap_mm`、图幅和留白用纸面毫米。每个 `keep_clear` 矩形从图纸左上角起给左、上、右、下坐标，保护标题栏及索引。留白检查包括折线的中段。
- `jogs` 最多两次侧移，系统线自动比较折弯顺序。加 `"order":"given"` 可固定为先按轴向，再按所列侧移。若另有真实连接，在 `plan` 加 `"ties":[{"a":"pin","b":"arm","at":[10,0,8]}]`。需要指定补充连接的折弯次序时用例如 `"order":"YXZ"`。
- `auto_jogs` 在放不下、有遮挡或交叉时尝试微调侧移，保留原轴、连接点和最小拉开量。要允许其他排法，可列出 `"layout_options":[{"arm":{"jogs":[[0,32,0]]}}]`。同一视向只计算一次零件轮廓。检查 `layout_edits`、`inspect_guides` 及最终图，候选排法不保证全局最优。夹具先看能否分辨孔口、开槽和销轴，再决定是否换视向。
- 弹簧等曲线在消隐后断裂时可指定 `"shade_only":["spring"]` 并保留正的 `resolution`。这类实例以明暗显示，按实体包围盒留位，须另查装配长度。运动件的工作位置从接触关系求解，其他工况仅在有依据时示意。

## 在装配位置画立体半剖

已配准、每件一个闭合 STEP 的练习，使用 `python scripts/draw_exploded.py quarter.json study.svg`。方案里有 `pivot` 时保留装配位置，用两个互相垂直的剖切面移去朝向观察者的四分之一空间。交线过 `pivot`，平行于 `axis`。转动件要先放到明确的工作位置，密封件自由尺寸不能直接当作压紧后的厚度。练习图用于比较内部结构，不可写回原配合。

```json
{"models":{"body":"body.step","cover":"cover.step","stud":"stud.step","core":"core.step"},
 "plan":{"pivot":[0,0,0],"axis":"Z","eye":[1,-1,1],"scale":1,
         "parts":{"body":"housing","cover":"piece","core":"piece",
                  "stud":{"role":"stud","point":[0,-22,0],"direction":[0,0,1]}},
         "preserve":["core"],"styles":{"body":[45,3],"cover":[-45,2.5]}}}
```

- 先按题意核对 `preserve` 指定的保留件，未指定的逐件用实际切到的平面判定纵、横剖。偏心或斜切紧固件、两面要求不一、要局部剖开的零件先判读，再选切面。已知需要区域处理的肋板或齿形不能用整件规则代替。
- `instances` 列每件处理方式、新面数和实际剩余体积分数。剖面线只画在切削新露出的可见材料上，自动避开遮挡。逐件核对相邻剖面，必要时用 `styles` 指定图面角度和线距（mm）。`resolution` 是每毫米采样数。着色层栅格化，可见轮廓另用 CAD 消隐线。此命令不验证装配间隙、密封或姿态是否正确。

## 标准直齿轮外啮合

先辨轮齿类型及安装条件。只在两件都明确为 20° 正常齿制、未变位且按标准中心距外啮合时，将下面这一项送给 `review_plan.py` 的 `evidence_checks`。斜齿、内啮合、修形或工作中心距有变化时要另取设计依据。只凭外径或碰撞包络不能认定实际干涉。

```json
{"id":"pair","kind":"spur_pair","profile":"standard_external_20_full_depth",
 "given":{"teeth":[24,null],"module_mm":2,"center_mm":60},
 "axial_mm":[[-1,15],[0,16]],"near":1}
```

`given` 可换成独立给出的齿数、模数、中心距或成对的分度圆、齿顶圆、名义齿根圆直径，依次用 `teeth`、`module_mm`、`center_mm`、`pitch_mm`、`tip_mm`、`root_mm`。解得本例另一轮 36 齿。反算出现非整数齿数时查原值，不凑整。已作图的数字另放 `compare`，不会参与求解。小齿数提示查根切及变位，保留题面。

全剖时沿同一轴向给出两段实际齿宽 `axial_mm`。从第一个轴心向第二个轴心量径向坐标，`section.lines` 只返回齿形的表示线。两轮共一条节线，剖面线到粗实线齿根为止。`near` 指啮合处露出齿顶的轮，另一轮只在重合宽度内转虚线。宽度不重合时先查零件装反或轴向止挡。参阅 [GB/T 4459.2 的版次信息](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7A07ED3A7E05397BE0A0AB82A) 和 [广东工业大学齿轮画法第 22 至 24 页](https://courses.gdut.edu.cn/pluginfile.php/671536/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6%E4%B8%8E%E5%B8%B8%E7%94%A8%E4%BB%B6-%E7%AC%AC3%E8%8A%82%E9%BD%BF%E8%BD%AE.pdf#page=22)。

## 端盖和箱体的孔心与止口

按[广东工业大学箱体与泵盖示例第 30 页](https://courses.gdut.edu.cn/pluginfile.php/671545/mod_resource/content/0/9-5%E5%85%B8%E5%9E%8B%E9%9B%B6%E4%BB%B6%E5%9B%BE%E4%BE%8B%E5%88%86%E6%9E%90.pdf#page=30)，先查配合件的安装方向与共同起算，再确定端面孔的定位。对装配坐标系内的单实体 STEP 执行 `python scripts/check_stack.py faces.json`。选相贴两平面各一个材料内部点，单位 mm，可不在同一位置。

```json
{"models":{"cover":"cover.step","housing":"housing.step"},
 "interface":{"id":"joint","kind":"face_register",
              "faces":[["cover",[5,4,0]],["housing",[8,5,0]]],
              "links":[{"id":"oil","use":"passage","centers":[[20,8,0],[21,8,0]]}]}}
```

- 省略 `links` 即自动查两面完整圆口。先核实贴合面积，再看 `coincident` 的各对孔口及凸台。直径可以不同。对面是敞口腔或其他零件时核实 `unpaired`，结合另一个配合件再查。非圆开口另计，不能由此断定全件孔已齐。实体交叠要核对设计是否要求过盈、销或凸台是否触底。
- 有已知功能时按选面次序给两侧真实入口圆心。用 `coaxial` 查同轴，`locating` 查凸台与孔，`passage` 查两孔口是否有重叠面积。相切不能证明连通。相交也只说明入口圆盘局部重叠，须另核实台阶、密封、内部油路与所需通流面积。
- 查 `review.tasks` 中的可疑项。回到同一装配坐标系核对各件定位尺寸和起算方向。入口直径可能是倒角或沉台，不能推定螺纹、配合或位置度。程序不移动装配件，不把接近的孔心自动改成同轴。

## 连接口的端面和轴线

先从装配、安装或检验依据选定要控制的接口与基面。对正对圆孔的平面环口，轴向量到接口端面，横向量到孔轴。另查所给全部实例的最大外形。即使两者恰好等长，整体外形的标注也不能替代接口定位。

执行 `python scripts/check_stack.py ports.json`。每个实例使用同一装配坐标系的单实体 STEP。点取在面内材料上，避开边界、孔内和邻近倒角。

```json
{
  "models":{"body":"body.step","cap":"cap.step"},
  "ports":{
    "kind":"port_dimensions","id":"connect",
    "bases":{"floor":["body",[1,2,0]],"rear":["body",[0,3,5]]},
    "ports":{"out":["cap",[24,8,5]]},
    "shown":[{"base":"rear","target":"overall","value_mm":29}]
  }
}
```

- `bases` 和 `ports` 分别为基面和环口的实例名与三维点。默认核对两组之间全部组合。只需部分关系时给 `"locate":[["floor","out"]]`。按选面法向识别实际端面和孔轴，孔径只作几何证据。
- `overall` 给沿各基面法向的外形及两端的实际实例。核对练习稿时传 `shown`，每条含 `base`、`port`、`target` 和 `value_mm`。分别用 `end`、`axis`、`edge` 表示端面、孔心与孔边。外形使用 `overall` 并省略 `port`。空数组查漏，省略 `shown` 仅算尺寸。
- 依 `proposal` 选择可见端面或原生中心线，按实际绑定和尺寸值复核。共面关系不生成零尺寸。斜向、偏心、多孔环面、止口缺边等留给 `review.tasks` 核实。

## 直移机构的工作范围

夹具、滑台等有活动件时，把**当前开口、最大开口和行程**分开核对。先按装配关系核实工作面、限位、随动组和驱动副。当前姿态只用于定位。工作范围应由闭合和打开两个极限确定，必要时用双点画线表达极限轮廓。若有预留、限位开关、有效旋合或导向长度，须先计入使用条件。

将处于同一装配坐标系的单实体 STEP 列入下例，运行 `python scripts/check_stack.py slide.json`。约定 `axis` 指向开口增大的一侧。两个工作面都应是垂直于该方向且相互面对的实面，分别给出其内部的三维点。两点无需同轴。每个实例只列一次。

```json
{
  "models":{"tool":"tool.step","anvil":"anvil.step","guide":"guide.step"},
  "slide":{
    "id":"opening","kind":"slide_stroke","axis":[1,0,0],
    "moving":["tool"],"fixed":["anvil","guide"],
    "gap":{"moving":["tool",[16,1,1]],"fixed":["anvil",[3,7,7]]},
    "engagement":[{"id":"way","moving_mm":[19,61],"fixed_mm":[52,86],"minimum_mm":7}],
    "shown":{"current_mm":13}
  }
}
```

- `engagement` 列出已核实的有效搭接段及最小要求。沿正轴取当前两段起止坐标，剔除退刀槽和无效牙段。无此约束时可省略。输入 `shown` 核对本图的标注，传空对象即查漏标。省略 `shown` 仅计算。
- 程序在两组间按真实接触面积找最近的相向平面止挡，叠加搭接限制，沿两个方向检查扫过的空间。通过后读 `expected.range_mm` 及 `travel_mm`，并按 `limits` 核实起止要素。最小开口非零时最大开口与行程不相等。缺漏或冲突会给出 `proposal`，补进练习稿后按实际尺寸读回值复查。
- 模块只核对列出的刚性直移关系，组内配合、旋转件、联动件和外部限位另查。非平面止挡、路径遮挡或保守包围范围无法排除碰撞时交给 `review.tasks`，勿将 `candidate_shift_mm` 当成许可行程。

## 齿条的行程与装夹位置

仅在已确认未变位、20° 正常齿制、直齿且按节线无滑动时使用 `rack_pinion`。输入里程取同一参考点。行程以分度圆计算，每转移动 πmz，走一齿距对应 360°/z。参阅 [KHK 的齿轮齿条算例](https://www.khkgears.us/media/1223/converting-to-linear-motion-using-rack-and-pinion.pdf)。

```json
{"kind":"rack_pinion","id":"slide","profile":"standard_spur_rack_20",
 "teeth":20,"module_mm":2.5,"axis":[0,0,1],"radial":[0,1,0],"travel_dir":[1,0,0],
 "lever":{"clamp":"locked","change_deg":18},
 "limits":{"start_mm":24,"low_mm":10,"high_mm":32}}
```

- `axis` 为正转右手轴，`radial` 从轮心指向啮合点。两者的叉乘与 `travel_dir` 同向时为正。本例向负方向走约 7.854 mm。只求大小可省去三方向。给出 `tip_diameter_mm` 可反推模数，`height_to_pitch_mm` 是安装基面到分度线的有向高度，正向朝轮心。
- `rotation_deg` 或 `travel_mm` 可互算，`rpm` 求每分钟位移。转角保留整周。夹紧手柄在同一次装夹中随轮转动才用 `locked`。松开重装用 `reset` 并独立提供实际行程或齿轮转角，否则保留未知。锁紧关系不清用 `unknown`。可动件按图示姿态核对包络、止挡和干涉，只有一个位置的尺寸不能直接当成行程极限。
- 按 `spacing` 里的 `intervals` 个齿距复算总长。可选 `centers` 为两端都在内的同相位中心数，`pitch_mm`、`span_mm` 和 `display_step_mm` 为标注单距、总距和显示分度。若 `repeated_rounded_pitch`，说明总距跟着已取整的单距累积。建模保留完整节距，图样已给的总距与设计理论值分别列明，先查控制要求。小齿数还需复核根切和实际刀具。

## 旋转件与固定件的整段净距

先核实止挡关系、轴向位置和旋转方向。对同轴刚性随动组，把下列配置保存成 JSON，再用 `python scripts/check_stack.py 文件.json`。需要 OCP。每个 STEP 只含一个已放在同一装配坐标系下的实体。文件只读。

```json
{"models":{"hub":"hub.step","stud":"stud.step","support":"support.step"},
 "sweep":{"id":"drive","kind":"rotary_clearance","origin":[0,0,0],"axis":[0,0,1],
 "rotating":["hub","stud"],"fixed":["support"],"travel_deg":[0,360],
 "axial_trials_mm":{"placed":{},"shift":{"hub":-2,"stud":-2}}}}
```

- 按转轴右手方向给出起止角，省略时转一周。若需检查负向区间，可用负起角或反向轴。各候选位置只给相对模型的有向轴移量。只查所列动静两组之间的净距，不查同组内部。另有摆动、滑动及啮合时，不把它们并入刚性随动组。
- `clear_trials` 保留全角区间内通过的候选。只对已知的最小净距设置 `min_gap_mm`。先用轴向间隔和各截面外包圆盘排除无碰撞的部分。其余角段，以实测间隙减去运动件从区间中点转至端点的最大位移及几何余量，仍足够才整段通过。外包体相交不能单独判为干涉。
- `interference` 列出实物重叠的角度与体积。临界接触、距离未解或达到单对预算 `max_samples`（默认 256）仍有开区间时保留 `review`。实际最小净距不能拿离散测点最小值或保守下界代替。仅一项通过也只代表满足这项条件，轴向装夹、配合和活动量另行核实。

## 槽杆极位与滚套朝向

画含直槽的摆杆时，先把驱动销中心的最近、最远位置各画一次，再检查滚套外圆、两端台肩和凸缘。只有曲柄绕固定中心回转、销沿穿过摆杆支点的直槽运动才用下列 `evidence_checks` 项。尺寸为名义毫米值，销的理想轨迹取槽宽中线，不代表已定公差。极位构图见 [KDK 讲义第 75 至 76 页](https://kdkce.edu.in/writereaddata/fckimagefile/KOM%20NOTES.pdf#page=75)。

```json
{"id":"lever","kind":"slotted_lever","pivot":[0,0],"drive":[0,80],"radius_mm":30,"tip_mm":150,
 "slot":{"ends_mm":[30,127],"width_mm":20,"diameter_mm":20,
         "roller":{"stops_mm":[35,51],"plate_mm":[40,48],"length_mm":14,
                   "lip_mm":3,"lip_diameter_mm":24,"min_float_mm":0.1}},
 "pose":{"crank_deg":135,"rpm":60,
         "slider":{"guide":[[0,150],[100,150]],"branch":1,"rod_mm":90}}}
```

- `pivot` 为摆杆支点，`drive` 为固定驱动中心，`tip_mm` 是从支点沿销方向的有向长度，反侧取负。中心距大于曲柄半径时给出极角和臂端弦长。时间比仅用于匀速输入下摆杆的长短行程，臂端弦长不能直接代替偏置滑枕的行程。驱动圆经过支点时方向不定，包住支点则摆杆可回转。
- `ends_mm` 用从支点量到两端净壁的距离，圆头槽勿用圆心。例中销心到支点为 50 至 110，扣除半径后槽端各余 10 和 7。直径取穿过槽板的实际工作段。倒角、侧隙、异形端部和周围零件的全程干涉另核实。
- `roller` 仅用于单凸缘套筒，沿另一根轴给出两端止挡和槽板区间。程序同时要求套筒在两止挡内、有效圆柱覆盖槽板、凸缘留在槽外，枚举两种装法。`low` 指凸缘朝坐标小端，`high` 朝大端。例中可移动量分别为 2 和 0。只有工艺或设计给出 `min_float_mm` 之后才用下限筛选。可用 `flange` 传入待核朝向。多解、零活动量且无依据或两向均不通时单列，不自行编造间隙。画剖视和分解图须沿用相同朝向。
- `pose` 按向右为零度、逆时针为正给出角度和恒转速。滑枕取连接杆与导向直线的交点。沿 `guide` 两点正向取远支为 1，另一支为 −1，按实际装配选择。结果是这一位置的有向速度和加速度，单位为 mm/s、mm/s²、rad/s、rad/s²。相切与无交点分别待核。核对图解时，先统一转向、正负号、单位和图量精度。

## 六角头在沉槽内能移动多远

支架靠边、螺杆能通过时，六角头角部仍可能先碰圆端。用 `evidence_checks` 比较头部、杆部和同一支架上全部螺栓的可用行程。槽中心线为移动方向，位置和孔相对偏距带正负号，长度用 mm。

```json
{"kind":"slot_fastener","id":"carriage",
 "shank_slot":{"ends_mm":[-15,15],"width_mm":6.5},
 "recess":{"ends_mm":[-16,16],"width_mm":10.5,"depth_mm":5},
 "head":{"flats_mm":10,"height_mm":4,"flat_deg":0,"corners":11.3},
 "bolt_mm":6,"hole_mm":6.4,"offsets_mm":[-7,7],"positions_mm":[-8,0,8]}
```

- `ends_mm` 取圆端圆心。`flat_deg` 从横槽方向量至头部一个平面的法线，0° 为对边平行于槽长。`corners` 只接受理想尖角 `"sharp"` 或同轴圆柱截角的实际直径。头部有锻造圆角、非圆截角或台阶时以实际实体复核。不得为通过检查自行减小头部。
- `centred_travel_mm` 给螺栓居中的可用区间。`with_play_mm` 允许在孔内沿槽移位，保持各头互不穿入。检查 `trials` 里的 `outside` 和 `uses_hole_play`。后者给出相对各孔中心的试移量，须核实是否允许偏装。
- 模型只处理同中心线、同朝向的等规格六角头和独立圆孔。截面固定，未考虑歪斜、垫圈、圆角、扳手空间、承压面积及装入路径。这些按实物另查。

## 普通平键的径向位置

轴向装得下还须核对径向位置。确认平键装在同轴的轴和轮毂之间、键底坐实。按[普通平键装配示例第 9.2 条](https://exp.lnc.edu.cn/suite/portal/blob?key=41098104#page=4)核对侧面和顶面。槽的剖面尺寸先查[适用版次](https://openstd.samr.gov.cn/bzgk/std/std_list?p.p1=0&p.p2=GBT1095-&p.p90=circulation_date&p.p91=desc)，还要核对本件实际选用的键宽和高度。

```json
{"evidence_checks":[{"kind":"parallel_key","id":"drive","coaxial":true,"on_floor":true,
 "shaft":{"diameter":22,"over":19},"height":5,
 "hub":{"diameter":22,"over":24.3}}]}
```

- `over` 从对侧母线量起，轴用直径减槽深，孔用直径加槽深。也可只给 `depth` 的实际槽深，或 `radial` 的轴心至槽底距离。各槽只选一个起算方式。`corner_radius` 不能代替槽深。缺尺寸时只用严格不等式筛掉不可能的值，不拿界限作设计值。
- 示例尺寸仅用于演算。键底距轴心 8，键顶距轴心 13，轮毂槽底距轴心 13.3，顶隙 0.3 mm。尺寸可换成独立实际极限值 `[最小,最大]`，尺寸链含相关量时须另核。已确认顶隙范围才给 `clearance`。出现穿入、顶死、极限状态可能接触、径向搭接待核均交给人工或 AI 复核。顶隙为正只说明此处有空隙。
- 三个单实体已经装好时保存下例并用 `python scripts/check_stack.py key.json`。也可在上面的轴向定位任务里直接加 `keys`，程序先试装，再按唯一解检查。实例名按本件替换，`origin` 是公共轴线上任意一点。

```json
{"models":{"S":"shaft.step","K":"key.step","H":"hub.step"},"axis":[1,0,0],
 "keys":[{"id":"drive","shaft":"S","key":"K","hub":"H","origin":[0,0,0]}]}
```

程序从键的质心识别径向，核对实际轴孔圆柱面、键底接触面积、顶面在轮毂槽底上的投影覆盖和穿入体积。只用于居中对称、平底、全长啮合的普通平键。轮毂槽有台阶、轴线不唯一或局部遮挡时检查相应截面。侧面配合、承载能力及所需顶隙由设计依据确定。实测结果不能自动批准改模。

## 楔键工作面与圆头槽

先分键型。[楔键示意](https://elearning.gdpepe.edu.cn/res/resources/2018/04/15/13/fe43e301-1862-40b3-a6f9-bde2cf14b908.pdf#page=12)中上下工作面贴合，两侧留隙。中国标准项目分开查[键槽剖面](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=0AA44773CADD776C673386537E9DC1C7)和[普通楔键](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=A923FEF1E83879F1156449D19779F7F6)。题面另有制式时按题面复算，装配简图不能消除零件尺寸冲突。

```json
{"evidence_checks":[{"id":"key","kind":"wedge_key","width":6,"shaft_width":6.2,"hub_width":6.3,
 "shaft_offset":0,"hub_offset":0,"shaft_tip_room":3,
 "key_top":[[4,14.04],[36,14.36]],"hub_roof":[[8,14.08],[30,14.3]],
 "slope":0.01,"on_floor":true,"coaxial":true}]}
```

- 三个宽度可给单值或独立上下限。偏移量为键中心相对各槽中心的横向有向距离。正负侧隙分开算。只有方端键对完整半圆槽端才给 `shaft_tip_room`，沿轴向从方端量到槽端最深处。程序按角点验算，不能用槽比键长就判能装。
- 两条工作线各用两个点，依次是同一装配坐标系内的轴向坐标和距轴线的径向高度。沿轴正向升高为正斜度。只按共同区间的两端算顶隙。单端贴合、斜度方向相反、局部穿入都进入复核。缺尺寸时仍检查已有证据。
- 现成 STEP 沿用上节 `check_stack.py`，在对应 `keys` 成员内加 `"kind":"wedge_key"`，有确认的有向斜度才给 `slope`。程序按实际轴颈区间查上下接触面积，按 `shaft_collision_x_mm` 或 `hub_collision_x_mm` 回到干涉位置。未写键型却识别到斜顶时先提请确认。限平底、两侧平行的直矩形楔键。倒角、卸荷或带头结构另查，几何接触不能推定预紧力。

## 叉耳与凸台是否装得进

销孔同轴还要查两侧净隙。对已按装配位置放好的两个 STEP，用 `python scripts/check_stack.py joint.json`。例中销轴方向是 Y，坐标为毫米。

```json
{"models":{"A":"fork.step","B":"eye.step"},
 "joint":{"kind":"clevis","id":"pivot","axis":[0,1,0],"origin":[40,0,15],"fork":"A","eye":"B"}}
```

- 也能在已解析的 SOLIDWORKS 装配体里调用 `clevis_joint.occurrences(job["joint"],components,runner.call,runner.vector)`，按实际实例名传两个组件。程序读实体孔壁、相邻端面和实例位置，沿同一正向求内侧开口、单耳实宽和两侧间隙。两边不同孔径也要查。STEP 还计算整件相交体积，能发现离开销孔后才出现的干涉。
- 只有轴向尺寸时用 `review_plan.py` 的 `{"kind":"clevis","id":"pivot","ears":[[-12,-8],[8,12]],"eye":[-7,7]}`。各段用同一原点，`gaps_mm` 依负向、正向排列，负数表示该侧重叠。实际有要求时给 `side_min_mm` 的两个最小净隙。无要求时仅判断名义空间。
- `eye_too_wide` 表示平移也放不下。仅偏置时给出 `shift_limits_mm` 供复核，检查周边、配合和运动范围后再决定，不能自行改配合或尺寸。有倒角、沉台、分片孔、座面不明时改查实际支承面。剖视图遮挡不消除实体冲突。

## 锥销小端朝向和多段接触

销与孔一起反向时仍可能贴合。先从零件图确认小端相对键槽、油孔或指定面的方向，再对准装配。不能默认小端都朝上。按图用 `start` 表示轴的负向，`end` 表示正向。

- 只有数字时在 `evidence_checks` 中使用下面的形式。每个连续锥孔段单列。销可以轴向试移，各孔段在同一坐标系。只有所有段的位移一致、方向有独立依据时才给共用位移。缺少 `narrow_at` 自动转复核。

```json
{"kind":"taper_pin","id":"fit","narrow_at":"end",
 "pin":{"span_mm":[-10,10],"diameters_mm":[4.4,4]},
 "bores":{"A":{"span_mm":[-8,-5],"diameters_mm":[4.36,4.30]},
          "B":{"span_mm":[-5,5],"diameters_mm":[4.30,4.10]},
          "C":{"span_mm":[5,8],"diameters_mm":[4.10,4.04]}}}
```

- 有实体时执行 `python scripts/check_stack.py pin.json`。示例的 `origin` 是销轴与主轴的交点。沿销轴量取各孔壁内部须有接触的代表位置，列入 `bores`。例中轮毂两壁和轴身分三处核对。`witness` 指向已独立确认相位、整件位于交点一侧的参照件。`small` 表示参照件在小端侧，`large` 表示在大端侧。也可直接给 `narrow_at`。不能根据待查锥孔或销本身反推参照。

```json
{"models":{"hub":"hub.step","journal":"journal.step","dowel":"pin.step","key":"key.step"},
 "seat":{"kind":"taper_pin","id":"pin","axis":[0,0,1],"origin":[25,0,40],"ratio":"1:50",
 "pin":"dowel","bores":{"hub":[-7,7],"journal":[0]},"witness":{"part":"key","side":"small"}}}
```

只采纳最外层 `trial_available` 成立的位移。局部解、分段接触和参考件位置可用于追查误装。测的是名义锥面及其沿轴的实际接触范围，不能由此断定配铰余量、压紧力和拆卸空间。

## 从配对锥面确定轴向位置

先确定内外锥确实负责同轴贴合，装配轴有统一正向。沿轴记录两站的**直径**和间距，按有符号的直径变化率求重合位置。大小端反向、锥度不同、延长后相交但实体没有重合段时，不能用这对锥面定位置。不要把单边斜度当作锥度，不用示意图比例反推锥面公差。圆锥标注可查 [GB/T 15754—2025 的现行信息](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=C23AF6AF93CAE3BD30F1895AE521399A)。

只有尺寸时，给 `review_plan.py` 的 `evidence_checks` 增加一项。每件使用自己的轴向坐标。可留一个直径为空，同时给锥度和小端在起点还是终点。先算外锥相对内锥的平移量，再用独立的特征站位 `align` 回代。

```json
{"kind":"taper_seat","id":"mate",
 "female":{"span_mm":[14,34],"diameters_mm":[10,14]},
 "male":{"span_mm":[-3,22],"diameters_mm":[9,null],"ratio":"1:5","narrow_at":"start"},
 "align":[{"id":"cross","fixed_mm":20,"moving_mm":8}]}
```

有 STEP 时运行 `python scripts/check_stack.py cones.json`。先配准径向位置和姿态。程序区分内外锥、核对真实接触面、周向支承及试放后干涉。并列多个候选时，按证据补充轴上点 `origin`、`ratio` 或两件原坐标中的选面站位 `female_at`、`male_at`，不能取最大的锥面。

```json
{"models":{"body":"body.step","stem":"stem.step"},
 "seat":{"id":"cone","kind":"taper_seat","female":"body","male":"stem","axis":[0,0,1],
         "cross_bore":{"diameters_mm":[4,4],"angle_deg":0}}}
```

`cross_bore` 可省。用于两根径向孔轴均与主轴相交的情形，依次给内锥件和外锥件孔径，给两条无向轴线的预期夹角（0 至 90°）。孔被切成多段仍按实轴去重。核对轴向偏差及夹角，分别识别错层和转角错误。只在 `trial_available` 成立时使用 `translation_mm` 作为试放位移。孔轴对正不足以证明流道畅通。公差、过盈、压缩、密封和接触压力仍须各自依据。

## 比例草图的依据

只在题目要求比例草图时采用指定教材的整套比例。没有课程依据则列出影响结果的不同条件，先解决会改变结构的差异。

- 用 `{"kind":"sleeve_study","id":"muff","exercise":true,"shaft_mm":20,"joint":"butt"}` 比较对接套筒。题目指定 [图 7.1 的比例](https://d2t1xqejof9utc.cloudfront.net/files/16515/MachineDrawing.pdf#page=139) 时给 `style=length_3`，若题目指定 [另一组公式](https://www.questionkaka.com/files/NGINEERING-DRAWING-22207-Model-Answers-Summer-2019.pdf#page=2) 则给 `style=length_3_5`。两者套长与外径配套使用。不能用答案中的单一数值反选规则。
- 有加粗的半搭接轴端且题目用图 7.2 时，改为 `joint=half_lap`，核对搭接量、肩间距离和骑缝处的鞍形键。轴端未开键槽的弧形接触不同于嵌入轴槽的键。键的工作长度 `key_run_mm` 乘斜率才是高度变化。键宽、高另查，练习比例不能套到实物。用 `compare` 核对 `key`、`length_mm`、`bore_mm`、`od_mm` 等。
- [带轮的连续腹板](https://d2t1xqejof9utc.cloudfront.net/files/16515/MachineDrawing.pdf#page=167) 与分立的轮辐要看端视图和实物。轴向剖切贯穿环形腹板厚度时画材料剖面。纵向通过轮辐时另按肋板处理。题干要求的结构与题解不符时，保留分歧。
- 作焊接接头简图时把母材边界、接头截面、焊缝与符号分别检查。点焊需显示重叠板和熔核位置。只在题目明确单问符号时省去实物图。先辨图例和制图体系，不能把外文习题中黄铜、青铜等材料图例带入本机模板。国内机械图先查 [GB/T 4457.5 的适用版本](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7EB2BD3A7E05397BE0A0AB82A) 和本件约定。

## 铆接练习与剖切路径

用于 [Machine Drawing & Modeling Lab 第 18 至 21 页](https://www.methodist.edu.in/web/uploads/files/MDM%20Lab%20Manual%20OU%20Machine%20Drawing%20.pdf#page=19) 这类指定教材比例的练习。按题目指定头型查独立头部剖面。装配示意图里通用的半圆头不应覆盖题干所给的盘头、锥头或沉头。此处比例不用于成品选型、承载校核或加工设计。

```json
{"id":"joint","kind":"rivet_study","profile":"lab_rivets","head":"round_sunk",
 "thickness_mm":10,"diameter_mm":20,"joint":"double_strap","pattern":"zigzag",
 "rows":2,"through_column":1,"bevel_deg":10}
```

在 Skill 目录执行 `python scripts/draw_rivets.py joint.json practice.svg`。按同一比例对齐第一角法剖视和断开的俯视，标注以 mm 表示。输出只能写入新文件。也可放入 `evidence_checks`，用 `compare` 独立核对 `pitch_mm`、`margin_mm`、`row_pitch_mm`、`grip_mm`、`width_mm` 和 `rise_mm` 等实际尺寸。

- 已知直径时用 `diameter_mm`。仅在题目采用教材估算时换为 `"diameter_rule":"6sqrt_t"`。取整或选标准直径须另有题目依据。板边倒斜取 `bevel_deg`，边距按贴合处边缘量到杆心。参阅 [搭接示例](https://d2t1xqejof9utc.cloudfront.net/files/16515/MachineDrawing.pdf#page=179)。
- `joint` 用 `lap`、`single_strap` 或 `double_strap`。铆钉为单排 `rows=1, pattern=single`，或双排 `rows=2` 并取并列 `chain`、交错 `zigzag`。对接时排数按接缝一侧计。题面另给节距、边距、排距或单块盖板厚度时分别给 `pitch_mm`、`margin_mm`、`row_pitch_mm` 和 `strap_mm`。
- `through_column` 从左侧第 0 列起，选直剖穿过的铆钉列。相邻列错半个节距时，只画后方超出板面的可见钉头。省略列号时改用穿过各列中心的阶梯剖，折点不得穿过钉头。对照 `section_centers_mm` 和 `behind_centers_mm` 逐列检查。
- 八种练习头型为 `snap`、`high_button`、`pan`、`cone`、`round_sunk`、`flush`、`flat`、`truss`。盘头再给 `edge_radius_mm`，用相切条件连接肩圆角和顶弧。单圆弧按弦长及矢高反求半径。沉入量与外层板厚分别检查。

## 螺钉从哪一侧穿入

先用孔标注或特征确认哪段是通孔、哪段为螺纹。仅凭光杆和孔壁直径不能定螺纹。核对装配中螺钉头、通孔和螺纹的先后，再回到**独立的零件投影**核对方向。开口夹两侧的孔和螺钉同时画反时，装配仍可能无干涉。

用 `python scripts/check_stack.py joint.json` 读取已按装配位置摆放的单实体 STEP。下面尺寸仅示范字段，长度用 mm。

```json
{
  "entry": {
    "kind":"fastener_entry", "id":"lever",
    "clearance_part":"lever", "thread_part":"lever", "bolts":["s1","s2"],
    "clearance_mm":6.6, "shank_mm":6, "thread_wall_mm":5,
    "drawing":{"offset":[0,0,1],"arm":[1,0,0],"head_side":[0,1,0]},
    "frame":{"hub_mm":20,"stem_mm":10}
  },
  "models":{"lever":"lever.step","s1":"left.step","s2":"right.step"}
}
```

- `thread_wall_mm` 填实体中已确认的螺纹段实际圆柱直径。两零件连接时分给 `clearance_part` 和 `thread_part` 两个实例名。SW 已解析实例可用 `fastener_entry.occurrences(spec,components,call,vector)`，同配置只读一次。
- 原图的 `offset` 从轮毂轴向中点指向伸出杆所在的一端，`arm` 沿杆径向向外，`head_side` 从螺纹指向头部。程序由轮毂孔与偏置杆圆柱识别装配中的前两方向，绕任意轴旋转不改变三方向的相对左右关系。其他结构可在 `frame` 里直接给本件同一对有向特征 `offset` 和 `arm`。若缺少独立依据，同时略去 `drawing` 与 `frame`，只能核实螺钉头相对实体孔壁的位置。
- 仅有实测方向时，用证据项 `kind=fastener_entry`，在 `pairs` 逐组给 `id`、`wall_head_side` 和 `bolt_head_side`，可加原图和本件的有向特征。结果 `from_head_to_thread` 为穿入方向。有 `clearance_side_reflected` 要先复查孔壁手性和投影方向，不能只翻螺钉。漏件、孔口不唯一、退刀槽、倒角遮去端面、垫片隔开头下支承时单列复核。方向通过后还须核实承压、旋合、工具空间与装入路径。

## 按工序判断定位是否充分

把确认的定位接触按实际次序放进 `evidence_checks`。先确定这道工序要求控制什么，再看支承留下的运动是否会改变这些量。以下两组接触能控制通槽的深度和侧向位置。若要控制槽端，再向 `required` 加一个槽端点和沿槽方向的法向，此时还缺轴向定位。

```json
{"id":"slot","kind":"fixture_constraints","mode":"fixture",
 "locators":[{"id":"base","points":[[0,0,0],[12,0,0],[3,6,0]],"normal":[0,0,1]},
             {"id":"fence","points":[[2,0,3],[10,0,3]],"normal":[0,1,0]},
             {"id":"pad","role":"auxiliary"}],
 "required":[{"id":"side","points":[[1,2,6],[11,2,6]],"normal":[0,1,0]},
             {"id":"depth","points":[[2,1,3],[2,4,3],[8,3,3]],"normal":[0,0,1]}]}
```

- 所有点在同一坐标系中，用 mm。面的位置和方向由分布在有效接触区的三个不共线点表达，单点只约束该点的法向移动。给出 `axis` 和轴上一点表示短圆销定心，轴上两个站位表示长配合，再给垂直轴的 `normal` 时只限制该方向，可表示已知接触方向的削边销。两销孔距误差和配合间隙另算。
- 夹紧 `clamp`、辅助 `auxiliary`、未接触 `inactive` 不参与定位。浮动支承 `floating` 只填已经核实的等效点，未知作用填 `unknown` 交给人工或 AI 确认。不要为了达到六个约束把所有接触都当成固定支承。
- 要求可以给点和法向、轴及站位、单独的转角方向 `rotation`。明确需要全定位时才给 `"required":"all"`。缺要求时只列现有能力。逐级查看 `stages.rank_gain`，对 `uncontrolled` 的未控点，用返回的平移和绕 `origin` 的微转方向检查为什么缺定位。运动向量只表示方向。接近退化时暂缓下结论。
- 实际夹具中重复限制同一方向要复核装配和冗余接触。按基准优先级复核时用 `"mode":"datums"`，后续基准只取先前尚未限制的方向。先后顺序、接触范围和代号仍按确认的检具方案。这里的理想刚体一阶分析假定接触持续，不能单独证明力封闭、夹紧稳定或几何公差合格。
- V 形座的实体试放若无干涉，`line_support` 会按每侧实有接触区内两个站位检查支承轴线。核对端向、绕轴转角时，沿用其 `locators`，再列入该工序的要求。短支承只在单站接触时按实际站位单列。

参考[定位原理与工序要求](https://www.zstp.edu.cn/__local/2/7F/49/A393901DABEE2340BF8B485763E_58A7399B_102F7BF.pdf#page=19)和[夹具定位约束分析](https://www.sciencedirect.com/science/article/pii/S073658450400119X)。

## 从实际接触求定位极差

在 `evidence_checks` 中给圆柱截面的轴向 `axis` 和测量方向 `measure`。先把实际定位圆柱放到支承上，再以同一状态求工序基准在测量方向的投影。只算直截面的位置，轴向按端面另核，倾斜、变形和形状误差需另有依据。

```json
{"id":"height","kind":"locating_error","axis":[1,0,0],"measure":[0,0,1],
 "support":{"nominal":32,"fit":"h7"},"up":[0,0,1],"angle_deg":90,
 "reference":"negative","other":{"limits_mm":[50.97,51]},"coax_diameter_mm":0.018,
 "allowance_mm":0.06}
```

- V 座给对称方向及开口夹角，或由实体试放的两侧 `contacts` 取向外的 `normal` 组成 `normals`。单一平面只核法向位移。先确认各极限直径仍有实际接触。心轴定位时改给 `"support":{"nominal":32,"fit":"H7"}` 和 `"pin":{"nominal":32,"fit":"g6"}`，去掉 V 座参数。已知定值给 `limits_mm` 两个相等的实际尺寸。代号和极限冲突时保留疑点。
- 心轴接触需确认。任意方向给 `"contact":"free"`。固定贴紧给 `"contact":"seated"` 和从心轴中心指向孔心的 `shift_direction`。若只知单向变动且包含零位，才取 `one_side_bound`。接触未明保留任意方向的外界，推给复核。最大径向偏离、单向含零的界限与稳定贴紧时一批件的变动范围要分清。
- `reference` 取 `center` 表示轴心，`positive` 或 `negative` 表示测量正负方向的母线。定位面和被测面为同一圆柱时不填 `other`，两处使用同一实际直径。另一独立外圆给 `other` 和该截面的同轴度直径带，已确认理想同轴才填零。另一轴心只填 `coax_diameter_mm`。无依据不要把同轴误差算成零。
- `variation_mm` 是两极限之差，`at_min` 和 `at_max` 给出对应状态。只有已明确分配给定位的误差份额才填 `allowance_mm`，不可把练习里的分配比例套给生产件。与例解核对可用 `comparison_mm` 和其显示步长 `comparison_step_mm`。

推导见[单边和任意边接触的极限位置](https://fztr.file.gkfz.net/pdf/989daa68906a3b9d8d5873b84eeb0ecd.pdf#page=24)及[误差相关时的极限法](https://www.mw1950.com/cn/article/pdf/preview/10.3969/j.issn.1674-1641.2021.02.024.pdf)。

## 圆柱在 V 形座上的位置

先从图中确认真实支承段和入座方向。对称槽的理论尖点由两条斜面延长线相交得到。槽底有退刀槽时不能把槽底当尖点。按[夹具定位例题](https://elearning.gdpepe.edu.cn/suite/portal/res?key=18485488#page=20)，半夹角 α、半径 r 时，轴心在理论尖点上方 r / sin α，接触点离对称面的距离为 r cos α。先查该点是否确实在斜面内，再算相关工序尺寸。

在 `review_plan.py` 的 `evidence_checks` 中给一项。用同一个高度原点，开口和退刀槽用全宽。只有需要相切的水平挡面才填 `stop_mm`。

```json
{"id":"locate","kind":"v_seat","angle_deg":90,"rim_mm":18,"opening_mm":24,
 "relief_mm":4,"floor_mm":5,"diameter_mm":20,"stop_mm":29}
```

- 例中 `stop_gap` 约为 −1.142 mm。负值表示当前姿态相交，正值表示还有距离。出现 `stop_overlap` 时先分清工件和夹具各自所处工况。反算的 `contact_diameter_mm` 仅帮助排查，不修改给定直径。
- 若给 `"diameter_limits_mm":[19.88,20.04]` 代替 `diameter_mm`，按 `variation_mm` 中的 `axis`、`top`、`bottom` 分别取轴线、上母线、下母线的最大变动量。只考虑直径的影响。接触超出斜面或碰槽底时不得据此认可定位。
- 实体用 `python scripts/check_stack.py seat.json`。先配准圆柱轴向位置和绕轴角度。以 `up` 指向槽口，保持轴向、转角不变，只沿横截面移动工件。程序查实斜面法向，分段核对真实圆柱面、退刀槽、开孔和其他零件。多个支承对可按标称直径、夹角、原工件轴上一点 `origin` 或目标横向位置 `transverse_mm` 区分，横向正向为 `up` 叉乘 `axis`。只在 `trial_available` 成立时取 `translation_mm` 试放。沿轴的实际接触段在 `contacts[].spans_mm`，仍需确认装夹稳定性。

```json
{"models":{"base":"base.step","round":"round.step","jaw":"jaw.step"},
 "seat":{"id":"support","kind":"v_seat","block":"base","stock":"round",
         "axis":[1,0,0],"up":[0,0,1],"diameter_mm":20}}
```

## 识别外端承压面

先确认螺母、垫圈或压盖的用途。外端压紧时令装配轴指向自由端，`support` 取直接承压的那个实例。有垫圈就先认垫圈靠哪一面，再以垫圈支承螺母。浮动、槽内限位、双螺母对锁时不可假定外端压紧。用 `python scripts/check_stack.py seat.json` 只读试算。各 STEP 已按装配放置，可带其他可能相碰的单实体。

```json
{"models":{"end":"washer.step","fastener":"nut.step"},
 "seat":{"id":"clamp","kind":"terminal_seat","external":true,
         "support":"end","moving":"fastener","axis":[0,0,1],
         "thread":{"male":[23,51],"female":[0.5,9.5],"tip":52}}}
```

- 程序沿实际轴线检查相向平面的交叠。只有接触区能从四周支承轴线时才用作候选。外缘局部擦碰保留在 `contacts`，不得当成止挡。平行孔轴不唯一时给 `origin` 指明轴上点。带凸出止口的压盖用 `setback_mm` 指明从伸入端到肩面的轴向距离。
- 位置按模型坐标点乘单位轴向量取，单位 mm。`male` 和 `tip` 分别取外螺纹有效区间及轴端，`female` 从螺母承压面向外量有效区间。按真实倒角和不完整牙修正。设计有要求才指定 `min_engagement` 或 `min_projection`。未给 `thread` 时只看贴合与相交，不能据此认可旋合。螺栓估长方法见[广东工业大学课程第 19 至 21 页](https://courses.gdut.edu.cn/pluginfile.php/671535/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6%E4%B8%8E%E5%B8%B8%E7%94%A8%E4%BB%B6-%E7%AC%AC2%E8%8A%82%E7%B4%A7%E5%9B%BA%E4%BB%B6.pdf#page=19)，教材比例不能替代本件的实测量和工艺要求。
- 只有 `trial_available` 成立才将 `translation_mm` 作为候选位移，核对轴端、装配顺序和过盈设计。干涉体积按实例列在 `trial_overlap_mm3`。不据此改原配合或判定装拆、承载。只有尺寸时，可用 `review_plan.py` 复算 `{"id":"ring","kind":"terminal_seat","external":true,"span_mm":[10,16],"contacts_mm":[5,14]}`，列被移动件从承压面起的实际轴向区间和已证实的可承压端面位置。此时未检查实体。

## 装配后的方头与六角

优先读取明注的正多边形尺寸。用 `prism_faces.measures(6, {"side": 9})` 换算对边和对角宽，保留原始依据到最后一步。方形改用 4。可在 `facets` 单项内加 `given`，只给一个明注的 `side`、`across_flats` 或 `across_corners`。对照 `actual_mm`、`expected_mm` 和有符号的 `dimension_deviation_mm` 核对模型。差异仅用于核实名义几何，无权判定制造质量。图线上量到的近似宽度不能改写边长。

有可见面数要求时，先把零件置于装配姿态，再按最终观察方向量取。对单独的已定位实体，在 `step --view-checks` 对应视图给 `facets`。示例从正视观察竖直的六角头，取 Z 为 5 的截面。

```json
{"F":{"facets":[{"id":"nut","from_view":"U","at":5,"sides":6,"profile":"outer","count":3,"symmetric":true}]}}
```

`from_view` 是沿棱柱轴观察的端视方向。`at` 用模型轴坐标，取完整平面中间，避开两端倒角。`sides` 取 4 或 6。内六角已沿轴线剖开时，改用 `socket` 查背侧面。若同一截面有多个正多边形，用端视图中的 `center` 指定中心。要求左右对称才写 `symmetric:true`。核实投影面数及各面宽度，再看配合件是否遮挡。程序给出的 `profile_turn_deg` 是候选端视角度，逆时针为正。只用于独立作图选向，不能据此旋转已约束的零件。实际切面和已核准的装配关系优先。
