"""刀塔箱图纸规划。所有坐标从本次模型、实际视图和纸幅计算，输入不含件号。"""
from collections import defaultdict, Counter
from math import dist, hypot, atan2, radians, degrees, pi, cos, sin, isfinite
from time import perf_counter
import re
from turret_patterns import analyze
from turret_chains import plan as plan_chains
from smart_dimensions import DIA, DEPTH, normalize
from sheet_layout import overlap, bounds

THREAD='<hw-threaddesc>'
PILOT=DIA+'<hw-tapdrldia>'
BORE=DIA+'<hw-diam>'
HOLE_DEPTH=DEPTH+'<hw-depth>'
THREAD_DEPTH=DEPTH+'<hw-threaddepth>'
TAP_DEPTH=DEPTH+'<hw-tapdrldepth>'
CANVAS=(40.,130.,1150.,802.)


def num(x):
    value=float(x)
    if not isfinite(value) or value<=0:raise ValueError('尺寸值非正或未知')
    return ('%.5f'%value).rstrip('0').rstrip('.')


def choose_scale(span, width=1110., height=672.):
    """第一角画法，横向为右视、前视、左视、后视，下排为俯视和仰视。尺寸为纸面毫米。"""
    dx,dy,dz=map(float,span)
    if min(dx,dy,dz)<=0 or not all(map(isfinite,span)):raise ValueError('零件范围无效')
    max_scale=min((width-270)/(2*(dx+dz)),(height-186)/(dy+dz))
    ratio=next((z for z in (1.,1.25,1.5,2.,2.5,3.,4.,5.,6.,8.,10.,15.,20.,25.,40.,50.,100.)
                if 1./z<=max_scale+1e-8),None)
    if ratio is None:raise ValueError('几何超出可用图幅')
    return ratio


def view_plan(span,limits=CANVAS):
    x0,y0,x1,y1=limits
    dx,dy,dz=span
    den=choose_scale(span,x1-x0,y1-y0)
    sx,sy,sz=dx/den,dy/den,dz/den
    gapx=(x1-x0-2*(sx+sz))/4.
    gapy=(y1-y0-sy-sz)/2.
    x=x0
    centers={}
    for k,size in zip('RFLB',(sz,sx,sz,sx)):
        centers[k]=[x+(size+gapx)/2.,y1-(sy+gapy)/2.]
        x+=size+gapx
    for k,base in [('U','F'),('D','B')]:
        centers[k]=[centers[base][0],y0+(gapy+sz)/2.]
    return dict(denominator=den,centers=centers,limits=list(limits))


def _thread(w):
    size=(w.get('FastenerSize')or'').strip()
    if re.fullmatch(r'\d+/\d+',size) and w.get('Type')==37:size='Rc'+size
    if not re.fullmatch(r'(M\d+(?:\.\d+)?(?:[×x]\d+(?:\.\d+)?)?|(?:G|Rc)\d+/\d+)',size):
        raise ValueError('未确认螺纹制式')
    return size


def _precision(value):
    return len(num(value).partition('.')[2])


def hole_items(fam,mouths,faces,even=False):
    """同轴多级孔只生成一个孔标注，次级钻孔沿轴线核对。局部牙深单独关联实际例外。"""
    k=fam['view']
    group=[mouths[k,i] for i in fam['members']]
    r=mouths[k,fam['target']]
    count=fam['count']
    if len(set(fam['members']))!=count:raise ValueError('孔数和成员不符')
    qty=f'{count}-' if count>1 else ''
    flag=' 均布' if even and count>=3 else ''
    w=r.get('wizard')or{}
    if not w:
        seed=next((m for m in group if m.get('wizard')),None)
        if not seed:raise ValueError('缺少孔向导或带实测孔径的加工特征')
        r=seed
        w=r['wizard']
    steps=[t for t in r['layers']if t.get('wizard')]
    if not steps:raise ValueError('无可选内孔边')
    tool=steps[0]
    depth=r.get('thread_depth')
    through=fam.get('bore_through')is True or w.get('EndCondition')==1
    tap_through=fam.get('tap_through')is True or w.get('ThreadEndCondition')==1
    if depth and not tap_through and abs(float(w['ThreadDepth'])-depth)>.0001 and not fam.get('exceptions'):
        raise ValueError('批准牙深与可用向导变量不一致')
    actual=[None,None]
    linked=[None,None]
    def line(i,dynamic,measured):
        linked[i]=dynamic
        actual[i]=measured
    def fmt_d(s):return DEPTH+num(s)
    def diameter(n):return DIA+num(n)
    def blind(w):return diameter(w['HoleDiameter'])+fmt_d(w['HoleDepth'])
    def tap(w):return diameter(w['TapDrillDiameter'])+fmt_d(w['TapDrillDepth'])
    def spec(w):return _thread(w)+fmt_d(w['ThreadDepth'])
    entrance=r['layers'][0]
    exceptions=fam.get('exceptions',[])
    step=fam.get('back_step')
    direct=False
    appendix=''
    if depth:
        typ=_thread(w)
        if tap_through or exceptions:
            line(0,qty+THREAD,qty+typ)
            if exceptions:
                line(1,'底孔'+PILOT+' 通孔','底孔'+diameter(w['TapDrillDiameter'])+' 通孔')
            else:
                linked[0]+=' 攻通'
                actual[0]+=' 攻通'
        else:
            line(0,qty+THREAD+THREAD_DEPTH,qty+spec(w))
            if not through:
                line(1,PILOT+TAP_DEPTH,tap(w))
            elif not tap_through:
                line(1,'底孔'+PILOT+' 通孔','底孔'+diameter(w['TapDrillDiameter'])+' 通孔')
        if entrance['surface']==4003 and not entrance.get('wizard'):
            cone=faces[entrance['face']]
            angle=round(abs(degrees(cone['props'][7]/1000))*2,3)
            if not 0<angle<180:raise ValueError('锪角超限')
            text='<HOLE-SINK>'+diameter(entrance['diameter'])+'×'+num(angle)+'°'
            if linked[1]:
                line(0,linked[0]+'　'+linked[1],actual[0]+'　'+actual[1])
            line(1,text,text)
    else:
        d=w.get('HoleDiameter')or w.get('Diameter')
        if not d or abs(tool['diameter']-d)>.0001:raise ValueError('孔径与实体不符')
        h=w.get('HoleDepth')or w.get('Depth')
        if not h and not through:raise ValueError('盲孔深度不明')
        if through:
            exit_plane=faces.get(tool.get('exit'))
            if exit_plane and w.get('Type')==0 and tool.get('wall') and tool['wall']<h-.001:
                norm=exit_plane.get('props',[])[:3]
                axis=max(range(3),key=lambda i:abs(norm[i]))if len(norm)==3 else None
                cavity=axis is not None and abs(norm[axis])>.99999 and min(f['code'][2][axis] for f in faces.values())+.01<exit_plane['code'][2][axis]<max(f['code'][2][axis+3] for f in faces.values())-.01
            else:cavity=False
            appendix=' 通内腔' if cavity else ' 通孔'
            line(0,qty+BORE+appendix,qty+diameter(d)+appendix)
        else:
            line(0,qty+BORE+HOLE_DEPTH,qty+diameter(d)+fmt_d(h))
            appendix=fmt_d(h)
        direct=through or tool['sweep']<359.99 or w.get('type')=='Hole'
    if step:
        if not through:raise ValueError('背面沉孔未证实贯通')
        t='背面沉孔 '+diameter(step['diameter'])+fmt_d(step['depth'])
        line(1,t,t)
    if len(steps)>2 or (step and len(steps)>1):raise ValueError('多级孔需区分额外工序')
    if len(steps)==2:
        extra=steps[1]
        inner=extra['wizard']
        if inner.get('ThreadDepth'):
            if depth and actual[1]:line(0,linked[0]+'　'+linked[1],actual[0]+'　'+actual[1])
            if extra.get('tap_through') and extra.get('wall'):
                end=_thread(inner)+' 攻通　'+diameter(inner['TapDrillDiameter'])+fmt_d(extra['wall'])
            elif extra.get('bore_through'):
                end=spec(inner)+'　'+diameter(inner['TapDrillDiameter'])+' 通孔'
            else:end=spec(inner)+'　'+tap(inner)
            line(1,end,end)
        else:
            if r.get('outer'):
                outer,=r['outer']
                term='　底部 '+spec(w)
                line(0,qty+BORE+HOLE_DEPTH+term,qty+diameter(outer['diameter'])+fmt_d(outer['wizard']['Depth'])+term)
                line(1,blind(inner),blind(inner))
            elif depth and (entrance['surface']==4003 or inner['HoleDiameter']<w['TapDrillDiameter'] and w['TapDrillDepth']>w['ThreadDepth']+10):
                line(0,qty+spec(w),qty+spec(w))
                line(1,BORE+HOLE_DEPTH,blind(inner))
                tool=extra
            else:
                if depth and actual[1]:
                    line(0,linked[0]+'　'+linked[1],actual[0]+'　'+actual[1])
                line(1,blind(inner),blind(inner))
    elif r.get('outer'):
        raise ValueError('未解析全部同轴层')
    if flag:
        actual[0]+=flag
        linked[0]+=flag
        appendix+=flag
    source=r['edge']
    def item(t,a,b,kind):
        raw=[p for p in a if p]
        return dict(view=k,name=None,src=source,edge=t['edge'],kind=kind,value=t['diameter'],
                    rows=raw,expected=normalize(''.join(raw)),members=fam['members'],center=t['center'],
                    precision=_precision(t['diameter']),prefix=qty+DIA,suffix=appendix,below=a[1] or '',
                    template=(b[0],b[1])if b[1]else ('',b[0]),feature=t['feature'],count=count)
    out=[item(tool,actual,linked,'diameter'if direct else 'hole')]
    for e in exceptions:
        other=mouths[k,e['edge']]
        if abs(other['wizard']['ThreadDepth']-e['thread_depth'])>.0001:raise ValueError('局部牙深不匹配')
        if len(exceptions)==len(group):raise ValueError('本组各孔都未攻通，需按牙深分类')
        suffix='，其余攻通' if len(exceptions)==1 else ''
        source=other['edge']
        out.append(item(next(l for l in other['layers'] if l.get('wizard')),
                        ['此孔牙深'+num(e['thread_depth'])+suffix,None],
                        ['此孔牙深<hw-threaddepth>'+suffix,None],'hole'))
    return out


def circle_place(p,scale,rect):
    """把引线放在真实可见弧段的孔间空隙，不能越过部分圆弧的端点。"""
    angles=sorted(float(a)%360 for a in p['angles'])
    arc=p.get('arc')
    if arc:
        start,stop=arc
        sub=sorted((a-start)%360 for a in angles)
        if sub and sub[-1]>359.999:sub=sorted([0 if v>359.999 else v for v in sub])
        pairs=[(start+a,start+b)for a,b in zip(sub,sub[1:]) if b<=(stop-start)%360+.001]
    else:pairs=list(zip(angles,angles[1:]+[angles[0]+360]))
    if not pairs:raise ValueError('没有可用分布弧')
    c,d=p['center']
    radius=p['diameter']*scale*.5
    possible=[]
    for a,b in pairs:
        u=radians((a+b)*.5)
        cx,cy=cos(u),sin(u)
        x=c+(radius+17)*cx+(7 if cx>=0 else -7)
        y=d+(radius+17)*cy+2
        if not(rect[0]+10<x<rect[2]-10 and rect[1]+6<y<rect[3]-6):continue
        possible.append((b-a+min(abs(cx),abs(cy))*22,(x,y)))
    if not possible:raise ValueError('分布圆尺寸位置超出图幅')
    return max(possible)[1]


def arrange(items,views,geo,chains,limits=CANVAS):
    """同视图共用外部文字列。候选沿轮廓分配，避让已占尺寸层与相邻视图。"""
    blocked=[]
    for c in chains:
        x,y=c['xy']
        w,h=(6,2.7)if c['axis']=='h'else (2.7,6)
        blocked.append((x-w,y-h,x+w,y+h))
    outlines={k:v['outline']for k,v in views.items()if k in geo and 'outline'in v}
    for t in sorted(items,key=lambda t:(-len(''.join(t['rows'])),str(t['view']),t['center'][1])):
        k=t['view'];x,y=t['center']
        s=views[k]['scale']
        radius=t['value']*s/2
        l,b,r,u=outlines[k]
        margin=min(17.,max(0.,min((r-l),(u-b))*.065))
        l+=margin;b+=margin;r-=margin;u-=margin
        w=4+max(sum(2.05 if ord(c)<128 else 3.55 for c in re.sub(r'<[^>]*>','〇',row)) for row in t['rows'])
        top=5.;bottom=6.0 if len(t['rows'])>1 else 3.
        choices=[]
        for side in (-1,1):
            base=(r if side>0 else l)+side*(w/2+5.)
            for xx in [base,base+side*12,x+side*(radius+w/2+10),x+side*(radius+w/2+26)]:
                elbow=xx-side*(w/2+1)
                if (elbow-x)*side<.4:continue
                for shift in (7,-7,16,-16,27,-27,38,-38,52,-52,67,-67,82,-82):
                    yy=y+shift
                    box=(xx-w/2,yy-bottom,xx+w/2,yy+top)
                    if box[0]<limits[0]or box[2]>limits[2]or box[1]<limits[1]or box[3]>limits[3]:continue
                    if any(overlap(box,r0)for key,r0 in outlines.items()if key!=k and overlap(r0,(l,b,r,u))is False):continue
                    cost=hypot(yy-y,elbow-x)+sum(220 for f in blocked if overlap(f,box))
                    if overlap((l,b,r,u),box):cost+=44.
                    choices.append((cost,xx,yy,box))
        if choices:
            _,xx,yy,box=min(choices)
            t['xy']=[round(xx,3),round(yy,3)]
            blocked.append(box)
        else:t['xy']=None


def plan(geo,adj,faces,wizards,views,*,bores=None,approved_depths=None,annotations=None,
         supports=None,groups=None,requirements=None,datums=None,limits=CANVAS,sections=None,physical_inventory=False):
    start=perf_counter()
    scales={k:views[k]['scale']for k in geo}
    if sections is None:sections=[k for k in geo if views[k].get('type')==2]
    ff=faces if isinstance(faces,dict)else {r['j']:r for r in faces}
    reco=analyze(geo,adj,faces,wizards,scales,sections=sections,bores=bores,approved_depths=approved_depths)
    mouths={(r['view'],r['edge']):r for r in reco['mouths']}
    errors=[]
    dispatch=[]
    pcs=[]
    uniform=set()
    for p in (() if physical_inventory else reco['patterns']):
        try:
            xy=circle_place(p,scales[p['view']],limits)
            pcs.append(dict(p,xy=xy))
            if p['even'] and len(p['families'])==1:uniform.add((p['view'],p['target']))
        except ValueError as e:errors.append([p['view'],p['target'],str(e)])
    for fam in (() if physical_inventory else reco['families']):
        try:
            result=hole_items(fam,mouths,ff,(fam['view'],fam['pattern'])in uniform)
            for item in result:
                g=geo[item['view']][item['edge']]
                if g[1]!='c' or abs(item['value']-g[4])>.00015 or dist(g[2:4],item['center'])>.0002:
                    raise ValueError('实际孔口发生变化')
            dispatch.extend(result)
        except (ValueError,KeyError,TypeError)as e:errors.append([fam['view'],fam['target'],str(e)])
    chains=plan_chains(geo,adj,faces,views,reco,datums=datums,bounds=limits)
    arrange(dispatch,views,geo,chains,limits)
    for t in dispatch:
        if not t['xy']:errors.append([t['view'],t['edge'],'孔尺寸未找到留白'])
    from turret_surfaces import analyze_surfaces
    sf=analyze_surfaces(geo,adj,faces,views,annotations or {k:[]for k in geo},supports or {},
                        groups=groups,requirements=requirements,wizards=wizards)
    return dict(holes=[t for t in dispatch if t['xy']],circles=pcs,chains=chains,centers=reco['centerlines'],
                finishes=sf['finishes'],rebindings=sf.get('rebindings',[]),machined=sf['machined'],
                review=errors,statistics=dict(mouths=len(mouths),groups=len(reco['families']),
                patterns=len(pcs),dimensions=len(chains),seconds=round(perf_counter()-start,4)))
