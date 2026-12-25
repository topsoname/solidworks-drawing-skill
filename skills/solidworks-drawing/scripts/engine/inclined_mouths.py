"""Complete cylindrical passages cut off by one or two inclined planar lands.

Keep the true bore diameter separate from the screen size and from the
length of the elliptical opening. This supplies no machining depth.
"""
from math import dist,hypot,tau
from projection_frame import basis,dot
from projection_conics import image


def ring(c,plane,ellipse):
    e=c.Ellipse() if ellipse else c.Circle()
    a,b=(e.MajorRadius(),e.MinorRadius()) if ellipse else (e.Radius(),e.Radius())
    return dict(plane=plane,form='ellipse' if ellipse else 'circle',
                center=e.Location().Coord(),semi_major=a,semi_minor=b,
                major_direction=e.XAxis().Direction().Coord(),
                minor_direction=e.YAxis().Direction().Coord(),
                normal=e.Axis().Direction().Coord())


def _planes(wall,faces,pair):
    p=wall['props']
    axis=tuple(t*.001 for t in p[3:6])
    r=p[6]
    if abs(hypot(*axis)-1)>1.e-8 or not r>.0001:return
    pair=sorted(pair,key=lambda m:dot(m['center'],axis))
    if pair[0]['plane']==pair[1]['plane']:return
    # Parameterize each end by axial station at the center plus a linear
    # ramp across the disk. The ramps must never cross, even at the rim.
    ramps=[]
    ends=[]
    for sign,mouth in zip((-1,1),pair):
        f=faces[mouth['plane']]
        if f['code'][0]!=4001:return
        normal=f['props']
        k=dot(normal,axis)
        if sign*k<=1.e-6 or abs(abs(dot(normal,mouth['normal']))-1.)>1.e-10:return
        center=mouth['center']
        delta=tuple(x-y for x,y in zip(center,p))
        station=dot(delta,axis)
        if dist(delta,tuple(station*d for d in axis))>3.e-6:return
        a,b=mouth['semi_major'],mouth['semi_minor']
        if abs(b-r)>3.e-6 or abs(a*abs(k)-r)>3.e-6:return
        if mouth['form']=='ellipse':
            if a-b<=1.e-6 or abs(dot(mouth['minor_direction'],axis))>1.e-7:return
            if abs(abs(dot(mouth['major_direction'],axis))**2+k*k-1)>2.e-8:return
        elif abs(abs(k)-1.)>1.e-10:return
        ramps.append(tuple(d-n/k for d,n in zip(axis,normal)))
        ends.append(dict(mouth,normal=normal))
    length=dist(ends[0]['center'],ends[1]['center'])
    if length-r*dist(*ramps)<=5.e-5:return
    # The mean of the ramp over a full revolution is zero.
    area=tau*r*length
    if abs(wall['code'][1]-area)>max(.0001,area*1.e-7):return
    return dict(wall=wall['j'],axis=axis,diameter=2*r,ends=ends)


def collect(faces,rims,adjacent):
    for i,pair in rims.items():
        if len(pair)!=2 or not any(m['form']=='ellipse' for m in pair):continue
        f=faces[i]
        if not f['rev'] or f['code'][0]!=4002:continue
        ns=adjacent.get(str(i),())
        if len(ns)!=2 or any(len(g)!=2 or i not in g for g in ns):continue
        if {n for g in ns for n in g}!={i,pair[0]['plane'],pair[1]['plane']}:continue
        q=_planes(f,faces,pair)
        if q:yield q


def _screen(rim,camera):
    from projected_ellipse import record
    right,up,_=basis(camera)
    x=[rim['semi_major']*u for u in rim['major_direction']]
    y=[rim['semi_minor']*u for u in rim['minor_direction']]
    e=image(rim['center'],x,y,0.,tau,right,up)
    if not e:return
    if 'a' in e:return dict(a=e['a'],b=e['b'])
    if 'radius' in e:return dict(center=e['center'],radius=e['radius'])
    return dict(record(e),start_deg=0.,sweep_deg=360.)


def inspect(ports,camera,edges,unknown):
    """Trace the drawing line type, not visibility of each coincident physical edge."""
    from projection_intervals import compare
    eye=basis(camera)[2]
    for item in ports:
        rows=[]
        shared=abs(abs(dot(item['axis'],eye))-1.)<1.e-12 and dist(
            tuple(dot(item['ends'][0]['center'],d) for d in basis(camera)[:2]),
            tuple(dot(item['ends'][1]['center'],d) for d in basis(camera)[:2]))<1.e-6
        for rim in item['ends']:
            shape=_screen(rim,camera)
            row=dict(plane=rim['plane'],land_form=rim['form'],state='unresolved')
            if shape:
                r,=compare([dict(shape,id='opening')],edges,other_curves=unknown)
                row.update(screen=shape,state=r['actual'],runs=r['runs'])
            rows.append(row)
        review=any(t['state'] in ('missing','unresolved') or
                   any(v['state']=='missing' for v in t.get('runs',())) for t in rows)
        yield dict(kind='inclined_mouths',wall=item['wall'],diameter=item['diameter'],
                   shared_projection=shared,ends=rows,status='review' if review else 'traced')
