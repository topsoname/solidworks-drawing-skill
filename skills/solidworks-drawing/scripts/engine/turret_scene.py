"""从当前零件的成品孔口、回转结构、装配方向计算投影与剖切位置。单位 mm。"""
from math import hypot,atan2,dist
from collections import Counter,defaultdict
from turret_reproject import dot,unit,dif
from turret_physical_bores import build_holes

def raw(scan):
    return {k:getattr(scan,k) for k in ('faces','wizards','features','bores','config','span')} if not isinstance(scan,dict) else scan

def profile(scan,physical=None):
    part=raw(scan)
    ph=physical or build_holes(part)
    ff=part['faces']
    bearings=defaultdict(list)
    rings=defaultdict(list)
    # The axis guides the section only. Functional datums still require the
    # fixture and mating surfaces. A coloured boss must not displace a bore.
    segments={s['face']:s for s in ph.get('segments',())}
    for f in ff:
        p=f.get('props') or ()
        if (f['code'][0]!=4002 or not f.get('rev') or len(p)<7 or p[6]<=0
                or f.get('shop_stock') or not hypot(*p[3:6])):
            continue
        n=unit(p[3:6])
        if hypot(n[0],n[1])>1.e-6:continue
        seg=segments.get(f['j'],{})
        if seg.get('role') in ('fillet','external','drill'):continue
        # Permit an interrupted bearing wall but not an open saddle or a
        # quarter round. Total axial height alone does not prove an inner bore.
        total=f['code'][2][5]-f['code'][2][2]
        if not total or f['code'][1]<5*p[6]*total:continue
        key=tuple(p[:2])
        bearings[key].append(f)
    for pat in ph['patterns']:
        if abs(pat['normal'][2])>.999:
            rings[tuple(pat['center'][:2])].append(pat)
    def rank(c):
        coaxial=sum(len(v) for xy,v in rings.items() if dist(c,xy)<.001)
        radii={f['props'][6] for f in bearings[c]}
        return (-coaxial,-max(radii),-len(radii),-sum(f['code'][1] for f in bearings[c]),c)
    ordered=sorted(bearings,key=rank)
    if not ordered:raise ValueError('没有获得主回转轴')
    a=ordered[0]
    b=ordered[1] if len(ordered)>1 else None
    steps=[h['entry'][:2]for h in ph['holes'] if h['kind']=='stepped' and h.get('entry') and
           abs(h['normal'][2])>.99999 and dist(h['entry'][:2],a)>.01]
    # 优先切透需要分层量取的偏置阶梯孔，否则穿过两个功能轴。
    target=max(steps,key=lambda pt:dist(pt,a)) if steps else b
    uv=unit(dif(target,a)) if target else (0,1)

    def allbounds(j):
        return min(f['code'][2][j] for f in ff),max(f['code'][2][j+3] for f in ff)
    bounds=[allbounds(j)for j in range(3)]
    corners=[(x,y) for x in bounds[0] for y in bounds[1]]
    limits=[dot(dif(pt,a),uv) for pt in corners]
    endpoints=[tuple(s+q*t for s,q in zip(a,uv)) for t in (min(limits)-10,max(limits)+10)]
    cn=Counter(tuple(round(t,5)for t in h['normal']) for h in ph['holes'])
    oblique=sorted((v for v in cn if max(map(abs,v))<.999 and abs(v[2])<.0001),key=lambda v:-cn[v])
    pairs=[];small=[]
    for v in oblique:
        if any(abs(dot(v,o))>.9999 for o in pairs):continue
        if cn[v]+cn[tuple(-x for x in v)]>=2:pairs.append(v)
        else:small.append(v)
    tap=[h for h in ph['holes'] if tuple(round(t,5)for t in h['normal']) in small]
    side=[r for r in ph['patterns'] if abs(r['normal'][0])>.9999]
    mount=next(iter(ph['mounts']),None)
    shoulder=[f for f in ff if f['code'][0]==4005 and f.get('fc') and abs(f['props'][5])>999 and dist(f['props'][:2],a)<.001]
    seal=max(shoulder,key=lambda f:f['code'][1])['props'] if shoulder else None
    return dict(a=a,b=b,uv=uv,bounds=bounds,section=endpoints,pairs=pairs,small=tap,side=side,mount=mount,seal=seal,align=[dict(xy=q,faces=[f['j']for f in bearings[q]])for q in ordered])

def arrangement(part,shape):
    """A0 第一角。行高由实体外包、标注净空及侧面数量确定。"""
    sx,sy,sz=part['span']
    mult=max(sx/154, sy/158, sz/179)
    from drawing_scale import reduction
    den=reduction(mult,20.)
    from turret_projection import centered
    # Align the six base views first. Fit oblique projections, sections and
    # detail views into the remaining cells, clearing the bottom right title.
    row={k:(26.+(i+.5)*286.5,425.) for i,k in enumerate('RFLB')}
    cs=centered(row,144.,694.)
    aux=[(cs[k][0],144.) for k in 'RL']+[(cs['R'][0],694.),(cs['B'][0],225.)]
    return dict(denominator=den,centers=cs,aux=aux,main=(cs['L'][0],694.),cutscale=den,
                oil=(953.,759.),skew=(1104.,759.),pad=(953.,620.),detail=(1104.,620.))

def viewxy(vi,pt):
    a=vi.ModelToViewTransform.ArrayData
    return [dot(a[j:9:3],pt)for j in range(3)]
