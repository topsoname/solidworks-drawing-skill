# 夹具工艺图的自动处理

本页给执行出图的 AI 使用。所有数据来自本次真实模型、已确认的工艺和当前工作副本。使用 SOLIDWORKS 2021 独立桌面，在一次会话内先计算、后批量写入。已核准的旧成果只在改图任务中复用。

## 从模型到原生对象

1. 先运行 `python scripts/run.py rules --model "零件.SLDPRT" --config "加工配置"` 和 `python scripts/run.py templates`。按已确认的本件规则和同类参考确定主视、投影、向视和剖切。将真实接触面和进刀层记入工序，装饰线与背面露出的钻尖不得计为独立加工。调用 `factory_holes.scan_fixture(part, call, vector)`，同一会话已有当前 `turret_scan.scan_model` 时传 `geometry=scan`。检查圆柱、邻面、阵列父特征及向导归属，避免按孔径把有配合的孔与普通孔合并。只在活动配置、原模型与特征证据均未改变时复用结论。无成品面的压制特征不出图。
2. 先用 `factory_job.production_views` 选择能覆盖所需内容的最少投影，再调用 `fixture_native.plan`、`new_sheet`、`factory_layout.link_views`。从模板导入图幅，用本机属性页和 `fixture_form.resolve` 填写标题栏。主投影按同类参考分配可用纸面范围，给技术要求、表格和左下小图留空。使用平行投影的原生对齐。用 `turret_scan.scan_views` 在视图更新后采集圆边和邻面，保存为 `scene`。坐标、尺寸和深度均为毫米，视图矩阵平移量采用 SW 原始米值。
3. 先对照同类件选整件各向物理基准，在 `locations` 为每组分别记录 `origin` 和进刀 `face`。用 `factory_datum.transfer` 在反向投影追踪同一平面，非孔链的基准也放在 `basis` 复核。`steps` 只列允许接续的中间站。`factory_emit.chains` 先按选定起算面排链，`factory_datum.verify` 从整件统一基准逐段反算至各孔心。承接面用来核实加工范围及孔深。外形极值独立标注。底板孔表由 `InsertHoleTable2` 原生创建，应用 `factory_job.set_table`。矩形板用 `LL`。圆板以定心孔为原点时设置 `table_origin="center"`，把同一值传给 `fixture_native.plan` 的 `corner`。`pack["datum"]` 给出已核实的同轴同面孔口和投影圆心，核对原生零点与两轴正方向。标注该孔直径，实际表格检查用 `fixture_native.table_entries`，传入实测 `anchors` 和坐标小数位 `places`，按 X、Y 各自舍入区间匹配，拒绝一对多。对照实体孔口与加工层复核进刀面。在隔离的 SOLIDWORKS 2021 工作副本内，重建后把当前几何产生的 `pack`、孔号到实际边的映射和视图传给 `factory_table_pm.apply`。`owner(doc)` 每次均须核实本次独占会话、所属文档和可丢弃副本并返回该进程 PID。用 `factory_table_pm.snapshot` 和 `IsCellMerged` 保存每个孔号到合并主格的对应关系。把原生四列的读数写入快照的 `content`。同组只查主格的方向文字，子行仍须逐孔核对孔号、坐标和进刀面。仅在「大小」的标注尺寸文字中把“背面”插到第二行 `<HOLE-SPOT>` 前，保留 `<hw-…>`、公差和深度符号。不要把 `Text2` 的计算值写回，不能另加注释。改模可能重置该格，按更新后的几何和孔组重做本步，不能照旧孔号或行号补字。正反方向混在同一格时按实际方向分组。用 `read_linked` 读回原生标注尺寸文字，核对沉孔变动仅限前缀。`apply_pilots` 对全径贯穿且保留局部牙的孔单独复核，原格只改失效的钻深段。复开及异目录校核用 `verify_only=True`。旧版独立方向注释仅在工作副本中按前版名称、内容、位置和关联确认归属，待原格验证成功后移除。
4. 在本地会话把本 Skill 的 `scripts/engine` 放到模块搜索路径首位，先导入 `factory_profile`，它会加载共用几何库。用 `native_adapters.on_copy` 连接已登记的工作副本。在同一草案中将新写入的对象加入 `done`。有既有标注时先对照模型验证归属，按稳定的真实对象核实已标内容。以下为调用顺序，变量来自本件采集。

```python
import factory_profile
import factory_emit as fe
import factory_loop as review
import factory_holes as holes
draft = fe.NativeDraft(batch, scene, owned=verified_marks)
q = fe.prepare(scan, scene, policy, fields, decisions=decisions,
               rest=draft.done, reserved=reserved, planes=locations)
# 每个点绑定到真实孔口，精度和工艺来源不明确的项目保留给 AI。
fe.link_centers(draft, q['pack'], outer_centers=policy.get('outer_centers'), call=call)
fe.apply(draft, q['pack'], q['positions'], dimensions=q['dimensions'])
```

`fields` 是每个投影视图可使用的纸面矩形，`reserved` 是其他标注、视图和图框禁占矩形，均按左、下、右、上的顺序。参考图中可复用的是摆放原则。若有已确认的本件空白位置，`hints` 可传入 view、rim、xy 和 box。不得传入替代实测值。优先同侧，用 `factory_spacing.adjust_run` 在图幅实际比例下核对文字和箭头占位，再用 `fixture_native.narrow_chains` 和 `factory_spacing.compact_digits` 调整共用端点和窄段。斜向尺寸的外置箭头也要核验。凸台先确认大小圆与同一锥面，直径和倒角分别关联。最后再生成必要的表面符号和技术要求。

## 沉孔大小格的检查范围

在已登记的隔离工作副本中重建并核对孔号、坐标和孔口，再运行 `factory_table_pm.apply(..., owner=owner, verify_only=True)`。即使只核对也会打开原生「大小」属性页，确认时软件可能重新生成文字。表格发生变化就停下复核。改模或复开后重新取数，切勿沿用旧的行号和映射。

- `read_linked` 和 `apply` 都检查本视图正、背面的沉孔主格。返回的 `counterbores`（`read_linked` 直接返回该列表）列出孔号、变量原文和当前显示值。`counterbore_tags_checked` 是覆盖的孔号数，原有 `checked` 和 `groups` 只统计背面。没有沉孔时列表为空。
- 【变量】核对两行的底径、盲孔深度或贯通终止、沉孔直径和沉孔深度。深度符号后手写的 16 即使与当前模型一致也会报错。【显示值】独立对照本次加工组的尺寸与终止条件。【方向】检查沉孔行前缀和进刀面。未知格式或额外字段停下人工核对，保留原文。
- 背面允许软件在行尾保留一个“远端”，仍须在第二行沉孔符号前标“背面”。重复方向标识时不打开该格、不自动清理，变量尚未核对。允许编辑时仅对缺前缀的合格格插入一次，重建复读失败即停。不要循环补写。
- 这项检查不能证明同规格孔之间的引用身份、将来的改模联动或整图合格。`factory_holes.content` 只看显示内容。`python scripts/run.py check` 运行合成用例，不连接 CAD。

实机复查可用 100 × 80 × 30 mm 虚构板，在前面建一个孔向导盲沉孔，底径 6.6、深 16，沉孔直径 11、深 6.8。用后视图显示隐藏边，插入同规格合并的四列原生孔表。先核方向，再将底孔深度改到 19，重建并核实表格跟随。改回 16 后，仅在可丢弃的反例副本中将第一行 `<hw-depth>` 换成手写 16，保留第二行变量。此时应报【变量】，再改模型至 22，若仍显示 16 应同时报【显示值】。方向文字是否保留另记。

## 检查点

使用工作目录下的任务 JSON。各文件路径可相对任务文件。每件独立一个任务。初步规划只提供模型和视图证据，建图后再传入原生标注和显示证据。

| 字段 | 内容 |
|---|---|
| model | 本次实体扫描 JSON，保留 config、faces、features、bores、wizards、span、pattern_parents、native_fits 和 feature_limits。省略 COM 对象 |
| scene | 本次视图快照 JSON。G 是各视图真实边，A 是邻面，ex 含 name、outline 和 mat。边索引存为十进制字符串 |
| policy | 已确认的 family、config、preferred 视图顺序、sections 剖视名列表。family 取 block、plate 或 stand。底板加 table 视图名和 table_origin。凸台圆心另用 outer_centers。只有已核实实际用途时才设置 roles |
| locations | 按加工面分组。view、face 三维范围、ids 孔口索引、origin 两向实体引用。底板孔表面加 table 布尔值。只有工艺要求虚交点时提供 sharp_limits 和 sharp_reason |
| plan | 原生结果 JSON。done 含 k、n、kind、ref、mm、xy 和 opt。rows 按视图存原生测量记录和文本、引线。err 保留建项异常 |
| table | 仅底板。原生四列表格 content、孔标到实体边的 by、合并格主行对应的 anchors |
| image、frame | 本次原生工程图显示截图路径及实际图框矩形，用于自动截取有问题的局部。不可用压缩后的缩略图 |
| display、cells | 含 texts 的原生视图显示数据 JSON 及可选表格显示数据 JSON，配合 image、frame 做实际字迹隔离检查 |

`python scripts/run.py review 任务.json` 先自动归组、检查并返回余项。状态 planned 表示未核对写入结果，measured 只表示本次输入的测量项已闭合。程序生成的局部证据和处理结果只存于本机同名的 -check 目录。先处理 `pending.json`，必要时查看 `facts.json` 的轴线、分组、工序和孔位定位。模型、加工配置、规则或孔组证据变化时重新判定。

- 原因已确定的缺项用 `compose` 过滤已完成项，按真实边补建并读回。重标先建后删，不能删除工程师自有标注。错绑和数值错误不能手工豁免。
- 用 `factory_identity.IssuedDrawings` 在本机项目目录管理版本。工艺图首版 00。升版时按新模型文件核实实际图号和版本，不按几何变化或文件名末位推算。旧的一位数版本补零显示。`propose` 读取同名同配置上次验收的几何、材料和制孔参数，用户已确认的编号保留为字符串。有多个配置时，用 `configuration_properties` 核实出图配置、模型指纹及该配置的实际质量与材料，不能混用默认打开配置的值。把卡片传入 `fixture_form.resolve(issued=…)`，已有工作副本用 `apply_owned`。核对模型和图纸两路链接最终只显示一次。复开、属性页和最终图签都合格才执行 `accept`、`save`。同号异件独立保存，切换配置或版本超限先核实。
- 避让用 `repair_layout`，传入原生读回及移动函数。读回的 identity 包含实测值、链接、配置和公差，positions 为实际纸面位置，issues 由 `layout_points` 及 `ink_points` 取得。整图变差或关联变化即回退。用原生显示数据逐次更新 rows，调用 `factory_emit.flag_arrows` 核对实心箭头与尺寸线、界线和零件轮廓的关系。允许细引线在箭尾以外有清楚的交叉。碰到箭头实体时先试同一孔口的其他方向，仍冲突则改用同工序、同组的清楚孔口。换孔要重取真实引用，保持组数、规格、孔深和公差，复核实际落点及其余标注。尺寸、引线和字形不得只查包围矩形。
- 有原生截图时，`review` 还将有改善空间的独立读数写入 `spacing.json`。细小间隙只触发择优，不改变合格判定。检查同一视图内引出标注与异向尺寸的实际笔画，沿原引线方向寻找能放下文字和尾线的最近空白。由图像进程规划，CAD 端调用 [leader_spacing.adjust](../scripts/leader_spacing.py) 在登记的副本上用 `turret_moves.drag` 一次移动，原生读回还要核对两端箭头、标注量取对象、尺寸值、原落点及方向。保留整条尺寸链。工程图或视图有变化就重新采集，先核对调整前后 **整图** 显示和关联，再接受副本。运行图片分析使用带 NumPy、OpenCV 的 Python。没有全局安装时读取本机规则目录的 vision.json 指定的包目录。CAD 进程仅需读已生成的坐标。
- 仅用途待判的非向导贯通切除，分辨轮廓开口和钻孔。查两端实际开口、所处构件、同轴配合、周边连接件、进刀与检验方式，再对照异件参考。用 `python scripts/run.py review 任务.json --point 检查点ID --choice contour --evidence "本件依据和加工影响"` 记录轮廓开口，钻孔选 `drill`。不可按孔径一刀切。证据冲突时继续查，不填占位理由。
- 焊接件用 `factory_joint.scan` 读取同一配置各板的实际面环。离线调用 `contacts` 做反向共面和真实重叠检验，需要 NumPy 和 Shapely。正面积只表示接触，不能决定应焊、侧别、坡口或焊脚。核对工艺和接头后，`ordered_bodies` 按实体身份复位，`joint_edge` 取指定侧的边，`on_joint` 复算箭头的纸面落点和真实接头。剖切边须确实落在接触面中。合标前核对形式、要求与相对位置，再用 `matching` 复算几何。经确认的箭头侧角焊缝才调用 `fillet`。用原生尾注写数量，不能把数量写到焊脚或焊段位置。对未明确的断续、焊透或尺寸要求，查实际工艺或核实设计，注意 GB/T 324 第 6.3 条中省略尺寸的含义。复开由 `native_weld.capture` 核实基本符号的实际显示、侧别和尾注，`verify_fillet` 对照原定接缝。避免基本符号贴轮廓、箭头与旁边的倒角引线合在一起。
- 斜板、薄壁及相交孔，检查成品全径段、锥尖、反面出口及有效牙的区别。SOLIDWORKS 支持不同的[孔深终止方式](https://help.solidworks.com/2020/english/WhatsNew/t_define_hole_depth.htm?id=16.1.0)。先核实向导设置和实际加工层，用实体复算，只有小锥口不能据此标全径贯通。若背面有密封或强度要求，查工艺及设计文件，不能自行认定允许穿出。

复跑核对余项，不能用“无疑点”代替正式交付。最终调用 `ReleaseWorkflow.finish` 核对原生保存、重开和引用。交付目录只留本件两份原生文件。
