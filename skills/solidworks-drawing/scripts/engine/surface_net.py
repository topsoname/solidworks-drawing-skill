"""True-length generators of right circular or regular polygonal lateral surfaces.

Coordinates are millimetres on the ideal surface before seams, allowances
or forming corrections. A sampled curved boundary is a study, not toolpath
geometry. Explicit end clipping can retain part of the original rims.
"""
from math import atan2,acos,asin,cos,degrees,dist,hypot,pi,radians,sin,tau

from projection_intervals import number,xy

_EPS=1.e-7


def _require(ok,msg):
    if not ok:raise ValueError(msg)


def _plane(row):
    _require(isinstance(row,dict) and 'z' in row and set(row)<={'z','slope'},
             '切平面须给轴线截距及两个方向的斜率')
    return (number(row['z']),*xy(row.get('slope',[0,0])))


def _dirs(angles):
    for a in angles:yield cos(a),sin(a)


def _span(c,u,v,angles):
    if angles:
        vals=[c+x*u+y*v for x,y in _dirs(angles)]
        return min(vals),max(vals)
    amp=hypot(u,v)
    return c-amp,c+amp


def _radius(pair,div):
    a,b=xy(pair)
    _require(min(a,b)>=0 and max(a,b)>_EPS,'两个端面的直径或真边长至少有一个大于零')
    return .5*a/div,.5*b/div


def _role(t,n,poly):
    if t in (0,n):return 'seam'
    if not poly:return 'ruling'
    if t==int(t):return 'fold'
    return 'cut_break'


def _net(item):
    fields={'id','kind','diameters','sides','edges','height','seam_deg','divisions','lower','upper','window','bore','projected_widths','clip_ends'}
    _require(not set(item)-fields and sum(k in item for k in ('diameters','edges','projected_widths'))==1,
             '请按圆周或正多边形给出两端的名义尺寸')
    h=number(item['height'])
    _require(h>_EPS,'两端之间的轴向高度必须为正')
    start=radians(number(item.get('seam_deg',0))%360)
    if 'diameters' in item:
        r,R=_radius(item['diameters'],1)
        n=item.get('divisions',24)
        _require(type(n)==int and 4<=n<=1440 and 'sides' not in item,'圆周分段数须为 4 至 1440 的整数')
        poly=False
    else:
        n=item.get('sides')
        _require(type(n)==int and 3<=n<=360 and 'divisions' not in item,'正棱柱或正棱锥须给棱数')
        if 'projected_widths' in item:
            _require('seam_deg' in item,'从正视总宽反推真边长，须先在端视图确认首棱方位')
            xx=[cos(start+tau*j/n) for j in range(n)]
            r,R=_radius(item['projected_widths'],(max(xx)-min(xx))/2)
        else:
            r,R=_radius(item['edges'],sin(pi/n))
        poly=True
    d=R-r
    _require(d==0 or abs(d)>max(r,R,h)*1.e-9,'近似等径，须确认是否存在锥度')
    length=hypot(h,d)
    section=(_plane(item.get('lower',dict(z=0))),_plane(item.get('upper',dict(z=h))))
    (l,x,y),(u,m,p)=section
    nodes=[start+tau*i/n for i in range(n)]
    angles=nodes if poly else None
    width=(2*r*sin(pi/n) if poly else tau*r/n)*n
    sector=(2*asin(sin(pi/n)*abs(d)/length)*n if poly else tau*abs(d)/length)
    out=dict(units='mm',study_only=True,seam_deg=degrees(start),issues=[],generator=length,form='polygonal' if poly else 'circular',
             divisions=n,radii=[r,R])
    if poly:out.update(edges=[2*q*sin(pi/n) for q in (r,R)])
    if d:
        out.update(sweep_deg=degrees(sector),apex_radii=[length*q/abs(d) for q in (r,R)])
    else:out.update(stretch=width)
    _require(type(item.get('clip_ends',False)) is bool,'须明确是否裁至实际端面')
    if item.get('clip_ends'):
        _require('window' not in item and 'bore' not in item,'跨端切平面与开孔须分别复核')
        return _clip(r,R,h,n,poly,start,sector,width,section,out)
    for name,(z,a,b) in zip(('lower','upper'),section):
        if _span(h,-d*a,-d*b,angles)[0]<=_EPS:
            out['issues'].append(name+'_generator_parallel_or_reversed')
        if _span(z,r*a,r*b,angles)[0]<-_EPS or _span(z,R*a,R*b,angles)[1]>h+_EPS:
            out['issues'].append(name+'_hits_end')
    # Difference of the two fractions along a ruling. The quadratic
    # cross-terms cancel, so even a crossing between samples is detected.
    gap=_span(h*(u-l),(h*r+d*l)*m-(h*r+d*u)*x,(h*r+d*l)*p-(h*r+d*u)*y,angles)
    if gap[0]<=h*_EPS:out['issues'].append('crossing_or_vanishing_strip')
    if out['issues']:return out
    stations=[]
    for i in range(n+1):
        a=nodes[i%n]
        co,si=cos(a),sin(a)
        angle=sector*(i/n-.5)
        row=dict(index=i,angle_deg=degrees(a)%360,role=_role(i,n,poly))
        for name,(z,x,y) in zip(('lower','upper'),section):
            k=co*x+si*y
            t=(z+r*k)/(h-d*k)
            t=min(1.,max(0.,t))
            radius=r+d*t
            surface=[radius*co,radius*si,h*t]
            if d:
                g=length*radius/abs(d)
                flat=[g*sin(angle),g*cos(angle)]
            else:
                g=h*t
                flat=[width*i/n,g]
            row[name]=dict(xyz=surface,uv=flat,from_apex=g) if d else dict(xyz=surface,uv=flat)
        row['span']=dist(row['upper']['xyz'],row['lower']['xyz'])
        stations.append(row)
    out['stations']=stations
    # True lengths of cut edges on flat faces and of fold lines must
    # survive unfolding. Sample chords on a round surface do not.
    for i,s in enumerate(stations):
        _require(abs(s['span']-dist(s['lower']['uv'],s['upper']['uv']))<_EPS,'同一母线的空间长度与展开长度不同')
        if i==0 or not poly:continue
        for key in ('lower','upper'):
            for k in ('lower','upper'):
                a,b=s[key],stations[i-1][k]
                _require(abs(dist(a['xyz'],b['xyz'])-dist(a['uv'],b['uv']))<_EPS,
                         '相邻折线间的真实跨距变化，请核实母线方向')
    if not poly:
        limits=[]
        for z,s,t in section:
            f=hypot(s,t)
            bounds=sorted((h*(z+r*k)/(h-d*k)) for k in (-f,f))
            limits.append([min(h,max(0.,value)) for value in bounds])
        out['axis_limits']=limits
    if 'bore' in item:
        _require(poly and not d,'横向圆孔展开限于正棱柱')
        _bore(item['bore'],n,width/n,section,out)
    if 'window' in item:
        _require(not poly and not d,'横向贯通多边形窗口限于圆柱面')
        _window(item['window'],start,r,section,out)
    return out


def _clip(r,R,h,n,poly,start,sector,width,section,out):
    """Clip along the generators of a finite solid.

    A new edge begins or ends at a base intersection or the intersection
    of the two cutting planes. Find those events exactly before sampling.
    Coordinates run from 0 to n on the original base, including both
    edges of the opened seam.
    """
    d=R-r
    L=out['generator']
    def basis(t):
        if not poly:
            a=start+tau*t/n
            return cos(a),sin(a)
        j=min(n-1,int(t))
        a=start+tau*j/n
        b=a+tau/n
        return tuple((1+j-t)*f(a)+(t-j)*f(b) for f in (cos,sin))
    events=list(range(n+1))
    def split(q,g,k):
        amp=hypot(g,k)
        if amp<1.e-12 or abs(q)>amp+1.e-10:return
        if poly:
            values=[q+g*x+k*y for x,y in map(basis,range(n+1))]
            for j,(a,b) in enumerate(zip(values,values[1:])):
                if a*b<0:events.append(j+a/(a-b))
        else:
            phi=atan2(k,g)
            alpha=acos(max(-1.,min(1.,-q/amp)))
            for a in (phi-alpha,phi+alpha):
                events.append((a-start)%tau*n/tau)
    for z,g,k in section:
        split(z,r*g,r*k)
        split(z-h,R*g,R*k)
    (l,x,y),(u,m,p)=section
    split(h*(u-l),(h*r+d*l)*m-(h*r+d*u)*x,(h*r+d*l)*p-(h*r+d*u)*y)
    nodes=[]
    for t in sorted(events):
        if not nodes or t-nodes[-1]>1.e-9:nodes.append(t)
        elif t==int(t):nodes[-1]=t
    # For round surfaces give each clipped interval an interior sample.
    # Two ends alone could discard a short retained arc completely.
    if not poly:
        nodes=[a for t,s in zip(nodes,nodes[1:]) for a in (t,(t+s)/2)]+[n]
    def interval(t):
        e,f=basis(t)
        a,b=0.,1.
        for sign,(z,g,k) in zip((1,-1),section):
            v=g*e+k*f
            origin=sign*(-z-r*v)
            delta=sign*(h-d*v)
            if abs(delta)<1.e-10:
                if origin<-_EPS:return None
                continue
            if delta>0:a=max(a,-origin/delta)
            else:b=min(b,-origin/delta)
        if b<a-1.e-9:return None
        return min(1.,a),min(1.,max(a,b))
    def mark(t):
        gap=interval(t)
        _require(gap is not None,'端点不落在有限表面上，请核对近切或重合的母线')
        a,b=gap
        e,f=basis(t)
        q=dict(station=t,role=_role(t,n,poly))
        for name,v in zip(('lower','upper'),gap):
            rho=r+d*v
            xyz=[rho*e,rho*f,h*v]
            if not d:
                uv=[width*t/n,h*v]
            else:
                def mapped(s):
                    angle=sector*(s/n-.5)
                    return (sin(angle),cos(angle))
                if poly:
                    j=min(n-1,int(t))
                    w=[(1+j-t)*x+(t-j)*y for x,y in zip(mapped(j),mapped(j+1))]
                else:w=mapped(t)
                uv=[L*rho/abs(d)*a for a in w]
            q[name]=dict(xyz=xyz,uv=uv)
        q['span']=dist(q['upper']['xyz'],q['lower']['xyz'])
        _require(abs(q['span']-dist(q['upper']['uv'],q['lower']['uv']))<_EPS,
                 '母线展开长度不符')
        return q
    parts=[]
    current=None
    for a,b in zip(nodes,nodes[1:]):
        iv=interval((a+b)/2)
        if not iv or iv[1]-iv[0]<1.e-10:
            current=None
            continue
        if current is None or current[-1]['span']<_EPS:
            current=[mark(a)]
            parts.append(current)
        current.append(mark(b))
    if not parts:
        out['issues'].append('no_surface_left')
        return out
    # Curves passing through a common generator can bound a discontinuity.
    # Do not fill the space between the discarded and the retained material.
    for z,g,k in section:
        if not (g or k):continue
        for s in nodes:
            a,b=basis(s)
            if abs(z+r*(g*a+k*b))<_EPS and abs(h-z-R*(g*a+k*b))<_EPS:
                out['issues'].append('cut_contains_generator')
                return out
    out['patches']=[dict(stations=p,outline=[s['lower']['uv'] for s in p]+
                            [s['upper']['uv'] for s in reversed(p)]) for p in parts]
    return out


def _window(points,start,r,section,out):
    """A single convex polygon extruded through both walls parallel to Y."""
    _require(isinstance(points,list) and 3<=len(points)<=100,'在 XZ 平面按顺序给一个凸多边形窗口')
    pts=list(map(xy,points))
    if abs(max(pts,key=lambda p:abs(p[0]))[0])>=r-_EPS:
        out['issues'].append('window_touches_silhouette')
        return
    # Every other vertex must lie strictly to the same side of each edge.
    hand=set()
    for i,(x,z) in enumerate(pts):
        X,Z=pts[i-1]
        for j,(a,b) in enumerate(pts):
            if j in (i,(i-1)%len(pts)):continue
            cross=(a-x)*(Z-z)-(b-z)*(X-x)
            _require(abs(cross)>_EPS,'窗口顶点重合或共线')
            hand.add(cross>0)
    _require(len(hand)==1,'请给不自交的凸窗口')
    # Both cylinder intersections must be inside the strip. Extrema on
    # a straight XZ edge can also occur between its ends.
    for i,(x,z) in enumerate(pts):
        X,Z=pts[i-1]
        for side,(b,g,k) in zip((1,-1),section):
            a=side*(z-b-g*x)
            m=side*(Z-z-g*(X-x))
            values=[a-abs(k)*((r-x)*(r+x))**.5]
            if k and X!=x:
                slope=m/(X-x)
                peak=-r*slope/hypot(slope,k)
                if min(x,X)<peak<max(x,X):
                    values.append(a+slope*(peak-x)-abs(k)*((r-peak)*(r+peak))**.5)
            if min(values)<=_EPS:
                out['issues'].append('window_crosses_cut')
                return
    xs=[x for x,_ in pts]
    if min(xs)-_EPS<=r*cos(start)<=max(xs)+_EPS:
        out['issues'].append('seam_crosses_window')
        out['alternate_seam_deg']=0.
        return
    openings=[]
    for sign in (1,-1):
        arcs=[(sign*acos(x/r)-start)%tau for x in xs]
        path=[]
        for i,(x,z) in enumerate(pts):
            X,Z=pts[i-1]
            a,b=arcs[i-1],arcs[i]
            # Uniform angular steps, including every real corner.
            div=max(1,int(abs(a-b)*180/pi)+1)
            for j in range(div):
                w=a+(b-a)*j/div
                frac=(r*cos(w+start)-X)/(x-X) if X!=x else j/div
                path.append([r*w,Z+frac*(z-Z)])
        openings.append(dict(y_sign=sign,path=path,
                             bounds=[r*min(arcs),min(z for _,z in pts),r*max(arcs),max(z for _,z in pts)]))
    out['windows']=openings


def _bore(spec,n,edge,section,out):
    """A horizontal through cut. A drill may open two adjacent faces in
    one continuous port, or produce two distinct openings. Intersect
    before unfolding. The cylinder axis is parallel to Y.
    """
    _require(isinstance(spec,dict) and set(spec)=={'centre','diameter'},
             '横孔须给 XZ 中心和直径，轴向平行 Y')
    cx,cz=xy(spec['centre'])
    R=number(spec['diameter'])/2
    _require(R>_EPS,'钻孔直径须为正')
    ends=out['stations']
    ring=[(q['lower']['xyz'][:2]) for q in ends]
    lo,hi=min(x for x,y in ring),max(x for x,y in ring)
    low,high=cx-R,cx+R
    issues=out['issues']
    if high<=lo+_EPS or low>=hi-_EPS:
        issues.append('bore_misses_or_touches')
        return
    if low<=lo+_EPS and high>=hi-_EPS:
        issues.append('bore_spans_whole_section')
        return
    if low+_EPS<ring[0][0]<high-_EPS:
        issues.append('seam_crosses_bore')
        # Relocating the seam along a true edge preserves the orientation.
        i=max(range(n),key=lambda j:abs(ring[j][0]-cx))
        out['alternate_seam_deg']=ends[i]['angle_deg']
        return
    pieces=[]
    for i,((x,y),(X,Y)) in enumerate(zip(ring,ring[1:])):
        dx,dy=X-x,Y-y
        if abs(dx)<_EPS:
            if abs(abs(x-cx)-R)<=_EPS:
                issues.append('bore_tangent_to_face')
                return
            if abs(x-cx)>R:continue
            a,b=0.,1.
        else:
            a,b=sorted(((low-x)/dx,(high-x)/dx))
            a=max(a,0.)
            b=min(b,1.)
            if a>=b-_EPS:continue
        def half(t):
            v=x+dx*t-cx
            return max(0.,(R-v)*(R+v))**.5
        # Minimum between the circular cut and each sloping boundary.
        # A linear term minus a semicircle is convex.
        for side,(z,g,k) in zip((1,-1),section):
            q=side*(cz-z-g*x-k*y)
            slope=-side*(g*dx+k*dy)
            ts=[a,b]
            if abs(dx)>=_EPS:
                m=slope/dx
                t=(cx-x-R*m/hypot(1,m))/dx
                if a<t<b:ts.append(t)
            if min(q+slope*t-half(t) for t in ts)<=_EPS:
                issues.append('bore_crosses_cut')
                return
        # Preserve exact circle/fold crossings even when far from samples.
        samples=[a,b]
        if abs(dx)>=_EPS:
            def ang(t):return acos(max(-1.,min(1.,(x+dx*t-cx)/R)))
            u,v=ang(a),ang(b)
            count=int(abs(degrees(u-v)))+1
            samples=[a]+[(cx-x+R*cos(u+(v-u)*j/count))/dx for j in range(1,count)]+[b]
        top=[[(i+t)*edge,cz+half(t)] for t in samples]
        if pieces and abs(top[0][0]-pieces[-1][0][-1][0])<=_EPS:
            if half(a)<=_EPS:
                issues.append('bore_tangent_to_fold')
                return
            pieces[-1][0].extend(top[1:])
            pieces[-1][1].append(i)
        else:pieces.append((top,[i]))
    openings=[]
    for top,faces in pieces:
        if any(abs(t[1]-cz)>max(_EPS,1.e-6*R) for t in (top[0],top[-1])):
            issues.append('open_bore_at_seam')
            return
        top[0][1]=top[-1][1]=cz
        path=top+[[x,2*cz-z] for x,z in reversed(top[1:-1])]
        openings.append(dict(faces=faces,path=path))
    _require(openings,'横孔交点不足')
    out['windows']=openings


def evaluate(item):
    params=dict(item)
    compare=params.pop('compare',{})
    row=_net(params)
    _require(isinstance(compare,dict) and not set(compare)-{'stretch','sweep_deg','generator'},
             '可比全长、整圈展开角及等截面周长')
    checks={}
    for key,entry in compare.items():
        _require(isinstance(entry,dict) and set(entry)=={'value','step'},'各比对量需注明读数及其取整步长')
        given,step=map(number,(entry['value'],entry['step']))
        _require(given>=0 and step>=0 and key in row,'给定量与展开类型不相符')
        delta=given-row[key]
        detail=dict(value=given,delta=delta,step=step)
        if key=='sweep_deg' and row['form']=='circular':
            outer=max(row['apex_radii'])
            detail['arc_error_mm']=radians(delta)*outer
        if abs(delta)>step/2+1.e-8:row['issues'].append(key+'_conflict')
        checks[key]=detail
    if checks:row['comparison']=checks
    if 'stations' in row and set(row['issues'])<=set(k+'_conflict' for k in checks):
        row['outline']=[s['lower']['uv'] for s in row['stations']]+[
                       s['upper']['uv'] for s in reversed(row['stations'])]
    return row
