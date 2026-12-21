# 工序输入与模型核对

这些是助手使用的输入约定。已有工艺卡、模型和检验依据由助手整理成仓库以外的 UTF-8 JSON。数值单位为 mm，区间按 `[下限, 上限]` 排列，单值可用相同上下限。以下虚构数据仅说明格式，不能充当生产参数。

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
      "steps":[{"method":"ream","feature":"p","entry":"top","diameter":[10,10.02],"max_offset":0.02}]
    }
  ]
}
```

工序按数组顺序执行，每次重新装夹单列一项。编号唯一。定位与夹紧在进入本序前核实，检验起点在本序加工后核实。要素名由助手从本件建立，跨阶段指同一物理对象。失败工步不会提交部分结果。返回 `changes` 逐步保留加工结果，`control` 列出本序的加工对象与方法，`context_only` 列出其余对象。前序尺寸不会因本次工序而自动成为受控项。

| 工步方法 | 除 `feature`、`method` 外的输入 |
|---|---|
| `face` | 现有外端面向内加工，`from` 是另一个平面，`size` 是间距区间。按原来同一对面计算去料量，即使翻面后两个面交换顺序。可选 `allowance` 限制端面去料量，间距没有直接依据时先另算尺寸链 |
| `drill` | 新孔的 `entry`、`diameter` 和 `end`。通孔用 `through`，盲孔用 `blind` 并给出 `depth`。核对实物或圆周孔还需孔心 `xy` |
| `ream`、`bore`、`grind_id` | 同侧全长改径，给 `entry`、`diameter`、`max_offset`。仅镗孔支持在计划中给出纠偏后的 `xy`。铰孔不能凭直径达标认定位置合格 |
| `turn`、`grind_od` | 外圆全长减径，给 `diameter`、`max_offset`。来料外圆用 `kind: shaft`、直径区间 `diameter`、轴线 `axis` 与中心 `xy` |
| `tap` | 已有底孔，单独给 `entry`、规格 `size`、`end`。只有 `partial` 给有效牙深 `depth`。不从规格估算或批准底孔直径 |
| `counterbore` | 已有底孔，给 `entry`、`diameter`、`depth`。不同起算面或与螺纹相交需另核实 |
| `keyseat` | 新槽的 `bore` 为已有通孔名，`direction` 为径向如 `+Y`，`width` 为槽宽，`across_bore` 从槽底量至对侧孔壁。后续改径时重算跨孔尺寸 |

`max_offset` 是两个阶段轴线间的最大径向偏移，必须明确给出。零值需有同轴依据。孔的最小单边余量取新孔下限减原孔上限的一半，再扣除偏移。外圆反向计算。可用 `allowance` 明确本序允许的单边余量区间。来料直孔用 `kind: hole` 和与钻孔相同的几何字段。

带键槽的孔在镗孔、铰孔或内圆磨削时，可在改径工步给 `"slot_target":{"feature":"keyway","across_bore":[24.1,24.3]}`。`feature` 必须对应本孔的原键槽。按插槽时的直径和本步结束时的直径计算对侧孔壁变化，叠加历次可能的径向偏移。`slot_check` 同时给出原插槽尺寸的允许区间、指定值和本步后的跨度。中间改径的直径公差在合并时抵消。自动检查假定槽侧壁和槽底未被重切，热处理变形及其他独立误差另计。仅凭改径不能由实体判定是磨削、铰削还是镗削，工步方法由路线给出。

已用 `planes`、`from` 和 `size` 明确相对的平面时，每次去料后都检查盲底孔、局部牙深、沉孔的深度上限是否小于本序壁厚下限。`depths` 中 `min_clearance` 是该层终点到背面的最小名义间距，不包含钻尖、刀具退出或实体局部凹陷的影响。无法确定壁厚会标出 `wall_unknown`，不得据此批准生产。

## 可选的工序检查

- `groups` 为圆周孔组数组。每组给出本序孔名列表 `members`、拟合阈值 `tolerance` 和可选定心轴要素名 `axis`。仅有两孔必须有独立实测轴线。实测分度另按孔心重算，禁止从名义孔数推断均布。
- `pins` 形如 `{"round":"a","diamond":"b","relief":[1,0]}`。`relief` 为销头减窄的方向。基本输入只核对共面孔的名义让位方向。给出 `fit` 后还核对以下间隙。
- `restraint` 含 `required` 和 `contacts`。前者从 `Tx Ty Tz Rx Ry Rz` 选本序必需限制的分量。后者按实际独立定位接触给出 `{"on":"base","at":[10,5,0],"normal":[0,0,1]}`。位置和法向采用相同工件坐标系。仅在刚体、接触保持闭合、无摩擦的理想条件下判断。重复约束提示依赖关系，不能单靠点数断定夹紧充分。浮动元件先换算等效约束，辅助支承不代替定位。
- `chains` 按名称保存本序的尺寸链。沿用 `chain` 输入，还可用 `bind` 从本序来料或出料提取区间。例如在上述 OP10 中加入 `"chains":{"removal":{"terms":[["a",1],["b",-1]],"bind":{"a":["incoming","top","size"],"b":["outgoing","top","size"]},"target":[0.88,1.12]}}`，改动任何一侧的尺寸都会重算去料区间。方向和系数须由测量关系确定。
- `bind` 依次给出阶段 `incoming` 或 `outgoing`、要素名、测量量。支持 `size`、`diameter`、`depth`、`thread_depth`、`counterbore_depth`、`counterbore_diameter`、`width` 和 `across_bore`。同一测量在链内复用同名。外部给定量另放入 `ranges`，禁止手填覆盖已引用的区间。不要把已由其他环推得的结果再作为独立误差相加。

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

## 装夹方向和投影

当工艺图或装夹记录已明确零件姿态时，在对应工序给出 `"setup_view":{"front":"-Y","up":"+Z"}`。`front` 是由模型指向观察者的轴向，`up` 是图纸上方所对应的模型轴向。二者须为正交的正负 X、Y 或 Z。此例中从 Y 负侧看，Z 正向朝上，从 +Z 进入的孔口出现在俯视图。本序的指定不传给后续装夹。未提供时沿用模型前视与上方，不能据此断定机床姿态。

图纸中的 F、R、U、B、L、D 表示装夹后的主、右、俯、后、左、仰视图。按第一角投影布置，右视图在主视图左侧，俯视图在主视图下方。`feature_views` 是加工要素对应的图纸视图，`model_views` 是创建该视图时引用的模型标准视向。`basis` 依次给出纸上向右、纸上向上和观察者方向。建图、重开和换目录后均用实际视图变换核对三个方向、比例和对齐位置。

明确装夹后，只需看一侧的进刀口时优先使用该侧投影，双面有要求时分别保留。对只有两端面、同轴直通孔、单一外圆、至多一个直通键槽的直套，若主视图沿径向且本序只需一个轴向端视图，可用这两张视图表达。复杂结构另行评审。当前不会改变模型的保存朝向或自动写入任何生产标注。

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
- `free_pin` 为任意边接触，不给方向角。`seated_pin` 按确定的孔心偏移方向与量取正方向的夹角取单边间隙的投影。两者都须给销径区间，使用单根实测销时可给相等上下限。只检查完整单层通孔。已有一圆一菱时，圆销径和配合方式必须一致。
- `variation` 是上述理想条件下横截面内平移分量的全变动量。只在给了本分量限额 `max_variation` 时判限。三角投影为近似值时标记 `estimated_trig`，以内部精度比较，贴近限值时转人工复核。角度按给定值固定，角度公差、装夹转角在远端产生的位移、支承误差、夹紧变形和切削误差须另算。单项满足不能代替整项工序能力评定。

## 极值法

```json
{
  "terms":[["cut",1],["after",0.5],["before",-0.5]],
  "ranges":{"before":[24.7,24.8],"after":[25,25.04]},
  "target":[28,28.2],
  "solve":"cut"
}
```

`terms` 中每一项是量名和有符号系数。同一个量复用同名，合并系数后计算。独立误差用不同名称。给全所有 `ranges` 时正算封闭环，可加 `target` 检查是否落在许可范围。只缺一个组成环时用 `solve` 反求满足整个目标的允许区间。结果以精确十进制文本或分数显示，不能直接四舍五入放宽上下限。该例可用区间为 27.90 至 28.03 mm。反算时可给正值 `increment` 指定数值步距。`permitted` 保留数学允许区间，`on_grid` 给出按步距向内收紧的区间，`closed` 用收紧后的值回代。区间内不存在满足步距的数值时返回不可行。仅剩一个数值也不证明设备有达到零公差的能力。统计法、非线性及角度链另行评审。

## 逐件修配或选择垫片

`fit` 只适用于已明确采用逐件修配、按实测空位选择垫片的装配工艺。按 `chain` 的写法提供 `terms`、`target` 和除调整件之外的 `ranges`。`link` 指定唯一调整件。其他环按相互独立的极限计算。以下为虚构示例。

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

在仓库根目录使用以下命令。使用本地已安装的 Python 3.10+ 运行 `review`、`chain`、`fit`、`compare`、`stage` 无需启动 CAD。

```text
python process.py review route.json
python process.py chain chain.json
python process.py fit fit.json
python process.py inspect OP20.SLDPRT
python process.py inspect OP30.SLDPRT
python process.py compare before.json after.json --same-frame
python process.py stage route.json OP30 before.json after.json --same-frame
python process.py views route.json OP30 before.json after.json OP30.SLDPRT --same-frame
```

`before.json`、`after.json` 分别代指两次 `inspect` 给出的报告路径。先核实坐标原点、方向和单位，再传 `--same-frame`。没有配准时不自动平移或旋转。主轴为 Z 时孔心坐标取 X、Y，主轴为 X 时取 Y、Z，主轴为 Y 时取 X、Z。

`planes` 将已命名的平面绑定到模型外端，如 `+Z` 是 Z 最大处。自动联查和建视图目前限主轴方向的简单板或直套，支持完整单层直通圆柱、具有独立孔特征的平底盲孔、通孔入口的一层平底沉孔和有两侧壁、平槽底、剩余圆弧证据的单个居中直通键槽。斜孔、锥底或螺纹孔、多重台阶、局部缺面以及移心造成的无法配对先留待复核。工序计划可表达的范围大于几何自动核对范围。几何提取的精度只用于候选匹配，不能代替制造或计量公差。

平底盲孔须有完整圆柱壁、同轴盘形平底和从真实入口量取的独立特征深度。平底沉孔须有一个环形台肩、共轴且首尾相接的两段完整孔壁，以及分别指向外入口与台肩的原生孔记录。实际深度由壁段端点与平底位置复算，同时核对原生特征和来料。仅有换算候选、截断的面或同轴重合不构成深度证据。孔向导只给一条复合记录、孔壁相交或记录有冲突时停留在 `hold`。

对贯穿孔，圆柱面本身不证明从何处进刀。`entry_evidence` 为 `record` 时已有同向孔口记录，为 `route_only` 时由本序路线指定。矛盾的孔口记录会阻止建图。按本序孔口、键槽所在孔及受控端面的 `view_from` 组织第一角投影，必要时增加后视、左视或下视。复开时从实际视图变换核对朝向。

本序有平底盲孔或通孔沉台时，`depth_views` 比较与孔轴平行的两张常规侧投影。对平行孔取最大孔口宽度，按投影的另一径向坐标比较相邻轮廓。优先重叠孔较少、间距较大的视向。`min_gap` 是模型上的投影净距，负值说明轮廓范围重叠。两个视向均有重叠或有不同轴向的孔时标为 `needs_review`。该提示不代替原生显示复核，不能据此自动建立剖切或标注。

`views` 在 Windows x64 上用独立的 SOLIDWORKS 2021 实例。调用前按需要执行 `process.cmd doctor` 和 `process.cmd setup --template "空白模板.drwdot"`。程序核对原生配置、内容摘要、视图、重建与同目录引用。只在新目录内生成待审工作副本。退出码 3 表示本序待处理或链不满足，2 表示输入或环境问题。退出码 0 也不代表生产批准。
