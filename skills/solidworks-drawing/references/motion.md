# 由运动条件独立作图

先从题面提取转轴、运动方向、起始位置和运动区间，明确尺寸究竟量到圆心、接触点还是外缘。使用 `scripts/review_plan.py --input problem.json --details`，将下例替换为本题输入。先画图，保存首答，再填 `compare` 核对。所有长度用毫米，角度用度。

用 `python scripts/draw_motion.py --input problem.json --id drive --output first.svg` 独立出图。每项按 `id` 选题，SVG 长度单位与题面相同。拒绝覆盖旧图或使用带 `compare` 的输入作图。核对时另存题面副本和比对点，保留第一次的漏线、误判和缺项。

## 单头螺旋面

```json
{"evidence_checks":[{"kind":"flight","id":"auger","labels":{"center":"O","root":"Q","tip":"P"},"shaft_mm":20,"outside_mm":40,
 "lead_mm":60,"turns":1.25,"start_deg":0,"hand":"LH","divisions":12}]}
```

同一命令改用 `--id auger` 可画前视和左视。按题目填写 `labels`，其中 `center` 是轴心，`root` 和 `tip` 分别是起始半径的内、外端。只给出已有的代号，无代号给 `{}`。省略整个字段时沿用旧练习的 P 轴心、Q 根部。轴向从左到右，在左端视图从向右的半径逆时针量 `start_deg`，沿轴向左旋 `LH` 在此视图逆时针，右旋 `RH` 顺时针。导程给 `lead_mm`，转数 `turns` 和轴段长 `length_mm` 可给其一或同时给。结果列出内外缘实长、投影和可见转角区间。核对点用 `at_deg` 给累计转角，用 `x_mm` 给轴向位置，用 `tip_mm` 和 `root_mm` 给相对轴心的有符号投影高度。

轴挡住背面的叶根和部分叶尖，正面的叶片也会挡住轴外轮廓。按实际交点断线，波峰波谷处的分度线保留为细辅助线。只用于实心轴、单头、等导程和等直径的理想薄叶片练习。不给螺纹代用，不推断叶片厚度和制造展开余量。

## 有厚度的单头螺旋凸棱

```json
{"evidence_checks":[{"kind":"thread_locus","id":"ridge",
 "shaft_mm":30,"outside_mm":60,"lead_mm":80,"turns":1.5,
 "base_mm":20,"crest_mm":14,"hand":"RH","start":"top","ends":["radial","plane"]}]}
```

`draw_motion.py` 改用 `--id ridge`，按题给牙底宽、牙顶宽画四条棱、斜面包络、分度线和右视图。本法用于前侧垂直轴线的矩形或单斜边牙型轨迹练习。起始径向在上或在下，分别填 `top`、`bottom`。适用至少一圈、整圈或半圈终止。轴向向右，转数按第一条起始径线至最后一条同名径线量取，总长还含牙底宽。不得用这个轮廓替代产品螺纹的规定画法。

左右端分别判定。牙型随起止径线封闭填 `radial`，螺旋面被垂直轴线的平面截断填 `plane`。后者各条棱会在不同转角碰到同一个轴端。无法直接判定时，在 `ends` 对应位置填 `null`，可用 `end_spans_mm` 给两端相对轴心的 [最低点, 最高点]，未知端填 `null`。只有唯一符合的情况才自动采用。仍不明确就保留该端的两种预测范围请 AI 复核题面，禁止用答案反选。

复核时查 `edge_ranges_deg` 中各棱的起止角和 `end_points` 中的轴向位置、相对轴心的高度。按实际棱线给 `compare`，每项给 `edge`、`at_deg` 及待核的 `x_mm`、`height_mm`、`right_mm` 或 `visible`。`root_in`、`crest_in` 为前侧牙根、牙顶，`crest_out`、`root_out` 为后侧牙顶、牙根。

## 对心凸轮

```json
{"evidence_checks":[{"kind":"cam","id":"drive",
 "phases":[[60,0,"dwell"],[120,14,"linear"],[30,0,"dwell"],[150,-14,"harmonic"]],
 "geometry":{"rotation":"cw","start_deg":90,"base_mm":22,"roller_mm":4},
 "step_deg":15}]}
```

作图可按题意增加 `--per-30-mm 10 --shaft-diameter-mm 12 --pivot-label O --stem 60 6 0`。三项杆尺寸依次为从顶点或滚子中心量的长度、杆宽、尖顶轴向长度。滚子圆头取末项为零，尖顶取正。仅求位移图时只给转角比例。核对时可在题内增加 `"compare":[{"at_deg":120,"lift_mm":7,"pitch_mm":33,"bearing_deg":210}]`。

每段给角跨度、有符号升程、运动规律。停歇用 `dwell`，等速用 `linear`，对称等加速等减速用 `parabolic`，简谐用 `harmonic`，摆线用 `cycloidal`。先验一周 360° 且升程累加为零。位移图以最低位为零，可从高位起画。只求位移时省略 `geometry`。转折点及升降段中点自动列入 `stations`。按题定比例标角度、位移和单位。整分段以外的换段角单独标出。简谐段的半圆分度跟随 `step_deg`，等加减速段从两端分别向等分的中间纵坐标作辅助线。

画外凸轮时按[反转法与滚子包络](https://www.tup.tsinghua.edu.cn/upload/books/yz/074593-01.pdf#page=10)作图。输入实际转向 `cw` 或 `ccw`，初始从动件所在射线自正 X 轴逆时针量。实际基圆半径 `base_mm` 与理论曲线的最小半径 `pitch_min_mm` 二选一。滚子给半径，尖顶给零。换算时只加一次滚子半径。偏置、摆动、平底与内凸轮另行分析。

- `at_deg` 是实际转过的角度，`bearing_deg` 是在固定轮廓上反向分度的方位。由位移图水平引到从动件轴线，绕主轴转到对应射线，保留转向、分度和投影作图线。
- `pitch_mm` 定滚子圆心。对各反转位置的滚子圆取靠近轴心的内包络。`ray_bounds_mm` 给此射线到轮廓的距离区间，`ray_mm`、`xy_mm` 给区间中值及坐标。不能把每个圆心沿径向统一缩短一个滚子半径。
- `normal_contact` 给这一时刻沿节曲线法向求得的接触候选，通常与同角射线上的轮廓点不同。遇到 `blocked` 时，其他位置的滚子已遮住该点。检查角度、运动段、升程和滚子尺寸。不要顺手把尖点修圆。`velocity_jump_deg` 单列理想运动规律的速度突变，不直接判题错。
- `compare` 可对位移、圆心半径、方位和射线半径分别复算。`resolution_mm` 默认 0.001，只控制计算与比对，不能用作设计公差。试题示意图未给比例时，不从像素推断制造尺寸。离散站位不能证明全程接触、无根切或可用于加工。

## 平面机构轨迹

先用初位图辨认各杆件、支点与运动副。区分连续转动和摆动，一次往复须走完去程及回程。即使各杆等速，只有部分杆折返时，另一段轨迹仍可能完全不同。不要在折返点擅换交点支路。

```json
{"evidence_checks":[{"kind":"linkage","id":"travel",
 "fixed":{"O":[0,0],"P":[55,8]},
 "cranks":[{"point":"A","pivot":"O","start_deg":20,"rotation":"cw","radius_mm":12,"oscillate_deg":180},
           {"point":"D","pivot":"P","start_deg":15,"rotation":"ccw","radius_mm":14}],
 "joints":[{"kind":"rocker","point":"B","centers":["A","D"],"lengths_mm":[50,45],"branch":1},
           {"kind":"along","point":"C","line":["A","B"],"fraction":0.5},
           {"kind":"translate","point":"E","origin":"C","delta_mm":[0,-10]}],
 "trace":["B","E"],"sweep_deg":360,"closed_cycle":true,"step_deg":30}]}
```

- 以正 X 向右、正 Y 向上。每根曲柄绕固定支点等角速运动，给初角和起动转向。`oscillate_deg` 是单程摆角，省略表示连续转动。`sweep_deg` 为所有驱动累计走过的共同角行程，限一周内。题目要求完整周期时给 `closed_cycle:true`，核对全部曲柄复位及所求点闭合。只求一程时允许不闭合。
- 按依赖顺序给出 `joints`。两圆交点 `rocker` 的正支在第一圆心指向第二圆心的左侧。滑块写成 `{"kind":"slider","point":"B","center":"A","guide":["G","H"],"length_mm":80,"branch":1}`，G、H 为固定点，正支沿 GH 正向从垂足量取，负支反向。初位不足以判别正负时先补证据。
- `along` 沿两点有向线由第一点起算。用 `fraction` 或有符号 `distance_mm`，再用 `normal_mm` 表示局部向左的偏距。导套应落在杆长内时用实长加 `guide_inside:true`。`translate` 的偏移保持全局方向，不随杆转动。
- 核对示例为 `"compare":[{"point":"B","at_deg":30,"xy_mm":[40,25]}]`，数值换成实测结果。死点、超行程、两圆不交和方向不定单列。直接驱动的两点或导线会补查分度间的极值，`analysis_only` 站不额外绘制构造线。复合连杆下游仍为离散核对，不能据此断定全行程无干涉或动力学可行。
