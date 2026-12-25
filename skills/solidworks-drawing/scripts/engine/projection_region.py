"""Find demonstrably different study solids inside a specified region.

Each observed patch is swept back parallel to its viewing direction.
The region is the intersection of those sweeps, in model coordinates.
Differences in material outside it are never credited as different local
constructions. Equal volume alone does not identify the same shape.
"""
from itertools import combinations
from math import dist,fsum
from axial_verify import _common
from projection_frame import AXES
from projection_intervals import xy
from view_envelope import _extrude,discrepancy,prepare,projection


def _clip(parts,tool):
    out=[]
    total=fsum(_common(s,tool,patches=out) for s in parts)
    return out,total


def _tools(areas,box,eps):
    if not isinstance(areas,dict) or not areas or set(areas)-AXES.keys():
        raise ValueError('给出一个或多个基本投影方向的局部范围')
    tools=[]
    for v,points in areas.items():
        if not isinstance(points,(list,tuple)) or not 3<=len(points)<=48:
            raise ValueError('以三至四十八个有序角点给出局部轮廓')
        loop=list(map(xy,points))
        if loop[0]==loop[-1]:loop.pop()
        if len(loop)<3 or any(dist(a,b)<=2*eps for a,b in combinations(loop,2)):
            raise ValueError('局部轮廓应无重复点或过短边')
        tools.append(_extrude(v,loop,box))
    # A region missing all candidate material is possible. A region whose
    # sweeps do not intersect is a registration problem, not a local void.
    parts=tools[:1]
    for tool in tools[1:]:
        parts,_=_clip(parts,tool)
        if not parts:raise ValueError('指定局部范围在三维中没有共同区域')
    return tools


def _lines(strokes):
    return {k:[(p['a'],p['b'])for p in strokes if p['visible']==(k=='visible')]
            for k in ('visible','hidden')}


def _compare(a,b,eps):
    common=fsum(_common(x,y) for x in a[0] for y in b[0])
    delta=a[1]+b[1]-2*common
    # BRep kernel noise must not become a new local variant.
    tol=max(8*eps**3,1.e-8*max(1.,a[1],b[1]))
    if delta< -tol or common>min(a[1],b[1])+tol:raise ValueError('局部相交体积须复核')
    return 0. if delta<=tol else delta


def select(request,given,models,eps=.001):
    if not isinstance(request,dict) or set(request)!={'areas','direction','count'}:
        raise ValueError('指定变化范围、待补视向及要求的不同构形数')
    view=request['direction']
    n=request['count']
    if (not isinstance(view,str) or view not in AXES or view in given or
            type(n)!=int or not 2<=n<=8):
        raise ValueError('选择未给出的基本方向和二至八种不同构形')
    rows,box=prepare(given,eps)
    tools=_tools(request['areas'],box,eps)
    if set(request['areas'])-rows.keys():raise ValueError('仅在已给出的图上指定局部范围')
    data={};held=[]
    if len(models)>16:raise ValueError('请先增加投影条件，局部比对一次最多十六种实体')
    for i,m in enumerate(models,1):
        if m.get('discrepancy_mm')!=0:continue
        try:
            visible=projection(m['body'],view)
            if not visible:raise ValueError('空投影')
            parts=[m['shape']]
            for tool in tools:parts,size=_clip(parts,tool)
            data[i]=(parts,size,visible)
        except (ValueError,RuntimeError) as exc:
            held.append(dict(candidate=i,reason=str(exc)))
    pairs=[];links=set()
    for i,j in combinations(data,2):
        a,b=data[i],data[j]
        try:delta=_compare(a,b,eps)
        except (ValueError,RuntimeError) as exc:
            held.append(dict(pair=[i,j],reason=str(exc)))
            continue
        different=bool(discrepancy(_lines(a[2]),b[2],eps)['length'])
        pairs.append(dict(pair=[i,j],material_difference_mm3=delta,distinct_projection=different))
        if delta and different:links.add((i,j))
    # Prefer regular legible examples, never use volume to break a tie.
    def cost(group):
        edges=[p for i in group for p in data[i][2]]
        return sum(not p['visible']for p in edges),len(edges),group
    good=[g for g in combinations(data,n) if all(p in links for p in combinations(g,2))]
    chosen=min(good,key=cost) if good else ()
    return dict(state='witnessed' if chosen else 'review',complete=False,
                direction=view,selected=list(chosen),groups=len(good),review=held,
                local_mm3={str(i):d[1] for i,d in data.items()},pairs=pairs)


def sheet(result,job,models):
    if not result['selected']:return
    from projection_sets import _pair,_sheet
    _,box=prepare(job['given'],job.get('epsilon',.001))
    span=max(b-a for a,b in box)
    directions={**job['given'],result['direction']:None}
    parts=[models[i-1]['shape']for i in result['selected']]
    images,contrast=_pair(parts,min(1.e3,50/span))
    result['contrast']=contrast
    rows=[(f'方案 {i}',directions,[part],span,dict(registered_inset=image,contrast=contrast))
          for i,part,image in zip(result['selected'],parts,images)]
    return _sheet(rows,job['method'],heading='局部构形与投影')
