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

`rules` 和 `answer` 使用相同的分类。每项是包含依据和单位的简短文本。

- `datum` 写支承、定向、定心和基准引用顺序。
- `fit` 写各功能配合面的精度等级、配合与偏差要求。
- `geometry` 写被测要素、形位公差范围或具体值及引用基准。
- `position` 写关键安装孔组、位置度和检验基准。
- `roughness` 写表面类别和适用的粗糙度参数及单位。

规则可另外写 `scope_note` 和 `exceptions`。范围内未确认的字段留空，不自动按示例补齐。单件答案中只有确实没有该项要求时才写“不适用”。只更新用户改动的字段。写入 `null` 删除该项规则，旧范围下已失效的答案不再复用。

## 从答案定位到真实要素

`targets.order` 为基准引用顺序数组，`targets.faces` 按用户基准代号保存对应的面键数组。面键取自本件 inspect 结果的 `faces[].key`。`targets.ra` 将面键映射到 Ra 数值。标识无法唯一回到实体时重新识别，不能凭近似位置决定。

`targets.actions` 按依赖顺序选用下列原生操作。位置 `xy` 为图纸毫米坐标。目标边的 `faces` 填相邻面键，可用三维 `center` 与 `diameter` 或 `ends` 两端点消除歧义。同一条投影边只能在指定的 `view` 中匹配。不要把用户自由文本当成 CAD 命令。

| kind | 需要的信息 |
|---|---|
| `size` | `id`、`view`、`edges`、`axis`、`value`、`xy`。按量取方式选择 d、r、h、v 或 a。可使用原生 `spec` 指定精度、上下偏差和配合 |
| `datum` | `view`、`label`、`xy`、真实 `edge` 或前述 `dimension` 代号 |
| `gtol` | `view`、`frames`、`xy` 和实际被测边。轴线公差引用尺寸时指定 `feature` 为 `axis`。每个框为符号代码、数值字符串、基准代号列表组成的数组 |
| `finish` | `view`、`edge`、`xy`、`ra`。必要时加 `pick`、`angle` 和 `style`。同一处不要再用自动 Ra 分配 |
| `requirements` | `view`、`text`、`xy`。只写确认的技术要求 |

只有文字、未指定实体时，程序保留本件决定并标明待审，不把候选基准或任意数值写成用户的答案。遇到新装夹方式，重新匹配实际接触面并更新相应规则。
