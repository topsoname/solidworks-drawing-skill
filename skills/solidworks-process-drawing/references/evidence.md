# 工序判断的验证依据

下面记录从公开解题资料中抽出的复核方法和适用范围。题目及其解析归原网站或作者所有。程序回归一律使用另造的虚构几何和尺寸。本项目不收录题库。

| 审图时容易漏看的地方 | 核对方法 | 原资料 |
|---|---|---|
| 进刀端和主视方向混用 | 按本序装夹选主视方向与图上方，保留孔口正视及表达轴向深度所需的投影。三维的标准视向仅作为构建投影的起点 | [工序卡片与示例](https://www.tup.tsinghua.edu.cn/upload/books/yz/088877-01.pdf#page=23) · [支座车削示例](https://www.tup.tsinghua.edu.cn/upload/books/yz/098154-01.pdf#page=23) · [视图角度](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~Angle.html) · [模型到图纸的变换](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~ModelToViewTransform.html) |
| 同一零件插槽和磨孔的相邻轮廓 | 只在当前工作图上按已确认方案强调本序加工边，验证轮廓的实际三维邻面并在重开后核对线条显示 | [本序表面表达](https://www.tup.tsinghua.edu.cn/upload/books/yz/088877-01.pdf#page=23) · [原生边线宽](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~SetLineWidth.html) · [视图线条读回](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetPolylines7.html) |
| 图上同一根轴线在各序的作用 | 先标明工序尺寸的起算面，再独立核对定位、夹紧和检验。基准重合后还要核对定位副的位移 | [机械制造技术基础的基准示例](https://www.zstp.edu.cn/__local/E/7F/39/261A74EC24486A20AD8C35AE2DD_73911382_2FFB00.pdf) · [工装夹具试题四](https://www.zstp.edu.cn/__local/3/76/33/184783CFC4A72FD079B2474677D_8EB69733_22078.pdf) |
| 定位点数、单向运动和独立运动混用 | 以本序必需限制的运动为目标。理想闭合接触的约束矩阵只用六个刚体运动分量。夹紧、间隙和力学稳定性单独评审 | [夹具判断题原解析](https://www.zstp.edu.cn/__local/8/E1/33/9931B3895019D88C233DF8C04B2_A9E3E06E_2A100.pdf) · [Carr Lane 定位与夹紧](https://www.carrlane.com/engineering-resources/fixture-design-principles/locating-clamping-principles/ctl) |
| 两孔定位可能因孔距差卡死 | 只在明确使用圆柱销和菱形销时核对减窄方向。给足两孔及销的极限尺寸、孔距、削边形状后，再核算间隙和圆弧带的让位条件。接触长度另核。 | [一圆一菱的原解析](https://testbook.com/question-answer/a-diamond-pin-is-used-in-conjunction-with-a-round--62d569fff83cd8c9e427508a) · [Carr Lane 定位销](https://www.carrlane.com/product/locating-pins/locating-pins) |
| 销孔定位全变动量误当单侧偏移 | 区分单边径向间隙、任意边接触的全变动量、名义孔距下的单向与双向角误差 | [工件在夹具中的定位，例 10-1、10-2](https://fztr.file.gkfz.net/pdf/989daa68906a3b9d8d5873b84eeb0ecd.pdf#page=25) |
| 改变定位方向或起算母线 | 分清固定贴靠和任意边接触，在实际量取方向上求变动。V 形块上量到同一外圆时先合并同源位移，量到另一轴段时另核相对轴位 | [图 2-38、2-41、2-44、2-45、2-47 及解题步骤](https://oss0-cdn.changxianggu.com/book/chapter/5_9787111592822.pdf#page=37) · [例 4 的五个方向](https://elearning.gdpepe.edu.cn/suite/portal/res?key=18485488#page=22) · [销孔定位例 1、3](https://www.huaienedu.com/uploads/20240829/1f479567e64159c0077a7dd49c4ebf0a.pdf#page=16) |
| 同一方向的单侧极限和批间变化混用 | 用明确的孔径、销径上下限分别计算最大绝对偏移和投影全幅。已知固定销实测值时，两项的变化可以不同 | [同侧贴靠图示](https://yingxiao2.s3.cn-north-1.amazonaws.com.cn/2020/pdf13/1581571430638.pdf#page=107) · [心轴铣槽的基准关系](https://www.zstp.edu.cn/__local/B/33/F9/D83EEBE6529C3120E43D516A6AB_E4B3132D_125423.pdf#page=20) · [配合偏差表](https://www.steinel.com/fileadmin/user_upload/STEINEL-PI-Guide-units-standard-guide-units.pdf#page=12) |
| 单边镀层厚度误作直径增量 | 按实际覆盖面确定方向和系数，反算后按指定步距向内取值，回代核验两个极限 | [工艺规程典型习题，例 1.10 至 1.13](https://jx.gdgm.cn/skills/portal/blob?key=38722817#page=6) |
| 铰孔尺寸达标后跳过位置核对 | 核对预孔、改径和最小单边余量，移心由明确的纠偏工步处理 | [加工顺序](https://testbook.com/question-answer/for-producing-more-accurate-holes-the-sequence-of--5d5c0715fdb8bb72146a3a2c) · [铰削的能力边界](https://testbook.com/question-answer/reaming-is-primarily-used-for-achieving--69acb5fc5bb7ad2ad799faf2) |
| 直径差误作单边去料量 | 区分外圆和内孔的增减方向。对键槽按槽底至对侧孔壁反算，计入最大径向偏移，逐项回代两端点 | [尺寸链计算方法，例 4-3、4-4](https://www.swcreo.com/wp-content/uploads/2025/03/%E5%B0%BA%E5%AF%B8%E9%93%BE%E8%AE%A1%E7%AE%97%E6%96%B9%E6%B3%95.pdf#page=26) |
| 反复改径或调换端面造成余量计算错误 | 按原插槽时的孔径反算槽尺寸，轴心变化按指定方向的极值计入。翻面后沿实际车、磨顺序逐次检查端面余量 | [图 2-23 至 2-27 的内圆磨削和端面余量](https://yingxiao2.s3.cn-north-1.amazonaws.com.cn/2020/pdf13/1581571430638.pdf#page=51) · [例 3-3、3-4 的键槽与渗层](https://oss0-cdn.changxianggu.com/book/chapter/5_9787111412038.pdf#page=28) |
| 插槽、钻孔、去毛刺误合并到成品图上 | 对照路线分出本序、留给后续的要素和检验起点。工步划分还取决于本件设备和装夹 | [机械制造技术基础三套试题与参考解答](https://elearning.gdpepe.edu.cn/suite/portal/blob?key=18434687) |
| 去料方向与垫片分级 | 先判明修去材料时封闭环的增减，保留最低刮研余量。选择垫片时核对未装片空位的连续覆盖。有讲义将非整数级数取小，所列分级之间存在空档 | [例 3-7 至 3-9](https://oss0-cdn.changxianggu.com/book/chapter/5_9787111412038.pdf#page=40) · [溜板、床身和调整环的例题](https://fztr.file.gkfz.net/pdf/5a55103faddde778af77f1907c9aee70.pdf#page=5) |
| 题库选项或走刀量被抄作图面数值 | 最近选项不能核准底孔直径。钻尖切入、越程与图上有效深度分开 | [钻孔与铰孔原解析](https://testbook.com/objective-questions/mcq-on-drilling-and-reaming--5eea6a0c39140f30f369e119) · [含钻尖与越程的计算题](https://testbook.com/question-answer/in-a-single-pass-drilling-operation-a-through-hol--565c4d4a995a2d0c5d4bf716) |
| 把示意顶角当成刀具参数 | 从圆柱末端另算尖高，核对实体顶点与背面。验算攻丝空间时只用有效底孔深度 | [钻孔与牙深图示](https://courses.gdut.edu.cn/pluginfile.php/671534/mod_resource/content/0/7%E6%A0%87%E5%87%86%E4%BB%B6%E5%92%8C%E5%B8%B8%E7%94%A8%E4%BB%B6-%E7%AC%AC1%E8%8A%82%E8%9E%BA%E7%BA%B9.pdf#page=26) · [通孔进给原解析](https://testbook.com/question-answer/a-20-mm-diameter-through-hole-is-to-be-drilled-in--5fce7f8a1d87e89687cbfdb5) · [孔向导顶角属性](https://help.solidworks.com/2021/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IWizardHoleFeatureData2~DrillAngle.html) |
| 单侧层厚与直径变化混用 | 内、外圆符号相反。反算涂前直径后，按基体和磨后表面直接复核余层 | [轴套图 2-26](https://yingxiao2.s3.cn-north-1.amazonaws.com.cn/2020/pdf13/1581571430638.pdf#page=52) · [镀层配合原题](https://testbook.com/question-answer/a-circular-shaft-having-diameter-65-00_-0-05--5d91902bf60d5d078f1e3db4) |
| 用孔中截面偏移代替出口引偏 | 按工步区分刀具和钻套，计入导向段、排屑间距和实际孔深。分别核单侧偏移与贯穿区间上的轴线变化 | [连杆钻夹具例 3-5](https://yingxiao2.s3.cn-north-1.amazonaws.com.cn/2020/pdf13/1581571430638.pdf#page=147) · [快换钻套例 4](https://dspace.library.khai.edu/xmlui/bitstream/handle/123456789/8116/Knyazyev_Fundamentals.pdf?isAllowed=y&sequence=1#page=95) |

## 如何复核改动

本模块覆盖工序状态、主轴方向上的简单圆柱及平面、具有完整台肩与独立原生孔记录的单层平底沉孔、平底盲孔、普通孔向导整圆锥底盲孔和单个居中的直通键槽。检具间隙、受力变形、刀具适用性、表面质量与其他工序能力仍须依据本件资料判断。题库与原解析冲突时保留疑项，不把某个答案自动升为生产规则。

在仓库根目录分两个进程执行 `python -m unittest discover -s tests` 和 `python -m unittest discover -s tests/process`。前者验证设计，后者验证工艺副本及新增检查。程序复核见 [工序测试](../../../tests/process/engine)。
