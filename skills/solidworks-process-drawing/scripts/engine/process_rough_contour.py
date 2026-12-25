"""Trace the actual turned profile of a single rough-stage body.

Use every measured ring, its two supporting faces and mass properties. A
solid end stops on the axis. That axis is never exposed as another model edge.
"""
from math import dist, fsum, hypot, isclose, pi, sqrt

from process_chain import require
from process_facets import _faces
from process_meridian import _connected, _rings, _wall


def _length(e):
    if e.center:
        return float(e.b[0]-e.a[0])*pi/2
    return dist(e.a,e.b)


def _radius(e,x):
    if not e.center:
        lo,r=map(float,e.a)
        hi,s=map(float,e.b)
        return r+(s-r)*(x-lo)/(hi-lo)
    c,m=map(float,e.center)
    a=float(e.b[0]-e.a[0])
    return m+_sign(e)*sqrt(max(0.,a*a-(x-c)**2))


def _sign(e):
    return 1 if max(e.a[1],e.b[1])>e.center[1] else -1


def _turn(e):
    if e.center:
        return float(e.center[0]), _sign(e)*float(e.b[0]-e.a[0])
    return None, float((e.b[1]-e.a[1])/(e.b[0]-e.a[0]))


def _extremum(a,b):
    """Abscissa at which the tangent slopes of two walls coincide."""
    u,s=_turn(a)
    v,t=_turn(b)
    if u is None and v is None:
        return None
    if u is None:
        return v-t*s/hypot(1.,s)
    if v is None:
        return u-s*t/hypot(1.,t)
    if s!=t:
        return (u*t-v*s)/(t-s)
    return None


def signed_separation(inner,outer):
    """Exact candidates for radial wall thickness, including curved intervals."""
    points=[]
    for inside in inner:
        for outside in outer:
            start=float(max(inside.a[0],outside.a[0]))
            end=float(min(inside.b[0],outside.b[0]))
            if start>end:
                continue
            candidates=[start,end]
            x=_extremum(inside,outside)
            if x is not None and start<x<end:
                candidates.append(x)
            points.extend((_radius(outside,x)-_radius(inside,x),x) for x in candidates)
    require(points,'两个轮廓没有重合的轴向区间')
    return min(points)


def minimum_wall(inner,outer):
    value,at=signed_separation(inner,outer)
    require(value>.00001,'内外加工面相交或壁厚为零')
    return dict(thickness=round(value,6),station=round(at,6))


def _order(edges,sides,joints):
    starts,stops={},{}
    for key,e in edges.items():
        a,b=(e.a,e.b) if sides[key] in ('outer',-1) else (e.b,e.a)
        require(a not in starts and b not in stops,'截面分叉或材料方向不一致')
        starts[a]=stops[b]=key
    for point in starts.keys() & stops.keys():
        h,k=stops[point],starts[point]
        require(point[1]>0 and point in joints,'轴线上存在零厚度实体或缺少真实圆边')
        _connected((h,k),joints,point)
        for edge,other in ((edges[h],edges[k]),(edges[k],edges[h])):
            if not edge.center:
                continue
            plane=other.a[0]==other.b[0] and point[1]==edge.center[1]
            cylinder=other.a[1]==other.b[1] and point[0]==edge.center[0]
            require(plane or cylinder,'圆角两端需分别与相邻圆柱和台阶真实相切')
    begin,finish=starts.keys()-stops.keys(),stops.keys()-starts.keys()
    path=[]
    if begin:
        require(len(begin)==len(finish)==1,'实体截面存在开口')
        a,b=next(iter(begin)),next(iter(finish))
        require(a[1]==b[1]==0 and a[0]<b[0],'实体截面在轴线上的区间不成立')
        current=a
    else:
        require(not finish,'截面未闭合')
        current=min(starts)
    visited=set()
    while current in starts and current not in visited:
        visited.add(current)
        key=starts[current]
        path.append(key)
        e=edges[key]
        current=e.b if current==e.a else e.a
    require(len(edges)==len(path) and current==(b if begin else min(starts)),
            '截面存在独立回路或断口')
    return path,bool(begin)


def _segments(path,sides,edges,faces):
    """Between real planes report both the straight interval and the full station span."""
    real_planes=[i for i,key in enumerate(path) if sides[key] in (1,-1)]
    require(len(real_planes)>=2,'两端需有真实测量平面')
    index=real_planes[0]
    sequence=path[index:]+path[:index]
    output=[]
    planes=[i for i,key in enumerate(sequence) if sides[key] in (1,-1)]
    for i,j in zip(planes,planes[1:]+[len(sequence)]):
        block=sequence[i+1:j]
        if not block:
            continue
        side=sides[block[0]]
        require(all(sides[key]==side for key in block),'同一区间内外壁混淆')
        ends=[edges[sequence[i]].a[0],edges[sequence[j%len(sequence)]].a[0]]
        low,high=sorted(map(float,ends))
        cylinders=[edges[key] for key in block if faces[key]['code'][0]==4002]
        record=dict(side=side,ends=[low,high],span=round(high-low,6),
                    members=[faces[key]['j'] for key in block],
                    planes=[faces[sequence[s%len(sequence)]]['j'] for s in (i,j)])
        if len(cylinders)==1:
            cyl=cylinders[0]
            record.update(diameter=float(cyl.a[1]*2),wall_face=faces[cyl.face]['j'],
                          straight=[float(cyl.a[0]),float(cyl.b[0])],
                          straight_length=float(cyl.b[0]-cyl.a[0]))
        else:
            record['transition']=True
        output.append(record)
    return output


def trace(report):
    """For complete native ring evidence only. No process dimensions are invented."""
    require(report.get('solid_count')==1 and type(report['solid_count']) is int,'需一个回转实体')
    raw=report.get('faces')
    require(isinstance(raw,list) and all(isinstance(f,dict) for f in raw) and
            isinstance(report.get('section_rings'),dict),'缺少完整的实面或整圆边记录')
    require(all(type(f.get('j')) is int and f['j']>=0 for f in raw),'实面无扫描编号')
    index=_faces(raw)
    faces={index[f['j']]:f for f in raw}
    rings=report['section_rings']
    axis,origin,joints,limits=_rings(rings,faces,end_disks=True)
    sides,edges={},{}
    for key,points in limits.items():
        sides[key],edges[key]=_wall(key,faces[key],points,axis,origin)
    order,has_axis=_order(edges,sides,joints)
    walls={name:sorted((e for key,e in edges.items() if sides[key]==name),key=lambda e:e.a)
           for name in ('outer','inner')}
    outer,inner=walls['outer'],walls['inner']
    require(outer and all(a.b[0]==b.a[0] for a,b in zip(outer,outer[1:])),
            '外轮廓沿轴向必须连续且单值')
    x0,x1=outer[0].a[0],outer[-1].b[0]
    require(all(x0<=e.a[0]<e.b[0]<=x1 for e in inner) and
            all(a.b[0]<=b.a[0] for a,b in zip(inner,inner[1:])),
            '内轮廓超出实体或折返')
    min_wall=minimum_wall(inner,outer) if inner else None
    measured_area=fsum(e.measures()[0] for e in edges.values())
    measured_volume=fsum((1 if side=='outer' else -1)*e.measures()[2]
                         for side,chain in walls.items() for e in chain)
    for a,b in ((measured_area,rings['area_mm2']),(measured_volume,rings['volume_mm3'])):
        require(a>0 and type(b) in (int,float) and isclose(a,b,rel_tol=1e-8,abs_tol=.0001),
                '按实测圆边还原的面积或体积与模型不符')
    outline=[]
    distance=0.
    for key in order:
        e=edges[key]
        length=_length(e)
        side=sides[key]
        a,b=(e.a,e.b) if side in ('outer',-1) else (e.b,e.a)
        outline.append(dict(face=faces[key]['j'],kind=faces[key]['code'][0],side=side,
                            start=list(map(float,a)),stop=list(map(float,b)),
                            center=list(map(float,e.center)) if e.center else None,
                            at=round(distance+length/2,7),length=round(length,7)))
        distance+=length
    segments=_segments(order,sides,edges,faces)
    passage=min(min(e.a[1],e.b[1]) for e in inner) if inner and not has_axis else None
    for v in segments:
        if v['side']!='inner' or 'diameter' not in v:
            continue
        left,right=v['ends']
        if passage is not None and isclose(v['diameter'],2*float(passage),abs_tol=.00001):
            v['function']='main_bore'
        elif float(x0)==left or float(x1)==right:
            v['function']='end_recess'
            v['mouth']=left if left==float(x0) else right
            v['depth']=v['span']
        else:
            v['function']='internal_step'
    return dict(axis=axis,origin=list(map(float,origin)),axial_limits=[float(x0),float(x1)],
                max_diameter=float(max(max(e.a[1],e.b[1]) for e in outer)*2),
                through=not has_axis,has_internal=bool(inner),segments=segments,profile=outline,
                contour_length=round(distance,7),area_mm2=measured_area,volume_mm3=measured_volume,
                minimum_radial_wall=min_wall)


def separation(profile,first,last):
    """Shortest distance along physical contour. Crossing the axis is not a shortcut."""
    at={v['face']:v['at'] for v in profile['profile']}
    dx=abs(at[first]-at[last])
    return min(dx,profile['contour_length']-dx) if profile['through'] else dx
