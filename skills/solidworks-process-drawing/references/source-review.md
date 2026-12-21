# 工艺资料复核

## 先确定问题和证据

| 要判断什么 | 回到哪份资料 | 遇到分歧时 |
|---|---|---|
| 这件产品要求什么 | 有效图样、变更、图签引用、检验约定和已确认的本件要求 | 记下版本、适用工序、要素及受影响的尺寸。旧题不改写本件要求 |
| 当前装夹加工什么 | 工序卡、工步图、前后模型、实际接触和刀具 | 将工步逐一对应到来料和结果。相同孔径可能由多种方法获得，不能用孔径反推刀具 |
| 符号和判定规则用哪一版 | 文件指定的标准、适用范围、正式条文和勘误 | 同名、同题或年份较新都不足以证明替代关系。遇到历史版本，分别说明原图含义和本次适用性 |
| 计算和软件是否可靠 | 先独立计算，再读原解，另用不同尺寸复算并核对 CAD 实体和投影 | 保留初答。先查小数、上下偏差、半径与直径、单位和方向，再查缺失工步、条件差异、原解矛盾及程序错误 |

## 标准查阅入口

下表于 2026-12-21 核对全国标准信息公共服务平台的题名、状态和已列明的代替关系。除标明废止者外，平台查询时列为现行。新任务要复查适用版本，特别是修订计划和实施日期。以下是查阅范围。涉及具体符号、数值或验收结论时还需核对适用条文，不能只依据目录。

| 查阅目的 | 标准与版本提示 |
|---|---|
| 投影和视图 | [GB/T 14692-2008](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D774EED3A7E05397BE0A0AB82A) 全部代替已废止的 [GB/T 14692-1993](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D788A1D3A7E05397BE0A0AB82A)。[GB/T 4458.1-2002](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D79F7BD3A7E05397BE0A0AB82A) 全部代替 1984 版，2023 年的复审结论为整合修订，目录仍列为现行。剖视图和断面图另查 [GB/T 17452-1998](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D78FA4D3A7E05397BE0A0AB82A) |
| 工业铝型材和热轧型钢 | 一般工业用铝及铝合金挤压型材查 [GB/T 6892-2023](https://std.samr.gov.cn/gb/search/gbDetailed?id=053404E3EE848F91E06397BE0A0A9209)，挤压型材尺寸偏差查 [GB/T 14846-2014](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7F386D3A7E05397BE0A0AB82A)。两者分别代替 2015 版和 2008 版。热轧型钢另查 [GB/T 706-2026](https://std.samr.gov.cn/gb/search/gbDetailed?id=52AF72FB02B1403AE06397BE0A0AD6A8)，2026-12-01 实施并代替 2016 版。核实材料、供货依据和图样版本后再确定内根形状和限值 |
| 机械制造工艺术语 | [GB/T 4863-2008](https://std.samr.gov.cn/gb/search/gbDetailed?id=IEGG5x%2BpVZ8%3D&mode=p)，页面同时列有修订计划，计划号不能当作已实施版本 |
| 工艺规程设计 | [GB/T 24737.5-2009](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7F65AD3A7E05397BE0A0AB82A)。旧资料引用的 [JB/T 9169.5-1998](https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F19818BB19E05397BE0A0AB44A) 于 2024-08-09 废止，两者的题名相近，未据此认定直接替代 |
| 文件完整性与工艺规程格式 | 查完整性见 [GB/T 24738-2009](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7D448D3A7E05397BE0A0AB82A)、[JB/T 9165.1-1998](https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F1DD15BB19E05397BE0A0AB44A)。查格式见 [JB/T 9165.2-1998](https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F176E3BB19E05397BE0A0AB44A)。同为 1998 年发布的标准，状态可能不同 |
| 定位与夹紧符号 | [JB/T 5061-2006](https://std.samr.gov.cn/hb/search/stdHBDetailedCNF?id=8B1827F1EA68BB19E05397BE0A0AB44A) 全部代替已废止的 [JB/T 5061-1991](https://std.samr.gov.cn/hb/search/stdHBDetailedCNF?id=8B1827F25E81BB19E05397BE0A0AB44A)。另有 [GB/T 24740-2009](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7D2C4D3A7E05397BE0A0AB82A)。按本件指定的体系查图例 |
| 加工方法与三维工艺 | [JB/T 12393-2015](https://std.samr.gov.cn/hb/search/stdHBDetailed?id=8B1827F23CF0BB19E05397BE0A0AB44A) 涉及加工方法图形符号。三维工艺模型构建和工艺符号标注分别见 [GB/T 41923.3-2022](https://std.samr.gov.cn/gb/search/gbDetailed?id=DAB8B40046DC896BE05397BE0A0A0B32)、[GB/T 41923.4-2022](https://std.samr.gov.cn/gb/search/gbDetailed?id=DAB8B40046C6896BE05397BE0A0A0B32)。从三维转二维时再核对目标图样的表示要求 |
| 尺寸、配合、几何公差和表面结构 | 尺寸注法查 [GB/T 4458.4-2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7A185D3A7E05397BE0A0AB82A)，线性尺寸公差代号查 [GB/T 1800.1-2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A47A713B760F14ABE05397BE0A0ABB25)，孔轴极限偏差查 [GB/T 1800.2-2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A47A713B760C14ABE05397BE0A0ABB25)，几何公差标注查 [GB/T 1182-2018](https://std.samr.gov.cn/gb/search/gbDetailed?id=DVMKUN38EEg%3D&mode=p)，表面结构表示查 [GB/T 131-2006](https://std.samr.gov.cn/gb/search/gbDetailed?id=d4TgI8ZvHQA%3D&mode=p) |
| 孔轴偏差数值 | 按图样指定的版次查数。[山东理工大学提供的 GB/T 1800.2-2020 文本](https://jxxy.sdut.edu.cn/_upload/article/files/26/17/06ab39de419d854e8b52cb1c29b8/4ac55aa2-307d-46de-8f5c-06562a674c9f.pdf)中，孔 H 查表 6，轴 f、g、h 分别查表 20、21、22。公称尺寸在分段上限时仍属该段。例如 18 mm 属于大于 10 至 18 mm 段。核实两侧偏差、正负号及单位后再算间隙。程序已核对的范围见[孔轴直径配合](operation-input.md#孔轴直径配合) |
| 钢铁零件热处理表示与材料 | [GB/T 24743-2009](https://std.samr.gov.cn/gb/search/gbDetailed?id=jeAZGdD%2BFCM%3D&mode=p) 平台仍列现行，20261266-T-469 是修订计划。[JB/T 8555-2008](https://std.samr.gov.cn/hb/search/stdHBDetailedCNF?id=8B1827F1A8D6BB19E05397BE0A0AB44A) 全部代替 1997 版。机床零件用钢及热处理另查 [JB/T 6609-2021](https://std.samr.gov.cn/hb/search/stdHBDetailed?id=C3EBBE273BE7CDFCE05397BE0A0A7D84)，全部代替 2008 版 |
| 钢件硬化层测量 | 表面淬火查 [GB/T 5617-2025](https://std.samr.gov.cn/gb/search/gbDetailed?id=3DBA213286C50D16E06397BE0A0A8119)，渗碳淬火查 [GB/T 9450-2025](https://std.samr.gov.cn/gb/search/gbDetailed?id=3DBA213286C00D16E06397BE0A0A8119)，渗氮查 [GB/T 11354-2025](https://std.samr.gov.cn/gb/search/gbDetailed?id=3DBA213286C20D16E06397BE0A0A8119)。三项均自 2026-03-01 起全部代替各自的 2005 版。薄表面的 [GB/T 9451-2005](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D781A0D3A7E05397BE0A0AB82A) 仍列现行，须单独查适用范围 |
| 中心孔 | 中心孔本身查 [GB/T 145-2001](https://std.samr.gov.cn/gb/search/gbDetailed?id=y4VmGmtBS8k%3D&mode=p)，图样表示查 [GB/T 4459.5-1999](https://std.samr.gov.cn/gb/search/gbDetailed?id=RR%2BsEx96FaY%3D&mode=p)。分别核对加工时是否需要中心孔、后续是否保留，以及交付图上如何表示 |
| 普通螺纹 | 先查 [GB/T 193-2003](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D79C26D3A7E05397BE0A0AB82A) 的直径、螺距系列及特殊选用条件，再查 [GB/T 197-2018](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D826B6D3A7E05397BE0A0AB82A) 的公差。极限偏差查 [GB/T 2516-2023](https://std.samr.gov.cn/gb/search/gbDetailed?id=0B4529DE107FFCAFE06397BE0A0A46CC)，该版全部代替 2003 版。先分清大径、中径、小径和内外螺纹 |
| 退刀槽与越程槽 | 普通螺纹收尾、肩距、退刀槽和倒角查 [GB/T 3-1997](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D79BEAD3A7E05397BE0A0AB82A)。砂轮越程槽查 [GB/T 6403.5-2008](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D75A61D3A7E05397BE0A0AB82A)，该版全部代替 [1986 版](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7B7AED3A7E05397BE0A0AB82A)。先核对加工方法与槽的用途，不能仅凭槽宽指派类型 |
| 圆度与圆柱度 | 圆度查 [GB/T 24632.1-2024](https://std.samr.gov.cn//gb/search/gbDetailed?id=234D7936AA12E194E06397BE0A0AA0A9)、[第 2 部分](https://std.samr.gov.cn/gb/search/gbDetailed?id=234D7936AA5DE194E06397BE0A0AA0A9)。圆柱度查 [GB/T 24633.1-2024](https://std.samr.gov.cn/gb/search/gbDetailed?id=234D7936AA59E194E06397BE0A0AA0A9)、[第 2 部分](https://std.samr.gov.cn/gb/search/gbDetailed?id=234D7936AA0FE194E06397BE0A0AA0A9)。两组均分别代替对应的 2009 版。将截面和整段曲面的要求逐项对照检验记录 |
| 过程控制与规格 | [GB/T 17989.2-2020](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=A02801294945EBB4E05397BE0A0AB6FE) 全部代替已废止的 [GB/T 4091-2001](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77BBAD3A7E05397BE0A0AB82A)。过程能力估计和性能测量查 [GB/T 40681.4-2021](https://std.samr.gov.cn//gb/search/gbDetailed?id=CE1E6A1DD5F958F6E05397BE0A0A68DF)。控制图报警和工件的尺寸超差分开处理 |
| 光滑极限量规和量块 | 技术条件查 [GB/T 1957-2006](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7680FD3A7E05397BE0A0AB82A)，型式与尺寸查 [GB/T 10920-2008](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D75DF4D3A7E05397BE0A0AB82A)。后者的[修订计划](https://std.samr.gov.cn/gb/search/gbDetailed?id=E116673EA089A3B7E05397BE0A0AC6BF)与已实施标准分开核实。量块查 [GB/T 6093-2001](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D78423D3A7E05397BE0A0AB82A)。量规制造公差、位置和磨损界限按所用检验文件确定，不能直接套用外文题目的比例 |
| 直线度与平面度测量 | 检测方法分别查 [GB/T 11336-2004](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C593D3A7E05397BE0A0AB82A)、[GB/T 11337-2004](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=71F772D7CC9DD3A7E05397BE0A0AB82A)。直线度的词汇与参数、规范操作集查 [GB/T 24631.1-2024](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=234D7936AA5AE194E06397BE0A0AA0A9)、[GB/T 24631.2-2024](https://std.samr.gov.cn//gb/search/gbDetailed?id=234D7936AA13E194E06397BE0A0AA0A9)。平面度查 [GB/T 24630.1-2024](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=C81DEFE01D4331E42841D9B0B8490768)、[GB/T 24630.2-2024](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=5AAE3FCF008BA66A5E8878430BBF1B8E)。区分测量方向上的离散读数与规定的几何公差带，按图样和检验方案核对取样、滤波及评定方式 |
| 检测与判定 | 几何公差检测与验证查 [GB/T 1958-2017](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D8223FD3A7E05397BE0A0AB82A)。测量检验判定查 [GB/T 18779.1-2022](https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=EB58F4DA90BAB2A2E05397BE0A0A7D33)，已全部代替 [2002 版](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C446D3A7E05397BE0A0AB82A)。尺寸链区间计算只说明几何关系，实际验收还需计及测量不确定度和约定的判定规则 |

## 用工序卡和图样反查答案

- [工艺基准](https://www.tup.tsinghua.edu.cn/upload/books/yz/088877-01.pdf#page=15)与[工序卡示例](https://www.tup.tsinghua.edu.cn/upload/books/yz/088877-01.pdf#page=23)对照读。分别说明图上尺寸从哪里量、工件靠哪里、夹在哪里、用什么面检验。视图朝向和本序加工面的表达还要和实际装夹核对。
- [导套端面加工](https://oss0-cdn.changxianggu.com/book/chapter/35_9787121344886.pdf#page=7)与[孔加工工步](https://oss0-cdn.changxianggu.com/book/chapter/35_9787121344886.pdf#page=17)分开看。中心孔、钻通、扩孔、粗镗各自保留顺序。按前后直径差核算同轴单边去料，首钻另列。只有首尾模型时，中间工步仍需路线或过程记录证明。
- [支架套零件图](https://oss0-cdn.changxianggu.com/book/chapter/269_9787040427219.pdf#page=1)与[工艺表](https://oss0-cdn.changxianggu.com/book/chapter/269_9787040427219.pdf#page=11)分别列出圆度、圆柱度相关事项。即使用同一台仪器，也要逐项追查被测面、截取范围、处理方法和检验结果。另将[螺纹计算](https://oss0-cdn.changxianggu.com/book/chapter/269_9787040427219.pdf#page=12)与系列选用及公差表对照，保留有争议的原始标记，不能只按螺距代入一列数值。
- [联接套工艺分析](https://fztr.file.gkfz.net/pdf/710c710817488630e3376dbc23aa58ec.pdf#page=4)先核对短孔的有效接触长度，再看后序使用的定位孔。临时工艺基准只作用于对应装夹，不能顺带改写设计基准。
- [车削案例的同页文字与图示](https://www.msvtc.edu.cn/__local/6/7C/1E/0806E918654F223E8340EAFADFF_6933C2C8_860B8C.pdf?e=.pdf#page=163)出现不同钻孔直径。先查图号、工步、刀具和后续扩孔量。无法排除矛盾时，保留两处出处，暂缓采用争议孔径。其余能够独立验证的项目照常核对。

[端淬试验](https://mtil.illinois.edu/tests/jomi)中的测量坐标是距淬火端的距离。它可用于比较材料淬透性，不能作为零件局部的径向硬化层深度。[剑桥课程](https://www.doitpoms.ac.uk/tlplib/jominy/printall.php)分别改变含碳量、奥氏体化温度和合金成分。读曲线时要同时比较起始硬度、过渡区和缓冷端。把仅有冷却介质或表面硬度的选择题用于实物之前，先查钢种、截面、热处理状态和实际测区。

复核时在本机记录出处和页码、原始条件、初答、原解、分歧原因及复验结果。已见解析的示例可用于理解和验证，和独立首答分开计。将能在不同零件上复现的结论和反例补到[程序验证依据](evidence.md)，不把例题答案作为制图默认值。
