"""Fixture-specific planning and geometry-based release checks in drawing millimetres."""
from math import dist
import re
import fixture_sheet as fs
from fixture_sheet import require

HEADERS=('标签','X 位置','Y 位置','大小')
TYPES=(103,101,102,105)
def set_table(tb,setprop,getprop,*,widths=(11.,16.,16.,47.),height=5.08,font_height=3.25):
    """Keep all native column types, same-size merges and model-driven size data."""
    require(tb.ColumnCount==4 and tuple(tb.GetColumnType(i) for i in range(4))==TYPES,'需要原生四列孔表')
    require(tb.HoleTable.CombineSameSize,'须合并同规格孔')
    text=tb.GetTextFormat
    text.CharHeight=font_height/1000
    text.TypeFaceName='仿宋_GB2312'
    tb.SetTextFormat(False,text)
    for i,key in enumerate(HEADERS):
        setprop(tb,'Text2',0,i,False,key)
        tb.SetColumnWidth(i,widths[i]/1000.,0)
    for r in range(tb.RowCount):
        tb.SetRowVerticalGap(r,.00032)
        tb.SetRowHeight(r,height/1000.,0)
    validate_table(tb,getprop)
    return sum(tb.GetRowHeight(r) for r in range(tb.RowCount))*1000
def validate_table(tb,getprop):
    require(tb.ColumnCount==4 and tuple(tb.GetColumnType(i)for i in range(4))==TYPES,'孔表列或原生类型不符')
    require([getprop(tb,'DisplayedText2',0,i,False).replace(' ','')for i in range(4)]==[s.replace(' ','')for s in HEADERS],'孔表表头不符')
    require(tb.HoleTable.CombineSameSize,'相同规格没有合并')
def surface_plan(family,surfaces):
    """Map actual role to a native surface sign. Non-mounting faces of blocks are implicit."""
    require(family in ('plate','stand','block'),'未知工艺类别')
    out={}
    for element,role in surfaces.items():
        if role=='mount':out[element]=3.2 if family=='block'else 1.6
        if role=='contact'and family!='block':out[element]=3.2
    return dict(explicit=out,other=6.3)
def dimension_style(category,quantity=1,*,contour=False,reverse=False,wizard=True):
    if contour:
        require(category in ('diameter','sleeve') and not reverse,'螺纹、沉头和盲孔不得按轮廓大圆处理')
        category='sleeve'
    return fs.hole_text(category,quantity,wizard=wizard,reverse=reverse)
def line_clearance(segment,solid,limit=2.0):
    """Reject parallel dimension lines that read as the same stroke as a visible contour. Endpoint crossings are legal."""
    x,y,x1,y1=segment[:4];dx=x1-x;dy=y1-y
    length=(dx*dx+dy*dy)**.5
    if length<.01:return []
    vx,vy=dx/length,dy/length;issues=[]
    for n,edge in enumerate(solid):
        a,b,c,d=edge[:4]
        s=(a-x)*vx+(b-y)*vy;t=(c-x)*vx+(d-y)*vy
        u=(b-y)*vx-(a-x)*vy;v=(d-y)*vx-(c-x)*vy
        if abs(u-v)>.03 or abs(u)>=limit:continue
        span=min(length,max(s,t))-max(0,min(s,t))
        if span>min(2,length*.48):issues.append((n,round(abs(u),3)))
    return issues
def outside(bounds,box):
    a,b,c,d=box;l,y,r,t=bounds
    return c<=l or a>=r or b>=t or d<=y
def best_spot(bounds,options):
    """Candidates use measured availability after stroke rejection. A large, clear outer area can win."""
    legal=[x for x in options if x['free']>0 and not x.get('contact') and not x.get('wrong_side')]
    if not legal:return None
    def rank(x):
        return (x.get('crossings',0), x.get('leader',0)*.22 - min(24,x['free']) - .5*outside(bounds,x['box']))
    return min(legal,key=rank)
def dimension_envelope(record,scene,span,tol=.025):
    """Match each overall to a measured dimension and the two limits of its actual projected model axis."""
    matches={};options=[]
    for step in record:
        if step['kind'] not in ('h','v') or step.get('opt',{}).get('reference'):continue
        k=step['k'];d=0 if step['kind']=='h'else 1
        mat=scene['ex'][k]['mat'];vec=mat[d:9:3]
        j=max(range(3),key=lambda j:abs(vec[j]))
        if abs(abs(vec[j])-1)>.00001:continue
        a=step.get('mm')
        if a is None or abs(a-span[j])>tol:continue
        def end(ref):
            e=scene['G'][k][str(ref if isinstance(ref,int) else ref[0])]
            if isinstance(ref,int):return e[2+d]
            return e[2+2*ref[1]+d]
        actual=sorted(end(q)for q in step['ref'])
        if len(actual)!=2 or abs((actual[1]-actual[0])/mat[12]-span[j])>tol:continue
        q0,q1=scene['ex'][k]['outline'][d::2]
        gap=[actual[0]-q0,q1-actual[1]]
        if min(gap)<-.1 or max(gap)>10 or abs(gap[0]-gap[1])>.3:continue
        options.append((j,k,step['n'],round(a,3)))
        matches[j]=[k,step['n'],round(a,3)]
    return dict(axes=matches,missing=sorted(set(range(3))-set(matches)),options=options)
def front_basis(job):
    """Respect the current part's confirmed view policy before any family default or saved camera."""
    reference=job.get('reference') or {}
    mode=job.get('front_policy','reference')
    require(mode in ('reference','installation'),'未识别的视向依据')
    evidence=job.get('installation') if mode=='installation' and job['family']=='block' else reference
    require(isinstance(evidence,dict) and evidence.get('source') and evidence.get('front'),
            '请核实夹具块实际安装视向' if mode=='installation' else '请核实同类工艺参考图的正视方向')
    return evidence

def production_views(coverage,needs,reference,front,*,interior=(),sections=(),required=()):
    """Count a feature only in a view that exposes all the dimensions and entry-side information it needs."""
    require(front in coverage and front not in set(sections)|{'I'},'正视方向缺少明确投影')
    needs=set(needs)
    require(needs and set(interior)<=needs,'内部结构与本件工序不一致')
    usable={v:set(x)&needs for v,x in coverage.items() if v!='I' and v not in sections}
    outside=set().union(*usable.values())
    for v in sections:
        extra=set(coverage.get(v,()))&set(interior)-outside
        if extra:usable[v]=set(coverage[v])&needs
    selected=fs.essential_views(usable,needs,[front,*required],preferred=reference,sections=sections)
    return [front,*sorted((v for v in selected if v!=front),key=lambda v:reference.index(v)if v in reference else len(reference)),'I']

def preflight(job):
    family=job['family']
    require(family in ('plate','stand','block'),'尚未确认的夹具类型')
    basis=front_basis(job)
    require(job['front']==basis['front'],'正视方向与本件适用的依据不一致')
    require(all(e.get('inside') for e in job.get('sections',[])),'外部结构不需要剖面')
    require(job.get('iso')=='lower-left','需要左下原生轴测图')
    require(job.get('config') and all(q>0 for q in job['span'])and len(job['span'])==3,'核对活动配置及三个实际外形尺寸')
    plate=family=='plate'
    origin=job.get('table_origin','LL') if plate else None
    require(origin in ('LL','center',None) and (not plate or origin),'底板孔表未确定原点')
    viewplan={}
    if 'coverage'in job:
        ref=job.get('reference') or {}
        viewplan['views']=production_views(job['coverage'],job['needs'],ref.get('views',[]),job['front'],
            interior=job.get('interior',[]),sections=[s['view'] for s in job.get('sections',[])],required=job.get('required',[]))
    return dict(**viewplan,paper=job.get('paper',4),mode='table'if plate else 'chain',corner=origin,columns=list(HEADERS) if plate else [],
        finish=surface_plan(family,job['surfaces']),technical=['lower-right','lower-left'],overall=job['span'])
