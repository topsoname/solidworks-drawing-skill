"""Reconstruct a single unbranched straight-segment centre path from complete views.

Search only stations given by the drawing or independent measurements.
Coincident projections cover the same ink bit. A crossing in one view does
not imply a junction. No tube radius, elbow allowance or cutting length is
inferred. Coordinates in mm, X right, Y rear, Z up.
"""
from collections import defaultdict
from itertools import product
from math import dist,fsum,prod
from projection_frame import AXES
from projection_intervals import xy,number
from section_scope import vector

_BUDGET=200000
_CAP=40


def _camera(p,k):
    return tuple(p[abs(n)-1]*(1 if n>0 else -1) for n in AXES[k][:2])


def _points(items):
    if not isinstance(items,list) or len(items)>64:raise ValueError('应为有限的三维点清单')
    return list(map(vector,items))


def _survey(job):
    raw=job.get('given')
    if not isinstance(raw,dict) or not 2<=len(raw)<=6 or set(raw)-AXES.keys():
        raise ValueError('给出同一坐标系的至少两个完整基本投影')
    coord=[set() for i in range(3)]
    sloped=False
    for k,rows in raw.items():
        if not isinstance(rows,list) or not 1<=len(rows)<=128:
            raise ValueError('仅列中心路径实有的线段，排除辅助框线')
        for edge in rows:
            if not isinstance(edge,(tuple,list)) or len(edge)!=2:raise ValueError('投影段应有两端')
            a,b=map(xy,edge)
            if a==b:raise ValueError('排除零长投影')
            if a[0]!=b[0] and a[1]!=b[1]:sloped=True
            for p in (a,b):
                for x,f in zip(p,AXES[k]):coord[abs(f)-1].add(x if f>0 else -x)
    if not all(coord):raise ValueError('投影方向不足')
    if sloped and len({abs(AXES[k][2])for k in raw})<3:
        raise ValueError('斜管须给出三个不同轴向的完整投影')
    ends=_points(job.get('ends',[]))
    closed=job.get('closed',False)
    if type(closed)!=bool or len(ends)>2 or (closed and ends):
        raise ValueError('闭合回路不指定端点，开管最多给两个实际端点')
    via=set(_points(job.get('via',[])))
    avoid=set(_points(job.get('avoid',[])))
    if len(set(ends))!=len(ends) or (via|set(ends))&avoid:raise ValueError('端点或经过位置相互冲突')
    extra=job.get('stations',{})
    if not isinstance(extra,dict) or set(extra)-set('XYZ'):
        raise ValueError('补充位置用 X、Y、Z 实坐标')
    for axis,values in extra.items():
        if not isinstance(values,list):raise ValueError('补充位置以清单给出')
        coord['XYZ'.index(axis)].update(map(number,values))
    # Inspection probes can lie inside a straight segment. They do not
    # introduce new bend stations by themselves.
    for p in ends:
        for x,c in zip(p,coord):c.add(x)
    if prod(map(len,coord))>4096 or max(map(len,coord))>64:
        raise ValueError('站位过多，请按独立的连续路径分别核对')
    levels=[sorted(c) for c in coord]
    if any(b-a<1.e-6 for c in levels for a,b in zip(c,c[1:])):
        raise ValueError('位置太接近，先核实录入精度，不能自动合并')
    return levels,ends,via,avoid,closed,sloped


def _ink(raw,levels):
    from pipe_slopes import grids,lattice
    projections=grids(levels,raw)
    points=defaultdict(set)
    ids={}
    for k,seq in raw.items():
        for edge in seq:
            a,b=sorted(map(xy,edge))
            pts=lattice(a,b,projections[k])
            points[k].update(pts)
            for pair in zip(pts,pts[1:]):ids.setdefault((k,*pair),len(ids))
    return points,ids


def _on(p,q,v,i):
    return p[i]<=v[i]<=q[i] and all(v[j]==p[j] for j in range(3) if j!=i)


def _graph(levels,ink,ids,avoid,via):
    graph=defaultdict(dict)
    shifts=[dict(zip(c,c[1:])) for c in levels]
    covered=0
    for p in product(*levels):
        if p in avoid or any(_camera(p,k) not in dots for k,dots in ink.items()):continue
        for i,c in enumerate(shifts):
            if p[i] not in c:continue
            q=tuple(c[t] if j==i else t for j,t in enumerate(p))
            if any(_on(p,q,v,i) for v in avoid):continue
            seen=0
            for k in ink:
                a,b=sorted((_camera(p,k),_camera(q,k)))
                if a==b:continue
                tag=(k,a,b)
                if tag not in ids:break
                seen|=1<<ids[tag]
            else:
                for j,v in enumerate(via):
                    if _on(p,q,v,i):seen|=1<<(len(ids)+j)
                graph[p][q]=graph[q][p]=seen
                covered|=seen
    return graph,covered


def _search(graph,need,ends,closed,sloped=False):
    from functools import lru_cache
    from pipe_slopes import collision
    crosses=lru_cache(maxsize=16000)(collision)
    def blocked(a,b):
        return sloped and any(crosses(a,b,u,v) for u,v in zip(road,road[1:]))
    found={}
    road=[]
    used=set()
    steps=0
    if len(graph)>320:return found,False,steps
    if not set(ends)<=graph.keys():return found,True,steps
    def walk(p,seen):
        nonlocal steps
        if steps>=_BUDGET or len(found)>=_CAP:return False
        steps+=1
        road.append(p)
        used.add(p)
        start=road[0]
        close=graph[p].get(start,0) if closed and len(road)>=3 else 0
        if close and blocked(p,start):close=0
        eligible=(close if closed else (len(ends)<2 or p==ends[1]))
        if eligible and (seen|close)==need:
            path=tuple(road+[start] if closed else road)
            key=frozenset(tuple(sorted(pair)) for pair in zip(path,path[1:]))
            found.setdefault(key,path)
        # Extra segments may be entirely masked by other runs. Never
        # stop at the shortest covering walk unless the exit is fixed.
        if len(ends)<2 or p!=ends[1]:
            for q,bits in graph[p].items():
                if q in used or (closed and q<start) or blocked(p,q):continue
                if not walk(q,seen|bits):return False
        road.pop()
        used.remove(p)
        return True
    for p in (ends[:1] or sorted(graph)):
        if not walk(p,0):return found,False,steps
    return found,True,steps


def _corners(path):
    from pipe_slopes import on
    out=[path[0]]
    for a,b,c in zip(path,path[1:],path[2:]):
        if not on(a,c,b):out.append(b)
    return out+[path[-1]]


def _focus(options):
    """Prefer a long unambiguous straight span which splits many candidates."""
    groups=defaultdict(list)
    for i,edges in enumerate(options,1):
        for edge in edges:groups[edge].append(i)
    n=len(options)
    choices=[(a,b) for (a,b),g in groups.items() if len(g)<n]
    if not choices:return
    a,b=min(choices,key=lambda e:(abs(n-2*len(groups[e])),-dist(*e),e))
    ids=groups[a,b]
    return dict(span=[a,b],midpoint=[(x+y)/2 for x,y in zip(a,b)],present=ids,
                absent=[k for k in range(1,n+1) if k not in ids])


def evaluate(job):
    if (not isinstance(job,dict) or job.get('kind')!='pipe_route'
            or set(job)-{'kind','id','given','ends','via','avoid','stations','closed','scale','eye','style'}):
        raise ValueError('核实管线路径依据')
    if number(job.get('scale',1.))<=0:raise ValueError('练习比例应大于零')
    style=job.get('style','isometric')
    if style not in ('isometric','cabinet') or (style=='cabinet' and 'eye'in job):
        raise ValueError('斜二轴测固定 Y 向左上缩半，正等轴测可给 eye')
    levels,ends,via,avoid,closed,sloped=_survey(job)
    raw=job['given']
    ink,ids=_ink(raw,levels)
    via=sorted(via)
    if sloped:
        from pipe_slopes import graph as inclined
        graph,covered=inclined(levels,ink,ids,avoid,via,_camera)
    else:
        graph,covered=_graph(levels,ink,ids,avoid,via)
    need=(1<<(len(ids)+len(via)))-1
    out=dict(scope='registered_stations',stations=dict(zip('XYZ',levels)),closed=closed,
             issues=[],candidates=[],complete=True,states=0)
    if 'eye' in job:
        from isometric_study import _eye
        out['eye']=list(_eye(job['eye']))
    out.update(style=style,sloped=sloped)
    if graph is None:
        out.update(issues=['search_limit'],complete=False)
        return out
    if covered!=need:
        out['unsupported']=[dict(view=k,edge=[p,q]) for (k,p,q),i in ids.items()
                            if not (covered>>i)&1]
        if out['unsupported']:out['issues'].append('unmatched_projection')
        out['unreachable']=[v for j,v in enumerate(via) if not (covered>>(len(ids)+j))&1]
        if out['unreachable']:out['issues'].append('unreachable_point')
        return out
    options,done,steps=_search(graph,need,ends,closed,sloped)
    out.update(complete=done,states=steps)
    for i,(edges,route) in enumerate(options.items(),1):
        corners=_corners(route)
        # Reproject independently from the simplified corners. Union
        # checks also catch omitted coincident runs and wrong signs.
        for k in raw:
            drawn=[[_camera(a,k),_camera(b,k)] for a,b in zip(corners,corners[1:])
                   if _camera(a,k)!=_camera(b,k)]
            if _ink({k:drawn},levels)[1].keys()!={key for key in ids if key[0]==k}:
                raise ValueError('折点重新投影与输入不符')
        out['candidates'].append(dict(index=i,path=corners,
                                      centerline_mm=fsum(dist(a,b) for a,b in edges)))
    if not done:out['issues'].append('search_limit')
    elif not options:out['issues'].append('no_simple_path_on_grid')
    if len(options)>1:
        out['issues'].append('different_routes')
        out['inspect']=_focus(options)
    if done and options and sloped:
        from pipe_sheet import set_camera
        set_camera(job,out)
    return out
