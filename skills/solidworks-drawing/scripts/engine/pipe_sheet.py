"""Axonometric centre-path alternatives in physical paper mm."""
from math import ceil,sqrt
from collections import Counter


def _segments(row,levels):
    from pipe_slopes import lattice
    for a,b in zip(row['path'],row['path'][1:]):
        pts=lattice(a,b,levels)
        yield from zip(pts,pts[1:])


def _clearance(p,a,b):
    x,y=b[0]-a[0],b[1]-a[1]
    u,v=p[0]-a[0],p[1]-a[1]
    if x*x+y*y<1.e-16:return u*u+v*v
    s=max(0.,min(1.,(x*u+y*v)/(x*x+y*y)))
    return (u-s*x)**2+(v-s*y)**2


def _distance(a,b,p,q):
    def side(p,a,b):return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
    if (side(p,a,b)*side(q,a,b)<0 and side(a,p,q)*side(b,p,q)<0):return 0.
    return min(_clearance(p,a,b),_clearance(q,a,b),_clearance(a,p,q),_clearance(b,p,q))


def _screen(eye,p):
    if eye is None:
        x,y,z=p
        return x-sqrt(.125)*y,-z-sqrt(.125)*y
    from isometric_study import _q
    return _q(eye,p)


def _choose(job,result):
    eyes=[result['eye']] if 'eye' in result else [
        (-1,-1,1),(1,-1,1),(-1,1,1),(1,1,1)]
    if result['style']=='cabinet':eyes=[None]
    k=job.get('scale',1.)
    def score(eye):
        touch=crowded=flat=0
        for row in result['candidates']:
            points=[_screen(eye,p) for p in row['path']]
            edges=list(zip(points,points[1:]))
            for i,(a,b) in enumerate(edges):
                if (a[0]-b[0])**2+(a[1]-b[1])**2<1.e-16:flat+=1
                for j,(p,q) in enumerate(edges[i+2:],i+2):
                    if i==0 and j==len(edges)-1 and result['closed']:continue
                    d2=_distance(a,b,p,q)*k*k
                    touch+=d2<1.e-12
                    crowded+=d2<4.
        return flat,touch,crowded
    flat,t,near,idx=min((*score(v),i) for i,v in enumerate(eyes))
    return eyes[idx],flat,t,near


def set_camera(job,result):
    eye,flat,t,near=_choose(job,result)
    if eye:result['eye']=list(eye)
    result.update(projected_crossings=t,close_runs=near,end_on_runs=flat)
    if flat:result['issues'].append('end_on_run')


def render(job,result):
    """Keep separate routes separate, accenting only non-shared runs."""
    routes=result['candidates']
    if not routes or not result['complete']:return None
    k=job.get('scale',1.)
    levels=[result['stations'][d] for d in 'XYZ']
    runs=[list(_segments(row,levels)) for row in routes]
    count=Counter(pair for group in runs for pair in group)
    if 'end_on_runs' not in result:set_camera(job,result)
    if result['end_on_runs']:return None
    eye=result.get('eye')
    def project(p):
        u,v=_screen(eye,p)
        return u*k,v*k
    xs,ys=zip(*(project(p) for pair in count for p in pair))
    x0,y0=min(xs),min(ys)
    dx,dy=max(xs)-x0,max(ys)-y0
    wid,ht=max(72.,dx+24.),dy+36.
    n=len(routes)
    cols=min(n,max(1,round(sqrt(n*ht*1.5/wid))))
    width,height=wid*cols,ht*ceil(n/cols)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}mm" height="{height:g}mm" '
         f'viewBox="0 0 {width} {height}">',
         '<title>Axonometric routes. Orange marks differences. Model X right, Y rear, Z up.</title>',
         '<rect width="100%" height="100%" fill="white"/>']
    for pos,(row,group) in enumerate(zip(routes,runs)):
        x,y=(pos%cols)*wid,(pos//cols)*ht
        out.append(f'<g id="route-{pos+1}" transform="translate({x} {y})">')
        out.append(f'<text x="{wid/2}" y="9" text-anchor="middle" font-size="3.6" '
                   f'font-family="Arial,sans-serif" fill="#172f40">{pos+1} / {n}    ·    '
                   f'{row["centerline_mm"]:.5g} mm</text>')
        out.append(f'<g transform="translate({(wid-dx)/2-x0} {18-y0})" '
                   'stroke-linejoin="round" stroke-linecap="round" fill="none">')
        for a,b in group:
            u,v=project(a)
            s,t=project(b)
            shared=count[a,b]==n
            color='#172f40' if shared else '#ac4014'
            out.append(f'<path d="M{u:.7f},{v:.7f}L{s:.7f},{t:.7f}" '
                       f'stroke="{color}" stroke-width=".55"/>')
        if not result['closed']:
            pts=list(map(project,row['path']))
            for p in (pts,pts[::-1]):
                u,v=p[0]
                if any(_clearance(p[0],a,b)<1.6 for a,b in zip(p[1:],p[2:])):
                    # A projected terminal touching another run is not a tee.
                    ux,uy=p[1][0]-u,p[1][1]-v
                    portion=min(1.,1.28/(ux*ux+uy*uy)**.5)
                    out.append(f'<circle cx="{u}" cy="{v}" r="1.27" fill="white"/>')
                    out.append(f'<path d="M{u} {v}l{ux*portion} {uy*portion}" '
                               'stroke="#172f40" stroke-width=".55"/>')
                out.append(f'<circle cx="{u}" cy="{v}" r=".7" fill="#172f40"/>')
        if n>1:
            u,v=project(result['inspect']['midpoint'])
            out.append(f'<circle cx="{u}" cy="{v}" r="1.7" stroke="#ac4014" stroke-width=".24"/>')
        out.append('</g>')
        for axis,name in enumerate('XYZ'):
            u,v=_screen(eye,[int(h==axis) for h in range(3)])
            out.append(f'<path d="M8 {ht-7}l{u*4.5} {v*4.5}" stroke="#678196" stroke-width=".18"/>')
            out.append(f'<text x="{8+6.8*u}" y="{ht-6+6.8*v}" font-family="Arial,sans-serif" '
                       f'text-anchor="middle" font-size="2.5" fill="#345267">{name}</text>')
        out.append('</g>')
    return '\n'.join(out+['</svg>'])
