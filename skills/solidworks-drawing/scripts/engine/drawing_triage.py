"""Small, local AI review queue. No network, file scanning or model writes."""
from collections import Counter,defaultdict
from hashlib import sha256
import json

_ROUTE={
    'body':('三维孔口、同轴加工层和终止面','实测入口及终点，只修正能唯一决定的孔层'),
    'pattern':('完整阵列、真实内孔和进刀面','排除外圆及背面投影，复核整组半径和角向起点'),
    'datum':('本件检具、装配接触与已确认基准次序','保留已确认的要素，只重查冲突接触和依赖它的公差'),
    'projection':('目标视图、入口法向、遮挡和真实邻面','同向投影唯一时重新关联，必要时换视图或局部剖切'),
    'attachment':('原生目标、孔心或面、测量方向和实测值','同视图批量修复唯一关联，原件保留至读回通过'),
    'finish':('加工范围、精度要求、实际面投影','先比直接标注、旋转和延长线，再考虑引线'),
    'layout':('原生读回、孔口至两向定位链、可用图幅','先在内存比较整链和引线位置，必要时连定位关系一起放大'),
    'evidence':('题面、模型及原解中同一对象的尺寸和起止点','按原始条件复算并确认读图和来源，单列错值、缺条件及已查证的版本差异'),
    'standard':('题目和项目指定的版次、适用范围、实施日期及替代关系','按官方记录复查相关条款并独立复算，不自动换版或更改已确认的工艺要求'),
    'fit':('实际公称段、内外尺寸、已确认的标准版本及配对公差带','复算上下偏差和间隙极值，保留原值供对照，依据冲突时先确认'),
    'process':('已确认的本件要求和检验依据','核对工艺值、安装孔位置度及必要剖面，缺依据的单列'),
    'review':('本件规则和对应的原生记录','按报告定位原因，保留未受影响的项目')
}
_PRIORITY={key:i for i,key in enumerate(_ROUTE)}
def _sig(item):
    data=json.dumps(item,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    return sha256(data.encode()).hexdigest()[:16]

def _fields(row,keys):
    return {k:row[k] for k in keys if row.get(k) is not None}

def _member(value):
    if isinstance(value,str) and value.startswith('h') and value[1:].isdigit():return int(value[1:])
    return value if type(value) is int else None

def _ids(values):
    if not isinstance(values,(list,tuple,set)):values=[values]
    return sorted({n for z in values if (n:=_member(z)) is not None})

def _route(label,domain=None):
    if domain:return domain
    for key,tokens in (
        ('pattern',('分布圆','角向','阵列','pair_axis','rings_')),
        ('datum',('装配','支承','基准','挡肩','配对','接触','定心')),
        ('finish',('粗糙度','加工面','finish','stock_','grade_conflict')),
        ('layout',('排列','排版','压字','引线','穿过','空白','缺少位置','孔位难追','窄段')),
        ('projection',('投影','剖面','截面','剖切','视图','遮挡','入口')),
        ('attachment',('挂接','尺寸','关联','对账','中心线','链','错位')),
        ('body',('同轴','孔向导','实体','向导','保留状态','孔口','螺纹','加工层','钻孔')),
        ('process',('工艺','技术条件','技术要求'))):
        if any(x in label for x in tokens):return key
    return 'review'

def build(inventory,report,*,model='',config='',stage='draw',extra=()):
    """Collect exceptions in a single pass. IDs are scoped to model and configuration."""
    physical,ledger=inventory[:2]
    faces={h['face']:h for h in physical.get('holes',())}
    codes={f:k for k,h in faces.items() for f in h.get('physical_faces',())}
    refs=defaultdict(list)
    for view,items in report.get('openings',{}).items():
        for ob in items:
            key=_member(ob.get('id'))
            if key is not None:refs[key].append(dict(view=view,**_fields(ob,['edge','point'])))
    by_binding=defaultdict(list)
    for name,ids,role in report.get('groups',()):
        by_binding[tuple(name)].extend(ids)
    work={}
    by_name={(k,b[1]):by_binding.get(tuple(b),[]) for b,k,xy in report.get('routing',())}
    def add(reason,targets=(),*,domain=None,view=None,edges=None,detail=None):
        why=str(reason)
        ids=_ids(targets)
        route=_route(why,domain)
        if route=='projection' and not view and ids:
            shared=None
            for i in ids:
                current={r['view'] for r in refs[i]}
                shared=current if shared is None else shared&current
            if shared and len(shared)==1:view=next(iter(shared))
        key=_sig([model,config,route,ids,view,edges,why,detail])
        if key not in work:
            rec=dict(id=key,route=route,reason=why)
            if ids:rec['faces']=ids
            if view:rec['view']=view
            if edges is not None:rec['edges']=edges
            if detail is not None:rec['evidence']=detail
            work[key]=rec
        return work[key]

    missing=set()
    orphan=set()
    breakdown=[]
    tally=None
    evidence={x['id']:x for x in report.get('evidence',()) if isinstance(x,dict) and 'id' in x}
    for issue in [*report.get('issues',()),*extra]:
        if not isinstance(issue,(tuple,list)) or not issue:
            if isinstance(issue,dict):
                add(issue.get('reason','复核'),issue.get('faces',issue.get('face')),detail=issue)
            else:add(issue)
            continue
        key=str(issue[0]);tail=issue[1:]
        if key=='孔口数量与同轴分层统计不一致':
            tally=tail
        elif key in ('向导圆柱未归属','三维向导入口无实体归属') and tail:
            orphan.update(_ids(tail[0]))
            if key not in breakdown:breakdown.append(key)
        elif key=='实体差集' and len(tail)==2:
            tag,payload=tail
            if tag=='absent':missing.update(_ids(payload))
            elif tag=='duplicates':add('同一孔口重复覆盖',payload,domain='attachment')
            else:
                for row in payload:
                    add(tag,row[0],domain='pattern',detail=row)
        elif key=='缺少空白' and len(tail)>1 and isinstance(tail[1],dict):
            add(key,tail[0],domain='layout',view=tail[1].get('view'),detail=tail[1])
        elif key in ('入口','分布圆','管螺纹断面','螺纹制式','缺少空白') and tail:
            why=str(tail[1]) if len(tail)>1 else key
            add(why,tail[0],domain='pattern' if key=='分布圆' else _route(why) if _route(why)!='review' else _route(key))
        elif key=='无法判定保留状态' and tail and isinstance(tail[0],dict):
            ob=tail[0];why=ob.get('reason',key)
            add(why,ob.get('member',ob.get('face')),domain='pattern' if 'axis' in why else 'body',detail=ob)
        elif key=='公差框' and tail and isinstance(tail[0],dict):
            info=tail[0]
            add(info.get('reason',key),view=info.get('view'),domain='datum',detail=info)
        elif key=='evidence' and len(tail)==2:
            row=evidence.get(tail[0],{})
            if row.get('kind')=='projection':
                add('核对投影制式、圆台大小端与同心圆的相对位置，用同一模型点追查对齐基本视图',
                    domain='projection',detail=row)
            elif row.get('kind')=='cam':
                add('复核凸轮初位、反转方向、行程闭合与滚子内包络，核实冲突角的接触位置',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='linkage':
                add('复核机构初位和正负支，区分摆动折返与连续转动，检查整周期、滑块行程、杆长、死点与导套接触范围',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='section_scope':
                add('区分紧固垫圈、隔套和实心件的实际用途，核对剖切平面与轴线、横剖及必要的局部剖',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='axial_stack':
                add('先确认接触与止挡，再核对螺纹有效段和安装净距。总长随位置变化时只核对限制伸出的端面或间隙，勿假定居中或齐平。密封压缩量须有设计依据',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='section_register':
                add('先按投影制式及同名点认母图，再用台肩、孔口和挡圈沿公共投影的位置辨剖切行，逐端核箭头',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='hole_callout':
                add('按实际孔口逐层核对螺纹规格、牙深、底孔、锪平或埋头孔及起算面。分清深度与直径，勿以图形比例推算加工值',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='angle_witness':
                add('检查两支箭的尖端是否各自落在指定的中心线、棱边或延长线上，用弧中点判断实际量取的角域',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='witness_chain':
                add('沿箭尖核对端面、孔心与起算面。半图单箭头须确认尾端越过对称轴或断裂处，区分单边定位与全宽，再按注值复算整链',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='parallel_key':
                add('确认普通平键已坐底、同轴、槽深起点和顶隙。圆角不能当槽深，装配不穿透仍可能顶死',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='material':
                if 'material_condition_unknown' in row['issues']:
                    label='实体修饰符未确认，回看原始公差框的被测要素格，别用基准格或参考答案补符号'
                elif 'missing_tolerance' in row['issues']:
                    label='补核该行几何公差值。尺寸补偿量仅为增量，不能用它或参考答案补出原注公差'
                else:
                    label='沿该公差行核对直径带、实体修饰符及对应尺寸极限。逐行计算，不共用补偿，勿用局部直径代替全长'
                add(label,domain='evidence',detail=row)
            elif row.get('kind')=='envelope':
                add('分别复核两点极值及轴的最小外接、孔的最大内接边界，包容符号随尺寸',
                    domain='evidence',detail=row)
            elif row.get('kind')=='plate_register':
                add('逐个核对配合件的孔轴、孔数与角向。先查分布圆和内外边界，禁止用题签数值或拟合旋转消除错位',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='clevis':
                add('对齐实际销轴，量两耳内侧净距和中间件在销孔两侧的实宽。分别核对两侧间隙、沉台和其他轮廓干涉，不得以改图消除装配冲突。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='terminal_seat':
                add('先确认外端压紧还是槽内限位。沿轴向自由端核实实际承压面、垫圈次序、有效旋合和露出量。只要平移后仍有材料干涉，就保留原件待审',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='practice_scale':
                add('仅限题目明示量图。优先复核 recheck 中同一段在不同视图的起止点，再核对同区缩放、双向校准及取整。拟合值不得作设计尺寸',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='axonometric_stations':
                add('沿同一轴测图复核所列角点和共面关系，检查槽底是否抬升、开口是否提前终止。仍无法分清时保留两解，换方向取证',
                    domain='projection',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='opening_witness':
                add('按槽长和槽宽方向分开追箭尖。检查外边到圆心的定位、两圆心距、两侧切边和总长，缺量只补独立依据',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='surface_net':
                add('核对真边长、斜母线、截面和接缝。按原始周长复核展开角，单列越端切口或跨缝孔，勿用于下料',
                    domain='evidence',detail={k:v for k,v in row.items()
                                              if k not in ('stations','outline','windows','patches')})
            elif row.get('kind')=='circular_projection':
                add('确认同一正圆、正投影与真正的长短轴，复算圆面倾角和轴线倾角，保留未确定的倾斜方向',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='flight':
                add('核对单头螺旋面左端起点、正视轴向、旋向、导程和实际遮挡范围',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='tolerance_stack':
                add('逐环追到起算面，核对增减方向、直径折半、极限组合和封闭环两端余量',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='fit_choice':
                add('按实际尺寸段查孔轴偏差，区分配合类别相同、极限值相同与满足功能范围。未查到的候选留待确认',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='spur_pair':
                add('先核对直齿、外啮合、标准中心距与未变位条件，再沿真实轴向核齿宽重合。全剖啮合处只保留一条节线，分清可见与遮挡齿顶，不按齿顶包络相交判断干涉。齿数偏少时核对根切与刀具，不改设计',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='taper_seat':
                add('核对两锥面的大小端、实际轴向接触范围和独立定位孔，不能用锥面位置推定预紧量',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='v_seat':
                add('核对 V 形座两斜面的实际开口、接触范围、退刀槽与圆柱直径。工件若与固定挡面相交，先查装夹状态和可动件，勿按图缩小工件',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='fixture_constraints':
                add('按检验和加工所需方向复核接触点，支承数不等于独立约束数。夹紧、辅助支承及未接触外侧面不参与定位。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='locating_error':
                add('核对实际定位直径和工序基准，分清固定贴紧、单向偏移界限和任意接触。按同一组极限状态求定位极差，保留未知接触及图样冲突。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='fit_inverse':
                add('核对基准制、孔轴等级差和单面镀层。孔轴各自的成品带与间隙都需满足，目录未找到时保留原要求。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='fastener_entry':
                add('从独立零件图的偏置和伸出方向核对穿入侧，头部经通孔再到螺纹侧。两侧一起反向也要复核。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='rack_pinion':
                add('从啮合点复核旋向和行程，手柄松开重装时单独核对齿轮转角。逐齿按模数算节距并检查全长、越界和根切。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='inclined_edges':
                add('先在实形中确认哪几条边共用投影长度。绕已知铰线求全部可行倾角和另一投影，先用最能区分方案的一边消除多解，答案角不参与解算。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='rivet_study':
                add('分清题设的铆接头型、搭接或对接、盖板层数及错排相位。按直径和独立板厚核对剖切位置、沉入深度与头部边界。比例仅用于该练习。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='sleeve_study':
                add('看清两轴端是对接还是半搭接，再核实套筒比例和键底接触形式。不同教材的套长和外径须成组采用，别混进生产设计。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='slotted_lever':
                add('按销心全行程复核槽端与槽宽、挡肩和凸缘两种朝向，区分支点奇位、回转和摆动。按实际装配支核算瞬时滑枕位置',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='taper_pin':
                add('按独立参照核实小端朝向。检查销穿过的各段是否在同一位置接触，勿按单孔的解强行就位。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='slot_fastener':
                add('核对沉槽圆端、实测六角头对边和截角。分开判断居中行程及需要利用孔隙才能达到的位置。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='half_projection':
                add('查明视图方向与保留半边的约定。先判母图是外观还是全剖，再按中心面核对实际留下的轮廓。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='aligned_projection':
                add('按各段剖切箭头核对转正方向和真距。分开复核纵剖轮辐、连续腹板和剖切面后仍按原位投影的结构。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='face_register':
                add('确认贴合面、止口与两侧孔心的功能对应，查局部通道和实体干涉，不由孔口反推螺纹或公差',
                    domain='evidence',detail=row)
            elif row.get('kind')=='port_dimensions':
                add('从已确认的安装面查连接口端面与孔轴，沿同一方向另量外形，检查图上实测起止要素',
                    domain='evidence',detail=row)
            elif row.get('kind')=='slide_stroke':
                add('沿开口方向检查两止挡、实际工作面、有效搭接和全程碰撞，区分当前开口、极限和行程',
                    domain='evidence',detail=row)
            elif row.get('kind')=='thread_sources':
                add('按同一螺纹副复核两零件与原明细的标记，单列参考解和练习稿的错项，核实适用版本',
                    domain='evidence',detail=row)
            elif row.get('kind')=='fit_grade':
                add('分开核对 IT 宽度与上下偏差。出现整十倍率时查原件小数点和单位，不能据最接近的选项改设计值。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='bearing_seat':
                add('核实轴承及套圈相对载荷方向、轴向移动要求、结构和加工。圆柱度与挡肩跳动分别指向配合段和端面。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='wedge_key':
                add('按装配方向复查楔键工作面和轮毂斜度、两侧间隙与有效贴合范围。按轴向交叠位置核对圆头槽与方角，不能根据示意装配图改宽度',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='opening_views':
                add('从两向孔壁核对同一高度段，先排除多个孔重影。分别查直径、总长、端距和两向孔心，配对不唯一时找正视孔口或装配证据',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='bearing_section':
                add('确认轴承实例和画法。滚动体留白，规定画法按同套套圈统一剖面线，配套件另查。先核对 unread 所列的剖面块。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='auxiliary_transfer':
                add('核对积聚线端点、斜面边界和同名孔心。按已确认的投影法或箭头定向，单独排查真形镜像。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='projection_pair':
                add('按共用轴移取同名点。确认左、右方向及积聚线两端。解析换掉已知视图时隔离该题，不按错配图形改规则。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='keyway_standard':
                add('按实际轴槽或毂槽复核键截面、联结种类、槽宽及跨距偏差方向',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='drawing_scale':
                add('按图上长度与实物长度之比核对比例类别，复查给定选项和印刷答案',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='spring_section':
                add('区分支承圈、有效圈、标注旋向与图示方向，按已知端部条件核实自由高度和直径',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('markers') and any(isinstance(i,str) and
                     (':front:' in i or ':plan:' in i)for i in row.get('issues',[])):
                add('核对同名圆点完整边界、圆心和投影方向，投射线止于圆周时用圆心定位',
                    domain='evidence',detail=row)
            elif row.get('kind')=='projection_distance':
                add('核对同名点、最近点是否在有效线段内及校尺误差。只有无限轴允许延长，平行重叠时勿指定唯一垂足，量图末位不可靠时核对原始数据',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='plane_projection' and row.get('task')=='descent':
                add('按圆心竖直落到有限斜面，沿最大坡度线取首个出口。先离开侧边时不延长到目标高度',
                    domain='evidence',detail=row)
            elif row.get('kind')=='plane_projection':
                add('沿同名点复核配准和面边界。线面夹角先保留所有几何解，仅凭明确象限筛选。反射线必须实际命中有限的面，核对方向和目标偏距',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='projected_path':
                add('量图折线逐段复原空间实长后再求和。分清纸面校准和实物比例，单侧带单位时先确认另一侧，禁止按答案倒推倍率',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='fold_axis':
                add('按实长与积聚点核对两次换面。面内点不共面、点位近轴或方向不明时先追查原始投影',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='mixed_views':
                add('核对混排候选图的主视方向、轴测棱线、实面遮挡和虚实线。多解时只保留所有最大配对共有的结论',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='pipe_route':
                add('斜段在指定视向积聚成点。保留原路径，核对视向或增加有实际长度的投影。'
                    if 'end_on_run' in row.get('issues',()) else
                    '用另一张投影或剖面核对分歧段的实际深度、端点和走向。不要把投影交叉当成连通点，勿将多条可行路径拼到一起',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='thread_locus':
                add('轴端平切还是径向收尾需分两端识别，按各条棱的真实终止角、旋向和轴端截高核查。',
                    domain='evidence',detail={k:v for k,v in row.items() if k!='stations'})
            elif row.get('kind')=='projectors':
                add('检查同名点的投影连线与公共轴是否垂直，复原深度、高度和实长，区分线段与延长线',
                    domain='projection',detail=row)
            else:add('核对原始尺寸及适用条件',domain='evidence',detail=row or tail)
        elif key in ('thread_profile','taper') and len(tail)==2:
            name,label=('profiles','螺纹牙型、成员与适用尺寸') if key=='thread_profile' else ('tapers','斜面、锥面及轴向测量起点')
            detail=[x for x in report.get(name,()) if x.get('id')==tail[0] and x.get('issues')]
            add('复核'+label,domain='evidence',detail=detail or tail)
        elif key=='加工面范围' and len(tail)==2 and isinstance(tail[1],dict):
            rec=tail[1]
            label={
                'confirm_scope':'依据工艺和引出位置确认仅所指面还是整圈加工，不按可见棱面数推定',
                'overlapping_scopes':'不同标注指向同一实体面，先查重复及分区要求',
                'side_count_conflict':'截面实有棱面数不符，核对内外轮廓和适用加工范围',
                'check_interior_point':'核实模型坐标，改取实际平面内部的点，避开孔口和棱边',
            }.get(rec.get('reason'),'核对加工范围、棱柱轴线及完整横截面，避开倒角和开口')
            add(label,view=tail[0],domain='finish',detail=rec)
        elif key=='投影复算' and len(tail)==2 and isinstance(tail[1],dict):
            rec=tail[1]
            if rec.get('kind')=='auxiliary_rotation':
                label='按母图箭头和投影转轴核对斜视图旋转方向与角度，调整配置或旋转标记'
            elif rec.get('kind')=='break_edges':
                label='局部剖须核对从开口看到的后方结构。按实料分界恢复台阶弧和槽壁，整图轮廓另看修订结果'
            elif rec.get('kind')=='break_wave':
                label='局部剖分界需核对剖切深度、观察侧材料与孔口。'+str(rec.get('reason',''))
            elif rec.get('kind')=='true_face':
                label='用面内点核对目标平面、视向和前方遮挡。斜面真形保留本面开口，剔除相邻台阶，整件投影另查'
            elif rec.get('kind')=='draft_ink':
                label='核对题图完整性和视向后，按区间补缺棱、删余线、切换错误线型，比较修订后的整幅练习投影'
            elif rec.get('kind')=='center_traces':
                label='核对球心、回转轴及对称面在本视图的投影。补漏前让出重合的可见边和虚线，核实超长段是否另有归属'
            elif rec.get('kind')=='inclined_mouths':
                label='查斜面与圆柱面的真实交线，正对孔轴量直径，沿斜面法向核对椭圆，投影重合时换向区分'
            elif 'near' in rec and 'far' in rec and 'relation' in rec:
                label='逐端追查斜孔两端椭圆与实际遮挡，分开核对近端和远端的弧段'
            elif rec.get('kind')=='facets':
                label='在装配姿态下从端面复核棱柱可见面数、各带宽度和相邻件遮挡'
                if rec.get('size_matches') is False:
                    label='按明注尺寸核实正多边形边长、对边宽与对角宽，检查模型比例和图示。'+label
            elif rec.get('kind')=='layers':
                label='按另一视图的深度分界复核两侧壁和中间空隙，追查隐藏边是否贯穿'
            elif rec.get('kind')=='removed':
                label='复核移出断面。通过回转孔轴线或非圆孔造成完全分离时，按对应开口局部补画剖后可见边，保留相邻铣平面'
                if rec.get('linework',{}).get('reason'):label+='。'+rec['linework']['reason']
            elif rec.get('kind') in ('break','full','half','offset'):
                title='断口' if rec['kind']=='break' else '剖切'
                label=(title+'位置待核实，'+str(rec.get('reason','复查截面边界'))
                       if rec.get('status')=='uncertain' else
                       title+'剖面线与材料不符，按截面编号查 regions，保留内孔及开口留白')
                if 'linework' in rec:
                    lines=rec['linework']
                    if (lines.get('add') or lines.get('remove') or lines.get('unsupported_curves')
                            or lines.get('review') or lines.get('reason')):
                        label='复核剖后可见轮廓，按明细补漏线、去多线，阶梯转折不画分界'
                        if lines.get('missing_beyond'):label+='。孔后或台阶后仍有可见边'
                    if lines.get('add_intersections') or lines.get('remove_intersections'):
                        label='按剖后遮挡核对相贯线的分支、可见范围和分界，勿以直线代替曲线'
                        if lines.get('missing_beyond_intersections'):label+='。孔壁后仍有可见相贯线'
                if rec.get('lining')=='longitudinal_ribs':
                    label='纵剖肋板留白，沿肋根补分界。按 material 和 lining_required 区分孔、肋板及应画剖面线的实料'
                if rec.get('lining')=='local_only':
                    label='实心轴纵剖仅在局部剖界内画新切材料，沿横孔两壁或圆弧槽底核对，保留孔槽、纵剖销键和其余轴段留白'
                if rec.get('action')=='switch_half':
                    label='按剖切拐角改为'+{'top':'上','bottom':'下','left':'左','right':'右'}[rec['side']]+'半剖，重算孔槽、可见边和剖面范围'
                if any(q.get('action')=='review_boundary' for q in rec.get('checks',())):
                    label+='。落在边界的点需向两侧复查'
            else:
                label='沿视线复查台阶、遮挡和可见范围' if 'runs' in rec else '探针过边界或相切，移至相邻区间复查'
            add(label,view=tail[0],domain='projection',detail=tail[1])
        elif key=='标准版本' and tail and isinstance(tail[0],dict):
            add('核对标准实施日期和适用条款',domain='standard',detail=tail[0])
        elif key=='键槽剖面' and tail and isinstance(tail[0],dict):
            add('确认平键规格、实际槽截面及联结种类',view=tail[0].get('view'),domain='fit',detail=tail[0])
        elif key=='配合偏差' and tail and isinstance(tail[0],dict):
            info=tail[0]
            add('配合代号、标准或偏差不符',info.get('faces',()),view=info.get('view'),
                domain='fit',detail=info)
        elif key in ('槽中心','槽剖视') and len(tail) in (2,3):
            view=tail[0] if len(tail)==3 else None
            add(key+' / '+str(tail[-1]),tail[-2],view=view,domain='projection',
                detail='核对同一入口的相切侧壁、圆头中心、剖切深度与原生中心线归属')
        elif key=='装配' and tail and isinstance(tail[0],dict):
            ob=tail[0]
            add(ob.get('reason',key),ob.get('faces',()),domain='datum',detail=ob)
        elif key=='粗糙度覆盖' and tail:
            add(key,tail[0],domain='finish',detail=tail)
        elif key.startswith('孔位难追') and tail:
            for row in tail[0]:
                add('孔位难追',by_name.get((row.get('view'),row.get('hole')),()),domain='layout',view=row.get('view'),detail=row)
        elif key in ('排版','标注压字','引线穿过其他孔口') and tail:
            marks=tail[0]
            if isinstance(marks,(list,tuple)):
                for item in marks:
                    ids=[]
                    if isinstance(item,(list,tuple)):
                        for token in item:
                            if isinstance(token,(list,tuple)) and len(token)==2 and all(isinstance(x,str)for x in token):
                                ids.extend(by_binding.get(tuple(token),()))
                    add(key,ids,domain='layout',detail=item)
            else:add(key,domain='layout',detail=marks)
        elif len(tail)>=3 and isinstance(tail[0],str) and tail[0] in ('chain','hole','angle','axis','pitch','PCD','pilot','center'):
            kind,source,why=tail[:3]
            ids=report.get('failed_groups',{}).get(key,{}).get(str(source),[]) if kind=='hole' else []
            add(why,ids,view=key,edges=source,domain='attachment',detail=kind)
        elif len(tail)>=2 and tail[0] in ('定位依据待核实','定位尺寸缺少位置','孔心投影、轴向或深度与模型不符'):
            add(tail[0],view=key,edges=tail[-1],detail=tail[1:-1])
        elif key.startswith(('本件超出已核准','本件尚无已核准')):
            add('核对新件工艺执行结果',domain='process',detail=key)
        else:add(key,detail=tail)
    if orphan:
        add('孔向导与成品孔口未能一一对应',orphan,domain='body',
            detail=dict(signals=breakdown,counts=tally))
    elif tally is not None:
        add('孔口数量与同轴分层统计不一致',domain='body',detail=tally)
    if stage=='inspect':
        for r in physical.get('internal_recesses',()):
            ids=[r['wall']]+[p[k] for p in r['sides'] for k in ('shoulder','neighbor')]
            add('孔内两肩之间有扩径环槽，在轴剖核对槽宽、槽径、轴向位置和邻接牙段，按用途决定标法',
                ids,domain='process',detail=r)
    for z in physical.get('solid_profiles',()):
        if stage=='inspect' and z.get('kind')=='channel_stop':
            add('通道内侧有独立封底孔段，核对圆柱终点与设计起算基准，勿从内壁曲面猜深度或合称攻通',
                z['faces'],domain='process',detail=_fields(z,['entry','other','intersection','stages','possible_reference']))
        if stage=='inspect' and z.get('kind')=='stepped_to_channel':
            add('入口有环肩，核对台阶用途与深度起点，通入横孔的末段只量直径',
                z['faces'],domain='process',detail=_fields(z,['entry','intersection','stages']))
        if stage=='inspect' and z.get('kind')=='radial_channel' and 'shoulder' in z:
            add('确认曲面入口沉台的起算母线，仅标到环肩的深度',z['faces'],domain='process',
                detail=_fields(z,['entry','shoulder','carrier','intersection','stages']))
        if stage=='inspect' and z.get('kind')=='shaft_blind':
            add('轴上盲孔须回查外圆起算依据，核实有效孔底',z['faces'],domain='process',
                detail=_fields(z,['entry','other','carrier','section_span','offset_mm']))
        if z.get('kind')=='uncertain':
            title=('相交孔需回查入口、分段孔壁、交界及对侧开口' if z.get('reason')=='crossing'
                   else '无向导圆柱的实体开口或终点不唯一')
            if z.get('reason')=='radial_step':
                title='曲面入口的台阶与横孔关系待核，检查外圆相贯线和肩面是否闭合'
            if z.get('reason')=='shaft_wall':
                title='轴上横孔需核实偏心、外圆相贯线及盲端起算面'
            add(title,z.get('faces'),domain='body',detail=z)
    if stage=='inspect':
        for item in physical.get('review',()):
            add('核对同轴加工层和终止面',item.get('face'),domain='body',detail=item.get('issues'))
    covered={i for r in work.values() if r['route'] in ('attachment','body','projection','layout')
             for i in r.get('faces',())}
    for i in sorted(missing-covered):
        add('成品孔口缺少有效标注',i,domain='body')
    for row in work.values():
        if missing.intersection(row.get('faces',())):row['missing']=sorted(missing.intersection(row['faces']))
    items=sorted(work.values(),key=lambda r:(_PRIORITY[r['route']],r.get('view',''),r.get('faces',[]),r['id']))
    need={i for row in items for i in row.get('faces',())}
    context={}
    for f in sorted(need):
        j=f if f in faces else codes.get(f)
        if j is None:continue
        h=faces[j]
        ctx=_fields(h,['face','feature','kind','spec','thread_class','standard','fastener_type','wizard_size',
            'thread_problem','entry','normal','entry_face','diameter',
            'nominal_thread_depth','nominal_bore_depth','bore_through','tap_through','wall','exit_face',
            'bore_depth','stages','issues'])
        if j in refs:ctx['openings']=refs[j]
        context[str(f)]=ctx
    if need:
        from thread_specs import parts
        for row in ledger.get('holes',()):
            matches=need.intersection(row.get('codes',()))
            if not matches:continue
            ref=_fields(row,['id','feature','spec','axis','center','origin','plane','diameter','thread',
                'bore','thread_depth','drill_depth','end_condition','thread_end_condition'])
            nominal=parts(row.get('spec'))
            if nominal and row.get('thread') and abs(float(nominal[0])-row['thread'])>.003:
                ref['conflict']='螺纹规格与向导大径不一致'
            for f in matches:context.setdefault(str(f),{}).setdefault('wizard',[]).append(ref)
    counts=Counter(r['route'] for r in items)
    result=dict(version=1,model_digest=model,config=config,stage=stage,count=len(items),
        by_route=dict(counts),tasks=items,context=context,
        guidance={key:dict(check=_ROUTE[key][0],next=_ROUTE[key][1]) for key in counts})
    if 'datum' in counts and report.get('fixture'):
        result['fixture']=_fields(report['fixture'],['faces','order','complete','reason',
            'source','candidates','candidate_only','opposite','evidence'])
    return result
