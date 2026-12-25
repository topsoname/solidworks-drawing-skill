# 从工序模型核对粗车和板件下料图

先确认当前要交给操作者的状态。按[工序输入](operation-input.md)分出本序将形成的表面、留给后序的结构和要检查的项目。对照同类工艺样图定主视、方向和尺寸起点。工艺卡明确的起算面、检验条件和专用要求要保留。以下检查按适用范围选用，不向其他工序推广。

仓库根目录在 PowerShell 下运行 `.\process.cmd 命令 输入.json`。本页命令只读 JSON，圆角选位还需一张原生 BMP。尺寸、纸面坐标用 mm。模型和图纸必须来自同一批工作副本，改了配置、重建了剖切或变更了文件后，要重新采集受影响的数据。原始读回和检查点保存在本机工作目录。

## 选视图和现场读数

1. 用 `rough-layout` 比较本序的 `paper_options`。输入 `units` 为 `mm`，`stage.drawing_kind` 选 `rough` 或 `plate_blanking`。`overall` 包含实物外形 `extents`、已核实测值 `measurements` 和对应尺寸名 `bindings`。回转体用 `length`、`diameter`，板件用 `length`、`width`、`thickness`。每项须有对应的外形尺寸，不能把相邻各段相加交给操作者。
2. 把最大外形、加工与检验项目列入 `required_features`。每个视图用 `features` 记录能直接判明的项目。逐张试去掉，保留承担独有信息或为剖切、局部定位必需的视图。剖视须交代 `stage.internal_features` 中的本序内部结构。按 `stage.reference_order` 复核同类样图顺序。粗加图所需的二维视图多于成品图的 `stage.finished_views` 时，用 `extra_reason` 指出具体新增信息。
3. 将二维视图、标注、标题栏和技术要求的占用一并纳入候选方案，比较可读的图幅与比例。先在 A4 上找合适比例。所有候选方案都无法把符号和尺寸读清时再扩大图幅。按真实笔画复核字与线、剖视字母、箭底、界线和引线。尺寸包围框相交只能用来筛选待查区域。
4. 粗加图的 `view_review.working_views` 只计二维工作视图。先完成二维排版，`fit_after_2d` 表示随后在剩余空白中加一张本序模型的原生轴测小图。优先左下角，按空位等比缩小，必要时换一处空白。小图不承担标注，不改变原有布局、图幅和标题栏比例。已有小图时 `check_native` 表示复查其实际引用和占位。板件下料不用这个默认值。
5. 新建粗加图用 `process_rough_picture.finish` 生成一张独立的原生轴测图。工作副本接口 `api` 提供 `blank`、`require_copy`、`vec` 和 `call`。整图排好后用 `after_layout(request, plan, doc=doc, api=api)` 得到 `stage`、`frame` 和 `fixed`。按重建后的技术要求实际文字范围检查图框和公差表，保留剖视标题及同套图签。只做排版试算时可省去文档及其接口。将上述结果、工作图、工序零件、接口、刷新方法 `refresh` 和最终二维画面路径 `before` 传给 `finish`。需要从开口侧看时可用 `orientation` 指定模型已有的等轴测视向。
6. 插图前按模型的标准或自定义视向求实体极点。先用完整的标准比例比值判断能否放下，再按同一处障碍物或原生图线的右边和上边找空位。复核实际视图选择边距、图框、技术要求、图签及其他图线。没有可用空间时保持二维排版。`preferred` 只调整小图的纸面大小目标。
7. 二维内容改动后，在工作副本里重新读取上述 `after_layout`，调用 `reflow`，用 `previous` 传入上次读回的 `view`。只调整已有且未锁定、未被手改、无从属视图的小图。传入未占用的 `before` 路径和 `capture(doc, path)` 回调。程序暂时隐藏这一张小图，回调按验收时相同的重建倍率、纸面位置和截图倍率保存原生 BMP，随后程序恢复显示。重新计算位置和独立比例，复用原视图。截图或校核失败时不保存工作图。
8. 复开和异目录复开只读复核。用对应的二维画面和最近一次结果的 `view` 作为 `finish` 的 `before`、`expected`。再次调用 `process_turning_projection.assign_views` 时，将同一记录传给 `picture`，其余投影用原二维视图名核对。向 `check_result` 提供同倍率的纯二维画面与完成图、实测图框、当前小图、调整前后两份原生关联凭证及 `turret_proof.compare`。重排时另传调整前那张小图的 `previous`。逐项核实其他视图、尺寸、图签和技术要求未变，新增图线只占新小图的范围。
6. 用 `rough-print` 对照原生证据 `proof` 与 `display`，`stage` 取 `rough_turning` 或 `plate_blanking`，`units` 为 `mm`。按实际视图名和尺寸名核对应显示的数字、数量与符号。再用下面的专项检查核实这些尺寸确实量到了相应要素。

### 相同投影可能表示不同结构时

有两份仅在待核结构上不同的全平面模型时，可做形状对照。把本序实体放在第二份。先核实原点、方向、单位和装夹一致，再运行 `project 对照.json 本序.json --same-frame` 并指定实际的 `--front` 和 `--up`。只有差别与本序加工或检验有关时才纳入。模型有多处无关差别时，先分别隔离待核结构，一条无关的边不能证明此处形状。

在 `rough-layout` 的 `stage.shape_checks` 中用每个待核结构的名称对应这组完整比较结果。`stage.source` 填本序提取的 `model_digest`、`config` 和 `geometry_signature`，`stage.setup_view` 填本序的 `front` 和 `up`。每个基本视图用 `projection` 记录 F、R、U、B、L、D 中的实际方向。显示隐藏线时明确给 `hidden_lines: true`，否则不依赖虚线判断。

程序逐段比较实际显示的实线和虚线，忽略只换了来源的同样线条。若只有一个方向能交代这处结构，即使该图没有独立尺寸也保留。多个方向都能说明时，按其他项目、对齐和参考图位置选取必要的视图。图幅和二维视图数都相同时，优先让操作者直接看到本序实体的特征棱，其次看虚线，最后才靠对照中某条边的消失来辨认。结果中的 `view_review.shape_checks` 给出可追溯的投影段及三维边。轴测小图不承担这项判断。此项不代替外形尺寸、其他标注或原生显示复核。普通回转件无需为了这项检查另建模型。

## 回转件

| 命令 | 输入与用途 |
| --- | --- |
| `rough-radii` | 输入 `stage=rough_turning`、`units=mm`、`view`、当前工序模型的 `report` 与同批 `scene`。明确给出的附加要求按 `specs` 中的 `face` 和 `requirement` 对应。选位时再给 `frame`、`usable`、`bitmap_sha256`，追加 `--bitmap 未标圆角.bmp`。复核时改给 `proof`、`display`，可以用 `expected` 对照选位。 |
| `rough-turn-choices` | 在起算端和分界已知、局部肩距的标注方式可选时，按真实直长、一般公差、指定接触长度和直接控制要求比较轴向尺寸方案。 |
| `rough-turn-plan` | 输入 `stage=rough_turning`、`units=mm`、本件回转轮廓报告 `profile` 和轴向起算规则 `station_rule`。从台肩、端面和实际孔口排出唯一受控尺寸。 |
| `rough-blank-paper` | 按实测板件和图纸留白规划主视及板厚投影，核对板面符号所需空间和原生对齐。 |
| `rough-turn-paper` | 按三维轮廓和实测模板规划图幅、比例、母子视图与标注占位，读回后核对原生视图及比例。 |
| `rough-turn-scope` | 按 `route` 核对 `profile` 和 `gap`，复测本序外圆、内孔及明确留到后序的环槽。 |
| `rough-turn-layout` | 给出 `request`，以本序模型、纵向视图和当前图纸样式排尺寸。带实际读回时核对整组标注，见下节。 |
| `rough-readback` | 在 `rough-print` 的四项输入外，给 `faces`、`view` 与实际轴向 `axis`。按需给 `profile`、`required` 和建图时的 `station_rule`。核对每个轴向量的两端实面。带定位规则时合查同一图纸上有轴向尺寸的纵向投影。 |
| `rough-gap` | 需要两模型的摘要、配置、相同的 `transform`、实体覆盖 `coverage`、修剪后真实面量测 `observed` 和要求的 `minimum_mm`。先核实成品被包含，再核对每个面对。接口失效时只允许用可验证的几何下界排除不可能成为最小值的面对。 |
| `rough-deferred` | 输入上述 `gap`、粗车轮廓报告 `profile` 及工艺指定的 `deferred`。用 `side`、直径变化比 `diameter_ratio`、`diameter_mm`、两台肩跨度 `span_mm` 定位，必要时给 `start_mm` 与 `end_chamfers`。核实留给后序的锥段、圆角和实际直段。 |
| `rough-limits` | 合并 `drawing`、`gap`、`basis`。后序锥段给 `deferred`，存在圆角时给 `radius_scene`，其中必填 `scene`、`view`，复用同一批 `specs`、`metrics` 和复开时的 `expected`。有普通等边倒角时可给 `bevel_rule`。逐项查原生关联、直径、倒角、轴向定位和余量。按检查点回到具体的视图、尺寸或轮廓位置。 |
| `rough-lands` | 把同一批 `rough-limits` 输入放在 `assessment`。需要核实夹持或测量的实际接触长度时，再给 `minimums` 列表，每项为本次扫描的 `face` 和 `minimum_mm`。 |

剖开一圈环形圆角可能看见上下两条弧。先还原一处实际圆角，再对同要求的多处圆角比较合并表达。相邻两处能清楚表达时选一处指引并标出数量。不能仅因进刀方向、内外圆或刀具不同就要求拆注。是否能共用一条尺寸，与刀具能否一次切出是两个问题。[GB/T 16675.2—2012](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D802C7D3A7E05397BE0A0AB82A) [第 4.2.2 条](https://img.antpedia.com/standard/files/pdfs_ora/CN-GB/cf0/GB_T%2016675.2-2012_8125.pdf#page=3)给出相同结构要素的简化注法。工艺要求若有差别，要保留对应差别。已明确逐面附加要求时，普通半径读回不能证明这些要求，程序会指出所涉及的组和尺寸。

同一段连续圆柱两侧的轴肩，沿截面核对两端的相接圆柱直径、台阶高度、圆角半径和相反的端面法向。两处结构镜像且要求一致时，即使中间圆柱较长也可合注一个带数量的半径。这个判断针对这对局部结构，不能从整件外形或数值相同就推定其他圆角也相同。其他相邻同要求圆角继续按实际轮廓和读图距离比较。可对照[清华大学出版社教材的尺寸简化说明](https://www.tup.tsinghua.edu.cn/upload/books/yz/051109-01.pdf#page=9)。

连续环槽和凸环都沿三维轮廓逐道核对两侧面、柱面、端部圆角及其附加要求。先比较按凹槽和按凸环识别时各覆盖了哪些实面。优先覆盖完整的一排，覆盖相同时选所需标注较少的表达。三道凸环两侧各有一道同规格的根部圆角，应合计六处。若只看中间两条槽就会漏掉首尾两处。反过来，三道凹槽也不能只算中间两道凸环。半径和附加要求相同的各端合注一次，只有一端带圆角时核对具体哪一端。某一处宽度改变要单独标清宽度，仍相同的半径可以合注。依据为[GB/T 16675.2 第 4.1、4.2 条](https://img.antpedia.com/standard/files/pdfs_ora/CN-GB/cf0/GB_T%2016675.2-2012_8125.pdf#page=3)和[ISO 129-1 第 7.8.2 条](https://www.uc3m.es/pruebasacceso/media/pruebasacceso/doc/archivo/doc_dtaapd-norma-une/dibujo-tecnico-ap.arpldis-norma.pdf#page=44)。数量前缀按本项目样图使用。

各道左、右两端半径不同时，优先把两种标注指向同一道槽或凸环的同一侧投影，便于照着一处加工整排。按各成员到整组的距离、引线和周围空白比较。可接受一处清楚穿过细尺寸界线的交点，避开箭头、接点和实体棱边。两端放不开时分别选同组其他位置。SOLIDWORKS 可能漏列或重复列出[可见轮廓边](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetVisibleEntities2.html)。逐个试选真正需要的落点，列表不能唯一识别时，在实测圆弧范围内用射线选取。每次核实当前视图、弧心、两个相切端点及支承面。先保持整组原排法，调整屏幕显示比例和平移量重取全部落点，图纸比例不变。各个显示状态都无法选全时，才按组比较其他代表弧，每次只排除当前显示状态下已失败的落点，重新排布后逐个验证再创建。尺寸界线已由原生线段明确时，按实际交角比较路线，避免一个像素的粗细变化引起移字。额外笔画、近接和过粗的交叠仍核实图面。变更显示状态或创建标注后清除临时对象。复开时仍要核对所选圆角及全部成员。

`rough-limits` 仅支持已经核对的 `GB/T 1804-2000 m`。
按[一般公差](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D783B2D3A7E05397BE0A0AB82A) [第 5.1 条](https://ecoreprap.com/wp-content/uploads/2025/10/General-Tolerance-GBT1804-2000.pdf#page=5)区分一般线性尺寸和倒圆、倒角高度。判别过渡圆角还可对照[零件倒圆与倒角](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D75B1BD3A7E05397BE0A0AB82A)。决定开口槽形状的半圆不得因标有 R 一律套用边缘倒圆表。结果只表示固定对位、成品取名义几何时的尺寸变化影响，仍要结合本序装夹、工艺卡及成品公差核实实际加工余量。

读回时先看 `nominal_meets` 和 `stock_status`。前者只查工序与成品两个公称实体之间的距离。后者为 `not_evaluated` 时没有完成尺寸影响评估，`review_sizes` 表示至少一组需查看，`no_size_alert` 仅表示已评估的尺寸项目没有提示。按[《机械制造基础》加工余量说明](https://jx.gdgm.edu.cn/skills/portal/blob?key=38715278#page=9)区分各工序的极限尺寸。当前检查固定成品公称几何，取粗车外圆下限或内孔上限，直径差除二。实际相邻工序的最小余量还取决于后序尺寸极限、装夹与形位误差。

- `stock_review.attention` 按对向端面、内孔、外圆、留直柱的锥段归并，附视图、尺寸位置、实面与不利组合。`stock_attention` 在整图和直段检查里同步显示。原生关联缺失或实体检查未通过时，先读 `checkpoints`。
- `opposing` 仅用同一组尺寸计算两相向面的余量和。换起算面或整体轴向平移不改变这个和。取一半是该组合能同时留给两侧的上界。两面的独立最小值可能出现在不同组合，不能直接相加代替它。`fixed` 另给每个起算面下所有组合共用的平移范围，沿模型正向为正，空值表示不存在。只对已配对端面成立，不能直接拿它调整装夹。
- 默认用 `gap.minimum_mm` 检查公称实面，尺寸影响单列提示。`complete` 只表示请求的检查已完成且没有阻断项。工艺卡明确要求在粗车图尺寸极限内仍保持该值时，可传 `reserve_policy={"basis":"size_limits","anchor_mm":0}`，整图任务放入 `verify`。起算坐标按本件确定，重合的端面还须给本次扫描的 `anchor_face`。此时未能覆盖的交接位置和低于目标的下界都进入检查点。程序不改尺寸、不推定新的公差或批准状态。

**工序卡与实面互查**

`wall_regions` 列出粗车直段与各成品面正长度相交的轴向区间。按实测最近面、轴线、内外侧和半径配对。成品槽底、退让段、锥面和伸到台肩下的相邻轴段单列。有后序数据时，可在整图任务 `verify.diameter_cards` 或 `rough-limits` 的 `diameter_cards` 给出卡片。下例为虚构数据。

```json
[{
  "basis": "示例工序卡中的外圆",
  "surface": "outer",
  "stages": [
    {"name":"精车", "nominal_mm":20, "deviations_mm":[-0.08,0.04], "max_offset_mm":0.05}
  ]
}]
```

- 行从粗车之后开始，末行基本直径对应成品模型。同一段可分多道，尺寸、公差、偏心和单边切除要求按[直径工序表](operation-input.md)的 `diameters` 方式填写。粗车行 `@rough` 来自实测轮廓和图框等级，复开以原生尺寸读数再核算。虚构例中若粗车为 Φ24±0.2，则同一截面最小单边切除量为 (23.8−20.04)/2−0.05 = 1.83 mm。
- 只核对有实际对应关系的圆柱直段。内孔用 `inner`。同径多处需要区分时，可给 `station_mm`，取粗车模型轴向坐标中直段内部的实际位置，也可用 `rough_diameter_mm` 区分不同粗车直径。已证实同一段外圆在后序开槽时可对两侧共同核算，仍保留分开的实面编号和区间。位于边界、槽底或推迟加工的锥段时返回候选面和原因。可用 `finished_digest`、`finished_config` 绑定成品版本及配置。
- `diameter_cards.reports` 按卡给出命中实面、各道切除量与至末道的总量。极限不明可填 `unknown_limits: true`，偏心须有依据。分开检查图上尺寸与卡上声明的余量。同一截面按理想平行轴圆柱复算，轴向窜动、形状误差和实际装夹另核。未给卡片时，沿用上面的公称模型核对。

`rough-lands` 把尺寸链还原到切点。沿一段圆柱的实际轮廓，从两台肩跨度扣掉两端圆角或等边倒角占用的长度。端面平直部分则用两个边界的半径差和各自的过渡量计算，整圆端面量到轴线。内外台肩的轴向投影可以交叠，逐段检查真正相接的表面。反算只用于复核，图面不增加封闭尺寸。

尺寸极限按同一图框的 m 级、名义角度和理想形状计算。合注的各个圆角分别变化。同一个台肩定位尺寸多次出现时保留同一变量。结果给出 `cylinders`、`planes`、`terms`，若直段在极限处消失或达不到指定接触长度，`checkpoints` 标明所涉视图、实面、标注内容和不利组合。没有给出接触要求时，只查长度能否保持为正。夹爪形状、量头位置、刀具可达性和装夹稳定性另行核实。

### 在建图前按本序核对实体

`rough-turn-scope` 接收 `profile`、`gap` 和 `route`。按模型轴线坐标递增顺序列出本序外径 `outer_mm`。可加 `length_mm`、`inner_mm`、`through` 与 `end_recesses`。内径列表留空数组表示整个中心留实，左端有凹部而芯部留实的情况仍须登记凹部。每处端部内凹给 `end`（坐标小端 `start`，大端 `stop`）、`diameter_mm` 和 `depth_mm`。这些输入由已确认的工序要求提供，不能从待查的粗车体照抄。投影视图翻转不换序。

本厂普通粗车在 `route` 中给 `defer_small_steps_mm` 填 2.3。建模前先按成品相邻台阶高差合并留料，外圆取大径、内孔取小径、端面取靠外面，再核算保留面的加工余量。程序用真实相邻母线和肩面复查粗车实体，报告仍在的径向或轴向小台阶及其关联面。对薄壁、窄槽和异向端面不按轴向宽度直接判定。此值仅是小台阶高差界限，不是各面的留量。

只在明确推迟外圆环槽的任务上给 `route.outer_grooves="deferred"`。重新调用 `process_gap_native.capture_gap` 取得成品圆边及两侧实面。程序从成品同轴柱面沿圆边追到两肩，分开记录槽底直段、两侧平面间距、包含入口圆角的范围。在这个范围逐段核对本序的直线、倒角和圆角。两侧台阶不等时保留工序明确控制的轴颈。连续外圆上少留材料时，`cuts_mm` 列出实际出错的轴向区间，`short_by_mm` 给出少留的单边量。这里仅核对有圆柱底面的外圆凹段与登记的回转轮廓，不据此确定槽的功能、刀具或装夹。其他工序需要开槽时，照实给本序外径序列和槽尺寸。

本序明确要求贯通一段外圆且确有提前切槽，实际轮廓能唯一恢复时，结果仍为 `hold`，附 `restoration`。必须保留原模型。在已准许制作工作副本的独立会话中，给 `process_turning_rebuild.rebuild_empty` 一个新建的空白零件、原三项输入与 `call`。它只建回转几何。另存后重新读 `native_profile`，以原成品、原对位、原要求重新测 `capture_gap`，由 `check_new_body` 校验新轮廓全段、圆角、内孔、回转体积和工序内容。材料、属性、后续出图及交付仍由原工作流程处理。工作模型中的几何修正不能恢复已经切掉的实物材料。

### 从工序三维和图纸模板确定视图位置

先由同类样图和已核实的本序加工内容定方向。外形就能交代的轴只留纵向视图。需要看到内台肩、孔底等结构并且样图采用端视与纵剖时，选用这对视图。端视交代剖切位置，直径、总长、台肩、孔深和过渡尽量集中在纵剖。同类图有不同剖法或开口不回转对称时，另按实际结构选图。

`rough-turn-paper` 使用 `rough-turn-plan` 的四项输入，另给以下现场数据。按 A4、A3 和其余确有需要的工艺模板依次比较，同时检查水平和竖直占位。尺寸数字、箭头、标题栏与技术要求按纸上实际大小计算。

- `reference` 给出相对本件坐标的 `front`、`up`，有同轴端视时再给 `parent_from`。例如正面沿 `+Z` 方向回看，向上为 `+Y`，轴向为 X，则从 `+X` 或 `-X` 端按同类样图选母图。核对孔的开口端和剖视方向。
- `templates` 的每项给图幅 `paper`、内框 `frame`、主要布图区 `field`、标题栏等占用矩形列表 `fixed`、本模板可见轮廓的实际线宽 `line_mm`。矩形依次给左、下、右、上。用 `process_rough_scale.print_widths` 读取[文档线宽](<https://help.solidworks.com/2021/english/SolidWorks/sldworks/hidd_print_line_weights.htm?format=P&value=>)。字高、平均字宽、首层、层距与箭头用当前模板的 `style`，和下节共用。
- 模板加载后，在独立工作副本中调用 `process_rough_template.native_form`，从[图纸格式草图](<https://help.solidworks.com/2021/english/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.ISheet~GetTemplateSketch.html>)读取内框、标题栏线段和块实例的实际变换，核对图号、名称、图类、比例的属性链接。用本序文字、原生字高和字体，通过[注释范围](<https://help.solidworks.com/2021/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.INote~GetExtent.html>)读取 `note_space.size` 和插入点到左上角的偏移 `inset`。试排的边距由调用方给定。正式模板和图纸格式不改写。保留标题栏的字号和属性联动，名称放不下再单独调字号。
- 优先用各图幅本次实测的 `note_space`。未实测插入点时，用 `notes_mm` 给技术要求的整块宽、高，左上角暂作插入点。先试右下，再试左下。以本序端面位置、直径、总长、可用直段和真实线宽筛选能表达细节的比例。按 [GB/T 14690](<https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=C111329A862219BCCCAAF32E14FF4CD0>) 的[比例系列](<https://qr.csupress.com.cn/uploadFiles/102/2481/pdf/%E9%99%84%E5%BD%95%E2%85%A1%EF%BC%881%EF%BC%89.pdf#page=24>)列出方案，保留表号。只用第一表时给 `use_second_table=false`。还要在原生显示复查所有细节。
- `comparison` 列出各图幅、比例的试排结果。选定 `plans` 中从零起算的序号，按每个视图的投影原点定位。试排记录不含可写入的几何引用，生成视图后须重新获取三维对应的边。大端面、孔深、圆角、倒角、引线和文字的实际落位均须复核。

原生端先用现行工艺工程图模板新建工作副本并核实图纸格式、投影法和文档属性。调用 `process_turning_projection.assign_views` 时传入本件同目录模型、输入、所选序号、工作副本和模板校核、实际显示刷新函数。用本序三维摘要、配置和母图朝向核实来源。在母图中用穿过真实轴线的剖切线建立纵剖，原生中心水平对齐，试移母图确认纵剖跟随并复位。同一轮复跑传入首次建图返回的各原生视图名，只重新核实。

读回时在原输入上加 `index` 和 `observed`。后者给实际 `paper`、图纸比例数对 `sheet`、标题栏比例文字 `title`、技术要求位置 `notes` 和原生剖视标题位置 `caption`。位置为图纸上的两数坐标。按原顺序给 `views`，各含 `name`、`type`、`alignment`、`parent`、`visible`、`scale`、原始变换数组 `matrix`。变换里的平移使用 SOLIDWORKS 原生米值。无母图或标题时相应字段为 `null`。保存前、复开和异目录复开使用同一方案。此处只核对单比例图幅与投影关系，仍须执行标注、可读性和交付检查。

### 同一张粗车图的规划、标注和读回

`rough-turn-layout` 读取同一次建图的数据。先用 `request` 做规划。能直接核实的内容包括总长、外径、内径、轴肩定位、内凹深度、相邻窄段的共端、轴线及真实圆角数量。初查结果 `plan_only` 不代表存在图纸。落点、真实箭头、圆角引线和图面净空要在本次原生显示上检验。

- `request` 保留 `rough-turn-plan` 的四项输入。再给本次纵向视图的代号 `view`、本次三维和实际投影的 `scene`、纸面数据 `paper`。后者含可用框 `frame`、预留区域列表 `reserved` 和当前模板实测的 `style`。预留相邻投影、剖面名称、技术要求和标题栏。矩形按左、下、右、上排列。
- `station_rule` 的 `common` 或 `chain` 分别从 `datum` 所在端共基准或顺次定位。沿 X 的低坐标端用 `"-X"`，高坐标端用 `"+X"`，其他轴同理。默认沿同类工序参考图选一个实际端面，反向视图也沿用该实面。只有本序明确要求两端独立控制时才用 `split_common` 或 `split_chain`。以 `bridge` 指明由总长及两侧尺寸间接确定的外圆段。各段用唯一的 `diameter_mm` 或两端实际坐标 `ends_mm` 确定。必须直接标出的外圆段列入 `direct_segments`，不把该要求自动改成间接控制。
- 同一端既有连续肩距又有从端面直接量取的肩面时可用 `mode="mixed"`。给出 `datum` 或 `bridge`，按模型上的轴向坐标把需要从各自端面直接量取的目标列在 `from_end_mm`。每端首个肩面已直接控制，无需重复列入。其余目标从前一肩面量取。已有明确测量关系时直接按该关系建图。
- 在允许比较标法时，用 `rough-turn-choices`。传入 `stage=rough_turning`、`units=mm`、`profile`、已核实的 `basis="GB/T 1804-2000 m"` 和 `datum` 或 `bridge`。可给 `direct_segments`、`from_end_mm` 和 `diameter_groups`。有等边倒角时另给本次 `bevel_rule`。只在本序需保证接触长度时，在 `minimums` 逐项给出本次外圆的 `face` 及 `minimum_mm`。不确定的接触长度留空，程序不会补成现场要求。
- 要直接从允许的方案中选择，在 `station_rule` 内使用 `mode="auto"`，并将上述 `basis`、起算条件、可选条件及适用的 `bevel_rule` 放入该对象。`stage`、`units`、`profile` 仍放在原层级。写入倒角时仍给任务本身的 `bevel_rule`。不变更已指定的端面、分界、直标要求和总长。分别检查每段的实际直长下限。先保留可直接读出的槽宽，再比较各段直长波动占名义直长的最大比例 `largest_fraction`，同等时选端面起算次数较少的方案。属于工序图排版选择，不能当作新的公差等级。
- 比较结果中的 `plans` 列出各候选的 `station_rule`、`axial` 和 `lands`。可按现场条件另选其中一条规则试排。`width_mm` 是肩面跨度范围，`straight_mm` 是扣除两端过渡后的直长范围。自动选择时，`rough-turn-layout` 在 `plan.linear.selection` 记录选项，原生复核在 `checks.selection` 重新读取图上尺寸与实面。直接读数、接触下限或反算范围改变时给出具体位置。径向台面及实际两阶段余量仍由 `rough-lands` 和 `rough-limits` 检验。对照[阶梯轴的分段尺寸](https://courses.gdut.edu.cn/pluginfile.php/671542/mod_resource/content/0/9-3%E9%9B%B6%E4%BB%B6%E5%9B%BE%E7%9A%84%E5%B0%BA%E5%AF%B8%E6%A0%87%E6%B3%A8.pdf#page=14)和[切槽工步](https://courses.gdut.edu.cn/pluginfile.php/671542/mod_resource/content/0/9-3%E9%9B%B6%E4%BB%B6%E5%9B%BE%E7%9A%84%E5%B0%BA%E5%AF%B8%E6%A0%87%E6%B3%A8.pdf#page=20)。
- 有明确切断或翻面修端依据时，可在 `request` 同级给 `parting`。用 `state` 指明刚切下 `cut` 或已修切断端 `faced`，`free_end` 是本次自由端对应的模型方向，如 `+X`。`axial`、`kerf`、`cut_length` 见[切断站位和宽度](operation-input.md#棒料切断与末件夹持)。机床轴向与模型轴向分别给出。核对两外端真实平面、总长名义值与本序范围，复开后追到唯一原生总长。不会把刀口位置、后序总长或行程终点另标到本序图上。图纸极限与实面余量另验。
- `radius.frame` 为实际图框，`radius.usable` 为本次可用框。附加圆角要求 `specs` 可参与分组核对。普通半径写入不能替代附加要求。已确认的一般 45° 倒角给 `bevel_rule`，其中 `form` 为 `ordinary_45`。若按技术要求统一给出未注倒角，另给 `general_mm` 并核对本张原生文字。密封或导向面按实际功能分别控制，不能给所有锥面套 C。
- 已确认的一般等边倒角默认按本序实际轮廓自动分组。相同的重复要素可在一个代表处写数量，例如 [2-C1 图例](https://enfijournals.enfi.com.cn/yssben/article/pdf/20220204#page=2)。先识别同一串台肩，再比较顺着轮廓找另一处的距离和写一条完整引线所需的空间。距离比较只用于排版。不同规格穿插时不越过中间一处拼组。图样已有逐处表达要求时，可设 `bevel_rule.grouping` 为 `individual`。有统一说明时，核实本张可见技术要求和对应的每个实面，单独的倒钝、去毛刺不产生 C 值。
- `callouts` 按实际标注分组。`groups` 统计同尺寸的所有实面。程序把实面数量写入 SOLIDWORKS 原生尺寸前缀，实测值不覆盖。代表倒角保留原生关联，同组其余倒角按本次实体逐一还原。`source=repeat` 指向同一个尺寸，不能把未单独引线的成员算成第二条原生标注。核实各自的位置、数量、实际边长和局部范围。
- 无内腔的轴件在纵向投影上直接量取外圆倒角。逐个核实整条可见斜母线、相邻端面圆边、锥面、接点、边长和实际锐角。主参数显示补角时仍需独立读回锐角和线性值。整组都能在同一次显示状态下取到实体才写入，临时放大或平移后恢复原窗口，核实投影变换没有改变。
- 轴向尺寸先试整组排在同一侧，按视图四周的实际空白比较上下或左右方案。图内有独立净空的内凹就近标在腔内。贴近轮廓时先换引线、层次或字位。窄段按数字和两端箭头在纸上的实占长度决定外标。外标挤到相接段时，两支箭头在实际共端合为一个实心点。不同视图间不拼接箭头。
- 内凹入口与轴向基准同端时，直接标到凹底。异端入口的内肩仍从统一基准定位，用总长和实测位置反算从入口到肩面的实际深度。两种情况下都检查真实入口、底面、台阶顺序和轴向留量。剖视图箭尖能直接落在已选有限实边时无需折弯，圆边的投影不能按剖面实边处理。箭头可以外放，数字应落在引出一侧的空白处，避开轴线、相邻箭头和剖面线。
- 用 `rough-readback` 核对整图时，`view` 指主要纵向视图。一起提交该图的全部原生 `proof` 和 `display`，并提供 `profile` 与 `station_rule`。按每个实际视图的比例、方向和配置核对带有轴向尺寸的水平或竖直投影。检查 `longitudinal_views`、`measurements` 和 `datum`，再由 `datum.recesses` 对照入口、凹底及深度。端视图的直径不能参与轴向定位。两个视图即使使用同一个尺寸名，也须独立读回视图名、实边、尺寸线及数值。相同标高的环形外肩面和内孔底面按两张实体面分别控制。同一对实面不重复控制。诊断时用 `view` 和 `name` 在图上定位，用 `faces` 对照当前模型。多视图核验不会自行增加视图。
- 布置轴向尺寸时考虑合标后的整段文字、界线和实体轮廓。同侧相近的沿边引线尽量把文字横线排齐。中间台阶的直径界线会穿过邻近的倒角引线时，检查能否在实际直段内标注。按当前模板实测，可在 `request.paper.diameter_ink` 给出直径符号的占宽 `symbol_mm`、起始空白 `leading_mm` 和以末位数字为键的末尾空白 `trailing_mm`。均为纸面毫米。用同一文档属性和字体的原生显示核对符号、数字、回转轴线及箭底，复开重新核实实际笔画。未给出留白时按完整字位试排。
- 粗车纵向外形视图默认按 `station_rule.diameter_groups="auto"` 处理。先沿真实轴向轮廓识别环槽打断的同一外圆。用直径尺寸自身的两条细实线跨过所有间断，整段外圆标一次。同一段外圆上连续等径的槽底另计数量并指向一处。读回时先核对所指圆柱的轴向范围和表面积，再逐段复核两侧实线、指引端、槽底数量及每段圆柱的实测值，分别计算各自的实长和余量。一排等径凸环同时形成间断外圆时，再核对两端轴颈是否与全部环间圆柱同径、同用途且属于同一排。三道凸环之间有两段小径，连同两端轴颈可合标 `4-Φ34`。独立轴肩和剖视不套用这条规则。工序需分段控制时可设为 `individual`。依据为 [GB/T 16675.2—2012](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=B417261FEA72D7DFA7511F436BCC5344) 的[附录 A.3 图 A.4](https://www.mechdoc.cn/res/standard/drawingandaccuracy/GBT%2016675.2-2012%20%E6%8A%80%E6%9C%AF%E5%88%B6%E5%9B%BE%20%E7%AE%80%E5%8C%96%E8%A1%A8%E7%A4%BA%E6%B3%95%20%E7%AC%AC2%E9%83%A8%E5%88%86%EF%BC%9A%E5%B0%BA%E5%AF%B8%E6%B3%A8%E6%B3%95#page=19)和[第 4.2 条](https://img.antpedia.com/standard/files/pdfs_ora/CN-GB/cf0/GB_T%2016675.2-2012_8125.pdf#page=3)。
- 同一段外圆上等宽、等间隔的连续环槽，用 `station_rule.width_groups="auto"` 分别合注槽宽和槽间实体宽。`3×9` 指三道槽各宽 9，`2×6` 指相邻两槽之间两段材料各宽 6。等宽、等间隔的凸环按同样方法分清环宽和环间净距。三道凸环各宽 9、两处环间轴向间隔各为 12 时，分别标 `3×9`、`2×12`。各自量到两侧实际台肩面，不能用圆角间的直线长代替槽宽，也不把两种宽度当成节距。保留首段定位、总长和指定单独控制的尺寸。只合并同向连续的直接跨度，公差仍按每段独立累计。各段直径和圆角数量另算。外形视图缩小后数量和数字放不下，程序恢复逐段标注，亦可指定 `individual`。读回时核实数量、挂接面、其余成员的三维跨度及每段极限。
- 按[GB/T 4458.4 第 4.2.6 条及图 16](https://qn1-next.xuetangonline.com/16763712342492.pdf#page=7)，位置不足时可在共端用圆点。先检查数字、箭头和实际尾线，能清楚外标就保留。尾线越过相邻界线、两支箭头重叠或隔一短段的箭底相撞时，同一层相接的两个端点一起改为原生实心圆点。另检查连续短尺寸的读图顺序。若两支外标箭头各自伸到对方数字的中心下方，也优先采用一个共用点。以模板字宽试排，用原生字串的起点、锚点和实际箭长复核。此判据用于比较排法，是否碰字另查实际笔画。各段实测值与总长维持原控制关系。没有圆角的轴也检查箭头两翼是否与旁边的尺寸线相交。
- 此类轴可将一条[原生中心线](https://help.solidworks.com/2021/English/SolidWorks/sldworks/HIDD_DVE_DETAIL_CENTERLINE.htm?format=P)沿相继的同轴圆柱延长。逐面核对首段关联、当前两端、覆盖的圆柱和最终伸出轮廓的距离。缺段或多出重合轴线均需调整。在可覆盖两端的方案中，优先从直段最长的实面开始，向两端延伸。原生延长线恰停在相邻台肩或两支承共用一个端面时，先比较其他实面和允许范围内的外伸量。指定外伸量时保留给定值。两段轴线只在端点碰到时不能当作同一条。试排时先按实际纸面比例把两端倒角所占长度扣除，再判断轴线能否从轮廓伸出本工序要求的 2 至 5 mm。 直接打开已有外形视图时，若首次选取失败，先由视图加载投影曲线与圆柱支承面，核实变换没有改变后重试全组。逐段生成中心线时，若中间的槽底圆柱两侧母线无法取得，可试用槽两侧相同外圆的相对母线。须单独记录所选两实面和覆盖的轴段，根据两母线实际端点复算中心线，并验证能覆盖本段且与两端接续。轴的最外两段各自关联实际端段，不借用此法。
- 倒角引线默认跟随工艺模板。短斜边上箭头挤占轮廓且沿边方向有空白时，可给 `bevel_rule.leader` 为 `along_edge`。按 [SOLIDWORKS 的沿边引线样式](https://help.solidworks.com/2021/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swDetailingChamferDimLeaderStyle_e.html)处理。只在新建、未保存、无其他倒角标注的单张工艺副本中设置。该选项影响整张图，须逐个检查所有显式倒角。斜引线应从实际斜边一个端点连续延长至折点，横线承托完整的 C 尺寸。另一端露出短线、缺少实线连接或变为箭头式均需重新排版。此时记录的 `extension_mm` 是纸面端点至折点的距离。箭头式则表示箭尖超出斜边的距离。均不参与三维倒角尺寸计算。
- 可选的 `verify` 包含 `rough-gap` 用的完整 `gap` 输入和本次核实的 `basis`。已有本序直径序列时，一并给 `verify.route`，在首次写入和每次核验中复查，单独用 `rough-limits` 时放在输入顶层 `route`。后序锥面用 `deferred` 数组。对某个实际圆柱或端面有接触下限时，按 `rough-lands` 给 `minimums`。给定后先检查名义覆盖、面匹配和余量，再落第一条尺寸。无这些输入时，只检查本张图的标注，未校核成品与工序实体之间的余量。

在已经获准并登记的单张工作副本中，宿主先建立原生视图和必要的公共标记。随后调用 `process_turning_sheet.apply_profile(batch, job, refresh=refresh, capture=capture)`。其中 `refresh(m)` 更新当前文档的实际投影和显示，`capture(m)` 返回同一文档此刻的原生 BMP 路径。圆角在其他尺寸已显示后选位。选择母线时核对视图、两端和圆柱面。需要切换窗口比例才能取到正确轮廓时，在插入前重新核对整组母线，最后恢复窗口。保存前与两处复开均在相同的窗口状态与缩放下重建。

复核时在原任务顶层增加 `proof`、`display`，并将首次落点作为 `expected`。每条原生尺寸读回实际视图名 `view` 和箭头属性 `arrow`。检查 `checkpoints` 中的视图、原生名和具体控制量。上下游连带影响见 `checks.linear.affected`，需补验的项目见 `pending`。只有能用实际关联确定的对象才给出 `control`。已存在部分标注时保留现场，禁止补写一套覆盖。复跑完整工作图时把首次结果中的 `expected` 作为关键字参数单独传给 `apply_profile`。`written` 只计新增项，复跑应为零。

**圆角箭头复核**　同一落点先比较两种箭头方向。剖切轮廓、回转母线、可见的整圈或半圈投影和尺寸界线都参与检查。用箭头的实绘长度和宽度检查两翼，另查尾线和相邻折点。读回时同时取 [ArrowSide 属性](https://help.solidworks.com/2024/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDisplayDimension~ArrowSide.html)和实际方向。自动状态要看重建后的显示。图面复核仍需检查文字、剖面线及邻项。

`radius_arrow` 指明压线的尺寸、代表圆弧、对应实面、箭尖和相交线段。若已核实实面，不重复报漏标。只读命令始终保留现场。在登记的整图工作副本上，`apply_profile` 只在有实测碰撞、整组问题都限于箭头方向、首次计划中的实面和落点都相符、原方向仍有空间时恢复原生箭头方向。调整清单见 `corrected`。重新读取全部关联和尺寸，若复核不通过则恢复之前的方向，保留检查点。缺少原始落点、其他关联改变或只有清晰的方向差异时不改已有尺寸。

## 板件下料

先对成品和本序只读模型分别调用 `process_slot_projection.native_plate`，读取两侧板面轮廓、实体和配置。用已确认的坐标配准和下料厚度比对轮廓。本序的开口槽、短臂、贯穿圆孔、槽底半径、边口倒角和两向定位集中在正视槽形的主视。侧视只承担板厚和两个板面符号。

`rough-blank-paper` 输入 `stage=plate_blanking`、`units=mm`、`source`、`stock`、`registration`、`datums`、`templates` 和 `style`。技术要求和比例系列同粗车图幅入口。另给两项实测或样图依据。

- `reference` 给 `front`、`up` 和板厚投影所在一侧 `thickness_at`，可取 `left` 或 `right`。第一角画法，右边放左视，左边放右视。
- `symbol_mm` 给板面符号从接触点沿外法线的长度、沿板面方向的最大单侧伸出量。按实测的两项占位试排，保持原生字高。一起比较两视图连同标注的左、中、右留白和技术要求上方可用高度。

用 `preference.index` 选出 `plans` 中的候选。在模板工作副本上调用 `process_slot_projection.assign_plate_views`，从主视建立水平对齐的原生投影，试移后复位。复跑用原生视图名核实同一对视图。复核参数与 `rough-turn-paper` 一致，两个视图都要给实测中心 `position`，单位毫米。将选定方案的 `layout` 用作下述 `paper`，重新按实际模型边和视图变换确定引用。

用 `rough-slot-plan` 从两张已对齐的投影规划一排同向开口槽。给下述 `rough-blank` 的五项输入、`datums` 和 `paper`。规划阶段只需 `drawing.stage`、`drawing.units` 和 `drawing.proof` 的 `model`、`views`，不依赖已有尺寸。计划分出实物最大外形、短臂实长、两向定位、成组孔径、槽宽与半径、板厚和板面符号，输出 `scheme` 及 `plan`。先核工序卡上的控制面再审批本批写入。

- `datums.origin` 为整排第一组槽距的起算边，`datums.row` 为另一向的起算边。例如主视按模型 X、Y 排列，槽口朝 −Y，按左边和上边定位，给 `{"origin":"-X","row":"+Y","positioning":"chain"}`。坐标符号指模型坐标端，投影翻转后仍追踪同一实体边。连续控制相邻槽距用 `chain`，每个槽均从同一基准直接控制用 `common`。不能为节省层数互换。
- 板内有本序贯穿孔时另给 `datums.depth_positioning`，指定沿槽深方向的 `chain` 或 `common`。两向独立取值。槽臂不等长时直接控制短臂到对边实长，长臂用总长。只有槽口的普通等臂板可沿用原输入。
- `paper.frame` 和 `paper.reserved` 分别是一个有效图框和一组已占用矩形，均按左、下、右、上给出纸面坐标。`paper.style` 读取模板的字高 `height`、字符步宽 `advance`、首道间距 `first`、层距 `step`、箭长 `arrow`、外伸长 `tail`。可给实测的箭底宽度 `arrow_width`。输入示例见 [test_process_slot_plan.py](../../../tests/process/engine/test_process_slot_plan.py)。
- 创建投影时用 `process_slot_targets.projection_pick` 按母视图实际中心和轮廓定投影位置。根据[原生投影示例](https://help.solidworks.com/2021/english/api/sldworksapi/Create_Unfolded_View_Example_VBNET.htm)及[视图对齐接口](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~AlignWithView.html)设父子关系。主视未缩放时的高度不能代替当前投影坐标。
- 在已获准且已有技术要求的 `DrawingBatch` 工作副本内用 `process_slot_native.apply_slots` 写入。它先逐条验证真实边和相邻面，重建后复跑只核实已有标注。用 `rough-blank` 复开检查时带回相同的 `datums` 和 `paper`，核对起算边、共同端点、代表槽、外翻箭头、原生圆点和最终位置。本序有贯穿圆孔或短臂时必须给 `datums`，涉及避开邻孔的短链还须给 `paper`。只有等臂开口槽的旧输入可以省略这两项，届时仅检查结构、数量、定位连通性和实测值。

`rough-blank` 用于等厚板上的一排同向贯通开口槽，可带不等长槽臂和本序贯穿圆孔。给 `drawing`、`layout`、`stock`、`source` 和 `registration`。`drawing` 与 `rough-print` 的板件输入相同。保留投影关系和变换，不用两张视图中心看似对齐来代替 SOLIDWORKS 对齐关系。

- 对位记录含 `stage_digest`、`finished_digest`、`stage_config`、`finished_config` 和从工序到成品的 `transform`。与回转件一样，前三行三列按 SOLIDWORKS 行向量右乘，平移分量用 m，不能把图纸 mm 值直接传入。
- 用 `thickness_mm` 和 `finished_mm` 分别提供已确认的下料厚度和成品图要求。模型厚度另行保留。总厚度差不自动对半分配。核对正反面实物轮廓、槽侧和圆弧、槽口倒角、两向定位与板面非加工符号。
- 同组的宽度和端部圆弧核对各自的数量与实际指向。槽中心只起定位作用，不能代替两条槽壁量取槽宽。同一视图的槽底和孔心分别按两向坐标连接，交叉处共用一个中心符号。孔径标在本序实际孔口上，标明贯穿。圆弧槽底单独核对半径。此处不处理盲孔、螺纹和异形内孔。

### 同一成品的不同下料工序

`registration.openings` 沿用板件余量计算的输入。省略它会逐边核对两侧轮廓完全相同。已确认孔在后序加工时用 `defer_all` 全部留实，全部按成品孔径贯穿用 `keep_all`。混合方案用成品模型实际的孔壁标识 `key` 作键。每一孔都要登记，不能用面序号或屏幕左右代替。

| 每孔输入 | 本序应见的实物和标注 |
| --- | --- |
| `defer` | 该处留实，既无孔口也无孔心定位。 |
| `keep` | 在成品孔心保留同径贯穿孔，定位和规格均按本序实体。 |
| `{"rough_diameter_mm":6,"max_offset_mm":0.2}` | 在名义孔心下料 Ø6 预孔。若成品为 Ø8，按给定偏心范围计算的单边余量为 0.8 至 1.2 mm，未计入孔径公差。 |

`max_offset_mm` 用于核算偏心后材料是否仍能包住预孔，不能用它移动名义孔位。出图前配准每个孔的真实中心和直径，核对截面积、厚度和体积。复核结果 `stock.openings` 记录各成品孔的去向，实际切出的孔同时给出本序的 `stage_key` 和 `measured_mm`。不同工序的图只按本序孔口汇总同径数量，未切出的孔不参与中心线和尺寸定位。见[同一成品的工序对照](../../../tests/process/engine/test_process_plate_route.py)。

### 核对实际孔位和中心线

- 用 `process_plate_centers.with_strokes(take(doc, model, call), views)` 生成 `drawing.proof`。其中 `views` 的值为当前工程图中对应的原生视图对象。每次复开重新读取，检查中心十字、穿过孔口的延伸线和每对相邻中心间的实际线段。`plan.center_groups` 给出孔槽或短臂板的分组，普通槽板沿用 `plan.centers`。只提供旧的中心符号信息时，普通槽板仍能核对成员与关联，不能据此证明实际连线完整。
- 从两向尺寸最近的孔心追至尺寸界线，检查箭头外的尾线是否擦过其他孔口。若外侧整链穿过另一个孔，将受影响的相邻段一起移到两排孔间的空白处，保留各段原始起算边和控制长度。核对 `connections`、`path.joints` 和 `path.splits`，再用原生显示检查文字、外翻箭头和圆点。见[孔槽定位](../../../tests/process/engine/test_process_plate_chain.py)和[视图、笔画与窄段复核](../../../tests/process/engine/test_process_plate_views.py)。

## 独立工序尺寸和机床设定

先确定实际起算面与控制面。能接触到两面时，比较直接控制与换基准后控制，逐一复核检验方式。反算后有余量再考虑标注精度和实际波动。以下两个文件使用同一组合成数据，用来检验输入格式。

`chain` 反算图面工序尺寸，输入文件 `inverse.json`。

```json
{
  "terms": [
    ["height", 1],
    ["land", -1]
  ],
  "ranges": {
    "height": ["42.98", "43.02"]
  },
  "solve": "land",
  "target": ["15.9", "16.04"],
  "increment": "0.01",
  "machining": {
    "error": ["-0.03", "0.02"],
    "step": "0.02"
  }
}
```

`.\process.cmd chain inverse.json` 给出的 `permitted` 是 26.98～27.08。`increment` 表示标注极限的步距，取整向可行区间内部收。`machining.error` 给出实测尺寸减设定值的范围，`step` 为机床设定步距，`origin` 为刻度起点，默认 0。本例允许的机床设定值为 27.02、27.04、27.06。若只有工序所需的最小公差宽度，用 `minimum_width` 代替 `error`，不指定刻度。不能把最小公差宽度直接当作上下偏差。

`component_width` 是待求环自身允许的宽度。`display_width` 是取整后仍可标出的宽度。不给机床数据时，`width_notice` 提醒区分只剩单值和因标注精度把两端并为单值。给了 `machining` 时，查看其 `status` 与原因。单一设定值只要能容纳整个实际误差带，仍可能可用。

`printed-chain` 从最终标出的尺寸回算，输入文件 `printed.json`。

```json
{
  "basis": "synthetic dimensional check",
  "markings": {
    "height": {
      "nominal": "43",
      "symmetric": "0.02"
    },
    "land": {
      "nominal": "27",
      "deviations": ["-0.02", "0.08"]
    }
  },
  "terms": [
    ["height", 1],
    ["land", -1]
  ],
  "target": ["15.9", "16.04"]
}
```

`.\process.cmd printed-chain printed.json` 中 `deviations` 按下、上偏差排列，`symmetric` 为单边正值。结果 `closed` 为 15.9～16.04，`component_extremes` 给出达到两端时各组成环的组合。单边限制可用 `minimum` 或 `maximum` 替换 `target`。统计估计与极限保证分别核对。

## 标注中的字形

保存前及各次重开时，保留同一窗口状态和显示比例，刷新后取得完整单页原生 BMP。用 `process_printed_ink.native_review(proof, views, call, path, frame)` 读取本次原生证据、视图映射、调用函数、图像路径和图纸格式实测边框。边框用纸面毫米的左、下、右、上四个数，须包含标题栏。粗车标注时也可向 `apply_profile` 提供 `final_capture(m)`，返回独立的图像路径和实测边框。它与圆角排版时的未标注图像分开保存。

离线复核使用 `python process.py rough-ink FILE.json --bitmap SHEET.bmp`。用 `evidence(proof, path, frame, sections=sections)` 组装输入。保留同次采集的 `bitmap_sha256`，禁止替换图像后继续沿用旧位置。无剖视时 `sections` 为空对象，有剖视时用 `live_sections` 从剖视图标题和母图的[实际代号](https://help.solidworks.com/2021/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetSectionLineStrings.html)取得。逐个匹配母图、标题和[剖切线两端](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetSectionLineInfo2.html)。

- 当前适用于已校准的仿宋 3.5 mm 尺寸、仿宋或仿宋_GB2312 的 3.5 mm 剖视文字和仿宋_GB2312 的 3 mm 粗糙度值。支持水平、竖直字和模板中单直线竖向剖切的单字母代号。无数值的非加工符号另外检查所属实面。
- 沿各段实际基线分别读取数量、符号和主值。包围框相交、空白里经过一段虚线均可放行。检查墨迹是否与界线、箭头或其他字形连通，并比较同图相同字号的重复字形。只出现一次的字符没有同字对照，图像本身也不能证明尺寸来源正确。
- `runs` 给出原生视图、标注名、基线和逐字符像素位置。`checkpoints` 定位粘连、缺字、两次占用相同笔画、不一致的字形或不支持的显示方式。遇到 `hold`，按相应原生对象核对。不要用字高变化、覆盖主值或隐藏不合格标注消除提示。`review_only` 只表示这次字形检查通过，保留实测尺寸、目标关联、两次重建和异目录校验。

## 程序交接和复核

- 用 [合成测试](../../../tests/process/engine/)中的 `test_process_rough_radii.py`、`test_process_rough_limits.py` 与 `test_process_blank_review.py` 检查对象结构。测试数据只演示接口。工作图取数必须回到本次实际模型、配置、视图、边和标注。
- 工艺模板、工程图样式和本次批准的参数应由实际工作环境提供。原生粗车标注 `process_turning_sheet.apply_profile`、单项圆角 `process_radius_native.apply_radii` 和开口槽板件标注 `process_slot_native.apply_slots` 只在已批准的 `DrawingBatch` 工作副本中使用。写入前先检查既有尺寸和目标，复跑时保留同一请求已经核实的关联。模式 `views` 仍只建立未标注的待审图。
- 先看 `hold`、`checkpoints` 或无效输入的报错，按视图与尺寸名定位。能凭实物和已确认规则修正的项目由程序处理。检查点只提交实际存在的依据冲突、未解决的关联或需看图判断的内容。核对保存前、同目录及异目录复开结果。单项 `review_only` 不代表正式放行。
