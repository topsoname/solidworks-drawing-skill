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
    for f in ff:
        p=f['props']
        if f['code'][0]!=4002 or not f['fc'] or p[6]<10 or abs(p[5])<999.9:continue
        total=f['code'][2][5]-f['code'][2][2]
        if not total or f['code'][1]<5*p[6]*total:continue
        bearings[tuple(p[:2])].append(f)
    for a in ph['patterns']:
        if abs(a['normal'][2])>.999:rings[tuple(a['center'][:2])].append(a)
    ordered=sorted(bearings,key=lambda c:(-len(bearings[c]),-len(rings[c])))
    if not ordered:raise ValueError('没有获得主回转轴')
    a=ordered[0]
    b=ordered[1] if len(ordered)>1 else None
    steps=[h['entry'][:2]for h in ph['holes'] if h['kind']=='stepped' and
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
    shoulder=[f for f in ff if f['code'][0]==4005 and f['fc'] and abs(f['props'][5])>999 and dist(f['props'][:2],a)<.001]
    seal=max(shoulder,key=lambda f:f['code'][1])['props'] if shoulder else None
    return dict(a=a,b=b,uv=uv,bounds=bounds,section=endpoints,pairs=pairs,small=tap,side=side,mount=mount,seal=seal,align=[dict(xy=q,faces=[f['j']for f in bearings[q]])for q in ordered])

def arrangement(part,shape):
    """A0 第一角。行高由实体外包、标注净空及侧面数量确定。"""
    sx,sy,sz=part['span']
    mult=max(sx/154, sy/158, sz/179)
    den=next(d for d in (1,1.5,2,2.5,3,4,5,6,8,10,12,15,20) if d>=mult-.0001)
    margin=(1146-2*(sx+sz)/den)/8
    x=26
    cs={}
    for k,dx in zip('RFLB',(sz,sx,sz,sx)):
        x+=margin+dx/den/2;cs[k]=(round(x,1),702.)
        x+=margin+dx/den/2
    cs.update(U=(cs['R'][0],425.),D=(cs['F'][0],425.))
    aux=[(cs[k][0],144.)for k in 'RFL']+[(1080.,184.)]
    return dict(denominator=den,centers=cs,aux=aux,main=(cs['L'][0],425.),cutscale=den,
                oil=(951.,493.),skew=(927.,175.),pad=(1103.,427.),detail=(964.,335.))

def viewxy(vi,pt):
    a=vi.ModelToViewTransform.ArrayData
    return [dot(a[j:9:3],pt)for j in range(3)]
