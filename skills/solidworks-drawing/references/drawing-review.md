# 孔清单与读图复核

## 先核实加工关系

先辨认实际入口面和切削方向，再顺轴线核对每一层。沉孔、底孔和螺纹可以有不同的终点。尤其要检查相交油道、反向钻孔、镜像特征和被后续切除的台阶。装饰螺纹线、剖切截圆和某个视图里的投影重合都不能单独证明真实孔口。

孔口位置量到中心或轴线，槽宽量到两侧真实边界。加工面和毛坯面的识别依据应来自本次模型、技术条件和交付类型。没有明确分色约定时不要凭颜色判定。铸造毛坯图与机加工图的尺寸范围需分别确认。

## 运行离线检查

```powershell
python ./scripts/review_plan.py --example
python ./scripts/review_plan.py --input ./plan.json
python ./scripts/review_plan.py --input ./plan.json --details
```

`--example` 给出完整的虚构输入。用自己的数据时，文件应放在工程工作区，与公开仓库隔离。脚本读取 UTF-8 JSON。默认只显示项数，详细输出含孔位及局部 ID，应留在获准的环境中。

| 字段 | 填写规则 |
| --- | --- |
| `resolution` | 同一坐标系内的几何比较阈值，单位 mm。只用于数值校核，不能充当制造公差。 |
| `holes` | 从三维核实的实际孔口列表。每项有唯一 `id`，并填入入口面 `entry`、加工分组 `operation`、入口面内的孔心 `xy`。同一面使用同一坐标系。 |
| `bore` | 必填 `diameter` 和 `end`。贯穿填 `through`，不填深度。盲孔填 `blind` 及有效深度 `depth`。 |
| `thread` | 有螺纹才填。规格为 `size`，攻通填 `end=through`，有限牙深填 `end=partial` 和 `depth`。底孔通不代表螺纹通。 |
| `counterbore` | 有圆柱沉孔才填内含 `diameter` 和 `depth` 的对象。圆锥锪口另按角度及直径核实。 |
| `ring` | 同一入口面内的分布圆标识，可省略。共用圆但工序不同的孔用各自的 `operation`。 |
| `verified_axes` | 可选，结构为 `{"面标识":{"圆标识":[x,y]}}`。仅两孔或需独立校核定心轴线时，必须从真实轴线取得圆心。 |
| `callouts` | 实际标注清单。每项给出所指物理孔的 `members`、标出的数量 `count`，并独立录入标注里的 `bore`、`thread`、`counterbore`。 |
| `thread_checks` | 可选。按 `size`、`member`（`hole`、`shaft` 或 `pair`）及 `standard` 检查普通或梯形螺纹。普通螺纹按 [GB/T 193-2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D79C26D3A7E05397BE0A0AB82A) 的部分常用直径与螺距组合初筛，按 [GB/T 197-2018](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=71F772D826B6D3A7E05397BE0A0AB82A) 识别旋合长度组和旋向。未收录的组合留待核实。梯形螺纹已选 [GB/T 5796.4-2022](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=DAB8B40046B4896BE05397BE0A0A0B32) 时复核中径等级与公差带位置、导程和螺距的关系。共用标准可填 `thread_standard`。不同版本或未确认标准的标记交由 AI 复核。 |
| `evidence_checks` 中的 `thread_sources` | 当配对件、明细和答案的螺纹标记需要对照时，用 `{"id":"plug","kind":"thread_sources","hole":"M10×1.25","shaft":"M10×1.25","sources":{"parts_list":"M10×1.25","draft":"M10×1","reference":"M10×1"},"standard":"GB/T 193-2003"}`。只取螺纹段，螺栓长度另外核实。先比内外螺纹的直径、螺距、线数和旋向，再分别对照原明细、练习稿和参考解。练习稿与一致的三项原始依据冲突时，可取 `proposal` 复核名义规格。保留公差带及旋合长度要求。未指定标准时仍可对照明写的螺距，不能代入粗牙默认值。只有查证版次与对应条文后才能把差异归因于标准变更。 |
| `thread_pairs` | 可单独核对实际旋合的普通螺纹，如 `{"thread_standard":"GB/T 193-2003","thread_pairs":[{"id":"a","hole":"M8-6H-LH","shaft":"M8×1.25-6g-LH"}]}`。两端分别配对，不能用一个端头的旋向替代另一端。仅有螺纹核对时可不填孔清单和几何阈值，不能据此确认孔覆盖或配合可用。 |
| `dimensions` | 可选。每项用 `span` 表示模型跨距，`scale` 表示图长除以实长，`text_width`、`arrow_length`、`gap` 均为图纸上的实际毫米数。 |

当前输入约定所有层的起算面相同。不同起算面、异形锪口及特殊螺纹需要独立核对。孔的名义尺寸和深度按已核实数值比较。空间匹配阈值不会放宽工艺值核对。

**结果解释**　退出码 0 表示清单中未发现已知差异，1 表示有待处理的遗漏、重复、分组或加工层冲突，2 表示输入不满足检查条件。未提供完整清单时无法证明覆盖完整。拟合只用于检查标明的孔系，应再核对圆心与真实定心要素是否一致。三点恰好共圆不能独立证明三孔属于同一工序。

## 按读图顺序复核

1. **找孔。** 从一个代表孔的原生孔标注出发，沿原生中心线或分布圆找到同组成员。检查正视孔口、进刀方向、数量和角向基准。均布须按各自孔系判断。用单独的关联直径尺寸量取分布圆。
2. **找位置。** 逐孔跟到两向定位，圆周阵列跟到分布直径、起始角和分度。可接续的尺寸共层，独立起算的分层。调整链之前保留功能尺寸和检验起点，换链后反算位置，避免重复、闭环及公差累积改变。
3. **读数字。** 分开比较文字所需空间和两个箭头所需空间。数字能放进界内就先居中，箭头太挤时翻到界外。再查相邻箭底、尾线和公差框。程序给出的方向仅供初排，图面冲突以实际显示为准。
4. **读公差和表面。** 按实际检验定位顺序识别支承、定向和定心要素。孔轴关系可随相应孔尺寸表达，表面对表面的控制独立指到投影轮廓或可追溯的延长线。末段与直线垂直，圆弧处沿半径。粗糙度优先直标或放在延长线上，等位同要求面共用清楚的指向。
5. **看整图。** 调整尺寸或切换局部图后同时看邻项。接点看实际线段，不能只凭文字排齐。索引字母靠近空白，局部图保留起算依据。放大后才看清的孔应在正常阅读比例下重新检查。少量交叉可接受，数字被压或引线误指不可接受。

## 原生校核范围

`sw_drawing.py` 要求同目录独立零件与单张工程图。复开后逐视图核实零件路径和配置，并比较比例、外框、可读的尺寸名称、类型、值及公差类型，检查悬空和覆盖值。它不检查配合选择、全部公差数值、文字相撞、关键面的工艺要求或每条几何边是否指向正确。模板自动带出的页眉、图框和技术条件也要看实图。

原生投影和模型尺寸导入使用 SOLIDWORKS API。可查阅 [第一角法](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~Create1stAngleViews2.html)、[第三角法](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~Create3rdAngleViews2.html) 和 [模型标注导入示例](https://help.solidworks.com/2022/english/api/sldworksapi/Insert_Model_Annotations_Example_CSharp.htm)。
