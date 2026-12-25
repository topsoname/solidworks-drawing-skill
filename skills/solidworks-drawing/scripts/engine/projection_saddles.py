"""Recover the paper image of two intersecting surfaces of revolution.

Only the display pipeline uses these curves. A shared projection cannot
identify a particular attachment edge. All distances are model mm until
a bounded display approximation is requested.
"""
from collections import defaultdict
from math import comb, hypot, pi, sqrt, tan
from projection_cylinders import _arc, _signature, _spline, _split
from projection_frame import dot
from projection_intervals import _partition

_TOL=2.e-6


def _owners(solid,right,up):
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    eye=tuple(right[i-2]*up[i-1]-right[i-1]*up[i-2] for i in range(3))
    frame=(right,up,eye)
    faces=defaultdict(list)
    for raw in _objects(solid,TopAbs_FACE):
        face=TopoDS.Face(raw)
        s=BRepAdaptor_Surface(face)
        if s.GetType()==GeomAbs_Cylinder:
            obj=s.Cylinder()
            radius=obj.Radius()
            slope=0.
        elif s.GetType()==GeomAbs_Cone:
            obj=s.Cone()
            radius=obj.RefRadius()
            slope=tan(obj.SemiAngle())
        else:continue
        base=obj.Location().Coord()
        axis=obj.Axis().Direction().Coord()
        v=[dot(axis,t) for t in frame]
        n=max(range(3),key=lambda j:abs(v[j]))
        if any(abs(t)>1.e-10 for j,t in enumerate(v) if j!=n):continue
        p=tuple(dot(base,t) for t in frame)
        for e in _objects(face,TopAbs_EDGE):
            c=BRepAdaptor_Curve(TopoDS.Edge(e))
            sp=_spline(c)
            if sp is None:continue
            faces[_signature(sp)].append((c.FirstParameter(),c.LastParameter(),
                                          (n,p,radius,slope*v[n])))
    return faces


def _tangent_cone(c,barrel,cone,vis):
    # With z along the eye, x along the barrel and y transverse, eliminate
    # y between y²+z²=R² and x²+y²=(r+kz)². Only at exact tangency does
    # x² become a complete square, giving two ellipses in plan.
    i,p,R,_=barrel
    _,q,r,k=cone
    if abs(p[1-i]-q[1-i])>1.e-8:return
    r+=k*(p[2]-q[2])
    b=hypot(1.,k)
    if abs(abs(r)-R*b)>1.e-8 or abs(k)<1.e-8:return
    z=-r*k/(b*b)
    fits=[]
    for delta in (-b*z,b*z):
        center=list(q[:2])
        center[i]+=delta
        def norm(x,y):
            return complex((x-center[0])/b,y-center[1]) if not i else complex(
                (y-center[1])/b,center[0]-x)
        try:arc=_arc(c,center,R,vis,transform=norm)
        except ValueError:continue
        if arc is not None:
            del arc['radius']
            arc.update(semi_major=R*b,semi_minor=R,rotation_rad=i*pi/2)
            fits.append(arc)
    if len(fits)==1:return fits[0]


def _limits(points,d,sign,depth=0):
    # The product of Bernstein polynomials has known coefficients.
    # Verify the residual on the *whole* span, including internal turns.
    if depth>26 or any(abs(p.imag-sign*sqrt(d+p.real**2))>_TOL
                       for p in (points[0],points[-1])):
        raise ValueError('曲线偏离相贯线')
    n=len(points)-1
    def coefficient(k):
        return sum((points[i]*points[k-i]).real*comb(n,i)*comb(n,k-i)
                   for i in range(max(k-n,0),min(k,n)+1))/comb(2*n,k)
    # Re((x+iy)^2) = x^2-y^2. Enclose the residual and divide by
    # |y|+sqrt(d+x²) to bound the deviation in the dependent coordinate.
    floor=min(sign*p.imag for p in points)
    a,b=sorted((points[0].real,points[-1].real))
    if (floor>0 and all(a-_TOL<=p.real<=b+_TOL for p in points) and
            all(abs(d+coefficient(k))<=(floor+sqrt(d))*_TOL for k in range(2*n+1))):
        yield a
        yield b
        return
    for half in _split(points):yield from _limits(half,d,sign,depth+1)


def _saddle(curve,barrel,drill,vis):
    # Project the common boundary of two perpendicular axes in the
    # image plane. With x along the barrel and y along the cutter,
    # y²+z²=R² and x²+z²=(r+k*y)². Eliminate depth and complete the
    # square in y. The result can open in either image direction.
    from OCP.GeomConvert import GeomConvert_BSplineCurveToBezierCurve
    i,p,R,_=barrel
    j,q,r,k=drill
    if i==j or abs(p[2]-q[2])>1.e-8:return
    center=list(p[:2])
    center[i]=q[i]
    if k:
        r+=k*(p[j]-q[j])
        factor=1./(1.+k*k)
        center[j]-=r*k*factor
        d=(R*R-r*r*factor)*factor
        if d<0:
            i,j=j,i
            d,factor=-d/factor,1./factor
    else:
        factor=1.
        d=(R-r)*(R+r)
    if d<1.e-9:return
    units=sqrt(factor)
    a,b=curve.FirstParameter(),curve.LastParameter()
    if b-a<1.e-11:return
    spans=GeomConvert_BSplineCurveToBezierCurve(curve.BSpline(),a,b,1.e-12)
    def offset(point):
        u=point.Coord()
        return complex((u[i]-center[i])*units,u[j]-center[j])
    start=offset(curve.Value(a))
    sign=1 if start.imag>0 else -1
    limits=[]
    for index in range(1,spans.NbArcs()+1):
        piece=spans.Arc(index)
        ctrl=[offset(piece.Pole(h)) for h in range(1,piece.NbPoles()+1)]
        if abs(start-ctrl[0])>1.e-8:return
        limits.extend(_limits(ctrl,d,sign))
        start=ctrl[-1]
    if not limits or abs(start-offset(curve.Value(b)))>1.e-8:return
    lo,hi=min(limits)/units,max(limits)/units
    if (not k and max(abs(lo),abs(hi))>r+_TOL) or hi-lo<1.e-10:return
    row=dict(center=center,axis=i,difference_mm2=d,sign=sign,
             span=[center[i]+lo,center[i]+hi],visible=vis)
    if k:row['factor']=factor
    return row


def crossing(curve,key,solid,right,up,cache,vis):
    """Input must already match the 3-D HLR knots, poles and trim."""
    if 'sweeps' not in cache:cache['sweeps']=_owners(solid,right,up)
    lo,hi=curve.FirstParameter(),curve.LastParameter()
    ends=[row for a,b,row in cache['sweeps'].get(key,()) if a-1.e-10<=lo<hi<=b+1.e-10]
    if len(ends)!=2:return
    first,second=sorted(ends,key=lambda r:-r[2])
    if {first[0],second[0]}=={0,1}:
        if first[3]:first,second=second,first
        if not first[3]:return _saddle(curve,first,second,vis)
    barrel,cone=sorted(ends,key=lambda r:r[0])
    if barrel[0]<2 and not barrel[3] and cone[0]==2 and cone[3]:
        return _tangent_cone(curve,barrel,cone,vis)


def merge(parts):
    """Split at visibility transitions. Coincident returns share one path."""
    groups=defaultdict(list)
    for row in parts:
        key=tuple(row['center']),row['axis'],row['difference_mm2'],row['sign'],row.get('factor',1.)
        groups[key].append(row)
    for _,rows in sorted(groups.items()):
        origin=min(r['span'][0] for r in rows)
        length=max(r['span'][1] for r in rows)-origin
        intervals=[(a-origin,b-origin,row['visible']) for row in rows for a,b in [row['span']]]
        for x,y,state in _partition(length,intervals,_TOL,length):
            if state!='missing':
                yield dict(rows[0],span=[origin+x,origin+y],visible=state=='visible')


def _read(row):
    from projection_intervals import number, xy
    if (not isinstance(row,dict) or
            set(row)-{'factor'}!={'center','axis','difference_mm2','sign','span','visible'} or
            type(row['axis'])!=int or row['axis'] not in (0,1) or
            type(row['sign'])!=int or row['sign'] not in (-1,1) or
            type(row['visible'])!=bool):
        raise ValueError('给出正交回转面交线的轴向、中心、正常量、分支、范围和可见性')
    center=xy(row['center'])
    a,b=sorted(xy(row['span']))
    d=number(row['difference_mm2'])
    if number(row.get('factor',1.))<=0 or d<1.e-9 or b-a<=1.e-10:
        raise ValueError('交线范围、二次项或常数项不成立')
    return dict(row,center=list(center),difference_mm2=d,span=[a,b])


def _absent(source,drawn,eps):
    for r in source:
        a,b=r['span']
        pieces=[]
        for other in drawn:
            if r['axis']!=other['axis'] or r['sign']!=other['sign']:continue
            # The difference in two vector lengths is bounded by the
            # distance between their endpoints. The linear coordinate
            # needs checking at both ends of this span, even on one side.
            i=r['axis']
            m,n=(sqrt(z.get('factor',1.)) for z in (r,other))
            c,t=r['center'],other['center']
            delta=abs(c[1-i]-t[1-i])+max(abs(m*(x-c[i])-n*(x-t[i])) for x in (a,b))
            delta+=abs(sqrt(r['difference_mm2'])-sqrt(other['difference_mm2']))
            if delta>eps:continue
            x,y=other['span']
            pieces.append((x-a,y-a,other['visible']))
        for p,q,status in _partition(b-a,pieces,eps,b-a):
            need='visible' if r['visible'] else 'hidden'
            if status!=need and q-p>eps:
                yield dict(stroke=dict(r,span=[a+p,a+q]),observed=status,required=need)


def clip(stroke,band,eps):
    """Clip the true branch to a station, including both sides of a turn."""
    if band is None:
        yield stroke
        return
    i,lo,hi=band
    axis=stroke['axis']
    a,b=stroke['span']
    if i==axis:
        left,right=max(a,lo),min(b,hi)
        if right-left>eps:yield dict(stroke,span=[left,right])
        return
    center=stroke['center']
    d=stroke['difference_mm2']
    factor=stroke.get('factor',1.)
    sign=stroke['sign']
    cuts=[a,b]
    if a<center[axis]<b:cuts.append(center[axis])
    for x in (lo,hi):
        v=sign*(x-center[i])
        if v<=sqrt(d):continue
        offset=sqrt((v*v-d)/factor)
        cuts.extend(q for q in (center[axis]-offset,center[axis]+offset) if a<q<b)
    cuts.sort()
    for p,q in zip(cuts,cuts[1:]):
        t=(p+q)/2-center[axis]
        value=center[i]+sign*sqrt(factor*t*t+d)
        if lo<=value<=hi and q-p>eps:yield dict(stroke,span=[p,q])


def section_strokes(spec):
    raw=spec.get('intersections',[])
    if not isinstance(raw,list) or len(raw)>500:
        raise ValueError('剖视图相贯线须为列表')
    values=list(map(_read,raw))
    if any(not r['visible'] for r in values):
        raise ValueError('仅核对剖后实际画出的可见相贯线')
    return list(merge(values))


def section_diff(report,shown,truth,beyond,eps):
    seen=section_strokes(shown)
    if not (truth or seen):return
    report.update(intersections=truth,beyond_intersections=beyond)
    if 'drawn' not in shown and 'intersections' not in shown:return
    def absent(a,b):
        return [x['stroke'] for x in _absent(a,b,eps)]
    complete=shown.get('complete',False)
    remove=absent(seen,truth)
    add=absent(truth,seen) if complete else []
    missing=absent(beyond,seen) if complete else []
    if report['unsupported_curves']:
        report['review_intersections']=add+remove
        return
    if add:report['add_intersections']=add
    if remove:report['remove_intersections']=remove
    if missing:report['missing_beyond_intersections']=missing


def audit(geometry,draft,parts,other,epsilon=1.e-5):
    """Compare closed-form transverse branches without accepting straight chords."""
    from view_corrections import review,_encode,_clean
    if not isinstance(draft,dict):raise ValueError('给出待核的实线与虚线')
    raw=draft.get('intersections',[])
    if not isinstance(raw,list) or len(raw)>500:raise ValueError('交线数据应为列表')
    base={key:t for key,t in draft.items() if key!='intersections'}
    normal=review(geometry,base,epsilon=epsilon,other=other-len(parts))
    if normal['status']=='review' or not (parts or raw):return normal
    show='hidden' in base
    truth=[r for r in merge(parts) if show or r['visible']]
    seen=[r for r in merge(map(_read,raw)) if show or r['visible']]
    changes=normal.get('edits',dict(add=[],remove=[],restyle=[]))
    for missing in _absent(truth,seen,epsilon):
        mode='add' if missing['observed']=='missing' else 'restyle'
        changes[mode].append(missing)
    for extra in _absent(seen,truth,epsilon):
        if extra['observed']=='missing':
            changes['remove'].append(dict(extra,observed=extra['required'],required='missing'))
    if not any(changes.values()):return dict(status='agrees')
    fixed=normal.get('revised') or _encode(_clean(geometry,show,epsilon),show)
    if truth:
        fixed['intersections']=truth
        reread=list(merge(map(_read,truth)))
        if list(_absent(truth,reread,epsilon)) or list(_absent(reread,truth,epsilon)):
            return dict(status='review',reason='intersection_reprojection')
    return dict(status='different',edits=changes,revised=fixed)


def points(row,scale):
    """Guarantee 0.003 mm max chord error on the plotted sheet."""
    i=row['axis']
    d=row['difference_mm2']
    c=row['center']
    factor=row.get('factor',1.)
    def pt(x):
        y=c[1-i]+row['sign']*sqrt(d+factor*(x-c[i])**2)
        return (x,y) if not i else (y,x)
    def split(a,b,level=0):
        if level>22:raise ValueError('相贯曲线超出图面分辨率')
        x=min(max(c[i],a),b)
        second=factor*d/(d+factor*(x-c[i])**2)**1.5
        if scale*(b-a)**2*second/8<=.003:
            yield pt(b)
        else:
            m=(a+b)*.5
            yield from split(a,m,level+1)
            yield from split(m,b,level+1)
    a,b=row['span']
    yield pt(a)
    yield from split(a,b)
