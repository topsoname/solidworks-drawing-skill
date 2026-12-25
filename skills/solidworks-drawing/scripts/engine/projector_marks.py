"""Read circular point markers in paired drawings before measuring a feature.

A construction line may stop at a marker's rim. Sampling its endpoint as
the actual point biases both views. Only explicitly identified full markers
are eligible. A lone arc, nearby hole or unconfirmed leader is insufficient.
"""
from functools import wraps
from math import atan2,dist,fsum,pi,tau
from projection_intervals import number,xy


def _circle(raw):
    if not isinstance(raw,list) or not 4<=len(raw)<=128:
        raise ValueError('沿同一个点符号取四个以上圆周点，不能用引线或曲线控制点')
    values=list(map(xy,raw))
    mid=[fsum(t)/len(t)for t in zip(*values)]
    pts=[(x-mid[0],y-mid[1])for x,y in values]
    xx=fsum(x*x for x,y in pts)
    yy=fsum(y*y for x,y in pts)
    xy2=fsum(x*y for x,y in pts)
    det=xx*yy-xy2*xy2
    if det<=1.e-8*(xx+yy)**2:return
    ax=fsum(x*(x*x+y*y)for x,y in pts)/2
    ay=fsum(y*(x*x+y*y)for x,y in pts)/2
    c=[number(mid[0]+(ax*yy-ay*xy2)/det),
       number(mid[1]+(ay*xx-ax*xy2)/det)]
    radii=[dist(p,c)for p in values]
    radius=fsum(radii)/len(radii)
    angles=sorted(atan2(y-c[1],x-c[0])for x,y in values)
    gap=max(b-a for a,b in zip(angles,angles[1:]+[angles[0]+tau]))
    if radius<=0 or gap>=.75*pi:return
    return c,radius,max(abs(r-radius) for r in radii)


def resolve(job):
    from folded_projection import _allowed
    points=job.get('points')
    if not isinstance(points,dict):return job,{},[]
    prepared=dict(points)
    readings={}
    issues=[]
    for tag,pair in points.items():
        if not isinstance(pair,dict):continue
        for view in ('front','plan'):
            spec=pair.get(view)
            if not isinstance(spec,dict):continue
            _allowed(spec,('rim','tip','error'))
            if not isinstance(tag,str) or not tag:raise ValueError('点须有标识')
            eps=number(spec.get('error'))
            if eps<=0:raise ValueError('用原图坐标单位给出点符号的读数误差')
            row={}
            readings.setdefault(tag,{})[view]=row
            key=tag+':'+view+':'
            fit=_circle(spec.get('rim'))
            if not fit:
                issues.append(key+'incomplete_rim')
                continue
            center,r,err=fit
            row.update(center=center,radius=r,residual=err)
            if err>eps or 4*eps>=r or err>.05*r:
                issues.append(key+'unresolved_circle')
                continue
            if 'tip' in spec:
                tip=xy(spec['tip'])
                shift=dist(center,tip)
                row['tip_offset']=shift
                if min(shift,abs(shift-r))>eps:
                    issues.append(key+'unrelated_tip')
                    continue
                a,b=map(xy,job.get('axis',((0.,0.),(1.,0.))))
                if dist(a,b)==0:raise ValueError('公共轴方向不明')
                if abs(fsum((x-y)*(u-v) for x,y,u,v in zip(tip,center,b,a)))>eps*dist(a,b):
                    issues.append(key+'oblique_tip')
                    continue
                row['used']='rim_center' if shift>eps else 'confirmed'
            prepared[tag]=dict(prepared[tag],**{view:center})
    return (dict(job,points=prepared) if readings else job),readings,issues


def registered(fn):
    """Keep all original point data immutable, including failed readings."""
    @wraps(fn)
    def calculate(job):
        if not isinstance(job,dict):return fn(job)
        data,marks,issues=resolve(job)
        if issues:return dict(issues=issues,markers=marks)
        row=fn(data)
        if marks:row['markers']=marks
        return row
    return calculate
