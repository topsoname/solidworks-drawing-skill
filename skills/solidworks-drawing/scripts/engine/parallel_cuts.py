"""Parallel cutting planes with actual jogs, not an unfolded angular section."""
from math import dist
from projection_intervals import xy
from section_planes import AXES,_interval,_solve,Unclear
from step_sight import _project
from section_linework import _clip

_T=1.e-5


def stations(spec,view,bounds):
    parent=spec.get('parent')
    if not isinstance(parent,str) or parent not in AXES:raise ValueError('阶梯剖母视图有误')
    path=spec.get('cut_path')
    if not isinstance(path,list) or len(path)<4 or len(path)%2:
        raise ValueError('阶梯剖须按实序成对提供各剖切段端点')
    pts=[xy(p) for p in path]
    front=AXES[parent][:2]
    eye=AXES[view][2]
    if abs(eye) not in map(abs,front):raise Unclear('阶梯剖投影方向不符')
    u=0 if abs(front[0])==abs(eye) else 1
    v=1-u
    j=0 if abs(AXES[view][0])==abs(front[v]) else 1
    along=1 if AXES[view][j]==front[v] else -1
    arrow=[0,0]
    arrow[u]=-1 if front[u]==eye else 1
    direction=1 if pts[-1][v]>pts[0][v] else -1
    if 'arrows' in spec:
        arrows=spec['arrows']
        if not isinstance(arrows,list) or len(arrows)!=2:raise ValueError('须指明阶梯剖两端的箭头')
        for a in map(xy,arrows):
            if a[u]*arrow[u]<=_T or abs(a[v])>_T:
                raise Unclear('阶梯剖箭头未朝向同一目标视图')
    raw=[]
    for i,(p,q) in enumerate(zip(pts,pts[1:])):
        if i%2==0:
            if abs(p[u]-q[u])>_T or (q[v]-p[v])*direction<=_T:
                raise Unclear('剖切段须平行且同向，不能算入转折段')
            at=p[u]*(1 if front[u]>0 else -1)
            raw.append(dict(at=at,band=[j,*sorted((p[v]*along,q[v]*along))]))
        elif abs(p[v]-q[v])>_T or abs(p[u]-q[u])<=_T:
            raise Unclear('阶梯剖转折段须垂直并连接两个不同截面')
    raw.sort(key=lambda q:q['band'][1])
    low,high=_interval(bounds,AXES[view][j])
    if raw[0]['band'][1]>low+_T or raw[-1]['band'][2]<high-_T:
        raise Unclear('剖切路径未覆盖零件的投影范围')
    for r in raw:
        if min(high,r['band'][2])-max(low,r['band'][1])<=_T:
            raise Unclear('阶梯剖切段未穿过该件')
    def arm(pt,sign):
        outward=[0,0]
        outward[v]=sign
        return dict(at=list(pt),out=outward,arrow=arrow)
    return raw,dict(parent=parent,marking='full',path=pts,
                    arms=[arm(pts[0],-direction),arm(pts[-1],direction)])


def _joins(regions,band,external):
    i,lo,hi=band
    sides=[[],[]]
    for region in regions:
        for loop in [region['outer'],*region['openings']]:
            for e in loop.get('edges',[]):
                if 'radius' in e:continue
                for side,h in enumerate((lo,hi)):
                    if side not in external and all(abs(e[k][i]-h)<_T for k in ('a','b')):
                        sides[side].append(sorted((e['a'][1-i],e['b'][1-i])))
                        e['join']=True
    return [sorted(z) for z in sides]


def _clear(solid,spec):
    edges,n=_project(solid,spec['parent'])
    if n:raise Unclear('母视图有未解析的曲线，需确认转折净空')
    path=spec['cut_path']
    for p,q in zip(path[1::2],path[2::2]):
        i=0 if abs(p[0]-q[0])<_T else 1
        lo,hi=sorted([p[1-i],q[1-i]])
        for edge in edges:
            for e in _clip(edge,(i,p[i]-.0004,p[i]+.0004)):
                if any(_clip(e,(1-i,lo-.0004,hi+.0004))):
                    raise Unclear('转折段经过模型轮廓、孔口或遮挡边，请调整转折位置')


def solve(solid,view,spec,bounds):
    raw,trace=stations(spec,view,bounds)
    _clear(solid,spec)
    regions=[]
    previous=None
    checks=[]
    shown=spec.get('shown',[])
    pending=set(range(len(shown)))
    for i,r in enumerate(raw):
        j,lo,hi=r['band']
        inner=dict(kind='full',parent=spec['parent'],at=r['at'],_strip=r['band'])
        ids=[x for x in sorted(pending) if lo+_T<shown[x]['xy'][j]<hi-_T]
        pending.difference_update(ids)
        if ids:inner['shown']=[shown[x] for x in ids]
        part=_solve(solid,view,inner,bounds)
        checks.extend(zip(ids,part.get('checks',[])))
        skip={n for n,at_edge in enumerate((i==0,i+1==len(raw))) if at_edge}
        start,stop=_joins(part['regions'],r['band'],skip)
        if i and (not start or len(start)!=len(previous) or
                  any(dist(a,b)>_T for a,b in zip(previous,start))):
            raise Unclear('转折处两侧的截面不同，不能按连续材料表达')
        previous=stop
        r['area_mm2']=part['area_mm2']
        for region in part['regions']:
            region['station']=i
            regions.append(region)
    row=dict(trace=trace,stations=raw,regions=regions,area_mm2=sum(q['area_mm2'] for q in raw),
             status='planned')
    if shown:
        for j in sorted(pending):
            checks.append((j,dict(shown[j],action='review_boundary',material=None,agrees=False)))
        row['checks']=[x for _,x in sorted(checks)]
        row['status']='agrees' if all(p['agrees'] for p in row['checks']) else 'review'
    return row
