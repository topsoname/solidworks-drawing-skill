"""True-size subsidiary construction from planar straight edges of an uncut B-rep.

A projection of a spatial line need not be its true length. Use only lines
which already lie in a principal plane. Never close a cutout using unrelated
parallel lines. Polygon rings must belong to the same plane face.
"""
from math import atan2, cos, degrees, dist, pi, sin, tau
from section_planes import _objects

_E = 1.e-5
_PLANES = ('YZ','XZ','XY')


def _edge(e):
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    if c.GetType() != GeomAbs_Line:
        return None
    a,b = sorted(tuple(round(v,7) for v in c.Value(t).Coord())
                 for t in (c.FirstParameter(), c.LastParameter()))
    if dist(a,b) > _E:
        return a,b


def _flat(p,k):
    return p[:k]+p[k+1:]


def _regular(edges,k):
    """Reject star polygons, open chains, twisted faces and split sides."""
    n = len(edges)
    if not 5 <= n <= 24 or None in edges:
        return
    pts = sorted({_flat(p,k) for e in edges for p in e})
    if len(pts) != n:
        return
    x,y = (sum(a)/n for a in zip(*pts))
    r = dist(pts[0],(x,y))
    if r <= _E or any(abs(dist(p,(x,y))-r)>_E for p in pts):
        return
    pts.sort(key=lambda p: atan2(p[1]-y,p[0]-x))
    side = 2*r*sin(pi/n)
    pairs = {tuple(sorted((_flat(a,k),_flat(b,k)))) for a,b in edges}
    if any(abs(dist(a,b)-side)>_E or tuple(sorted((a,b))) not in pairs
           for a,b in zip(pts,pts[1:]+pts[:1])):
        return
    return dict(n=n,center=(x,y),r=r,side=side,poly=pts)


def _rings(solid):
    from OCP.TopAbs import TopAbs_FACE,TopAbs_WIRE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.BRepTools import BRepTools
    found = []
    blocked = set()
    for face in _objects(solid,TopAbs_FACE):
        f = TopoDS.Face(face)
        surf = BRepAdaptor_Surface(f)
        if surf.GetType()!=GeomAbs_Plane:
            continue
        d = surf.Plane().Axis().Direction().Coord()
        k = max(range(3),key=lambda i:abs(d[i]))
        if any(abs(d[i])>1.e-9 for i in range(3) if i!=k):
            continue
        outer = BRepTools.OuterWire_s(f)
        loops = []
        for wire in _objects(f,TopAbs_WIRE):
            lines = [_edge(e) for e in _objects(wire,TopAbs_EDGE)]
            poly = _regular(lines,k)
            if not poly:
                continue
            for a,b in lines:
                blocked.add((k,_flat(a,k),_flat(b,k)))
            poly.update(outer=wire.IsSame(outer),plane=_PLANES[k],at=lines[0][0][k])
            loops.append(poly)
        # A hole must be on this very face and aligned with the outer polygon.
        for p in sorted(loops,key=lambda t:-t['r']):
            if p.get('used'):
                continue
            if p['outer']:
                for q in loops:
                    if q['outer'] or q['n']!=p['n'] or dist(q['center'],p['center'])>_E:
                        continue
                    x,y = p['center']
                    expected = [(x+(u-x)*q['r']/p['r'],y+(v-y)*q['r']/p['r'])
                                for u,v in p['poly']]
                    if all(any(dist(a,b)<_E for b in q['poly']) for a in expected):
                        p['inner'] = q['poly']
                        p['normal_gap_mm'] = (p['r']-q['r'])*cos(pi/p['n'])
                        q['used'] = True
                        break
            p['type'] = 'polygon'
            found.append(p)
    # Opposite caps have the same construction. Prefer a face with both rims.
    out = []
    seen = set()
    for p in sorted(found,key=lambda t:('inner' not in t,-t['r'])):
        def key(loop):
            return p['plane'],tuple(sorted(loop))
        if 'inner' in p:
            ident = (key(p['poly']),key(p['inner']))
            if ident in seen:
                continue
            seen.add(ident)
            seen.update(ident)
        else:
            ident = key(p['poly'])
            if ident in seen:
                continue
            seen.add(ident)
        out.append(p)
    return out,blocked


def _slants(solid,blocked):
    from OCP.TopAbs import TopAbs_EDGE
    edges = {pair for e in _objects(solid,TopAbs_EDGE) if (pair:=_edge(e))}
    levels = {}
    neighbours = {}
    for a,b in edges:
        neighbours.setdefault(a,[]).append(b)
        neighbours.setdefault(b,[]).append(a)
    for a,b in sorted(edges):
        same = [k for k in range(3) if abs(a[k]-b[k])<_E]
        if len(same)!=1:
            continue
        k, = same
        u,v = _flat(a,k),_flat(b,k)
        if u[0]>v[0]:
            u,v = v,u
        if (k,u,v) in blocked:
            continue
        levels.setdefault((k,a[k]),[]).append((u,v))
    out = []
    paired = set()
    def add_axis(p,k,z):
        return p[:k]+(z,)+p[k:]
    for (k,z),lines in levels.items():
        # Two equal slopes on a common horizontal edge form a true trapezoid.
        index = {}
        for pair in lines:
            for pt in pair:
                index[pt] = None if pt in index else pair
        for u,v in lines:
            for a,b in ((u,v),(v,u)):
                if index.get(a) is None:
                    continue
                for q in sorted(neighbours.get(add_axis(a,k,z),())):
                    if abs(q[k]-z)>_E:
                        continue
                    c = _flat(q,k)
                    if c[0]<=a[0]+_E or abs(c[1]-a[1])>_E or index.get(c) is None:
                        continue
                    d = next(pt for pt in index[c] if pt!=c)
                    if (d[0]<=b[0]+_E or abs(d[1]-b[1])>_E or
                            abs((b[0]-a[0])-(c[0]-d[0]))>_E):
                        continue
                    part = [a,c,d,b]
                    ids = [(k,u,v),(k,*index[c])]
                    if any(i in paired for i in ids):
                        continue
                    paired.update(ids)
                    out.append(dict(type='taper',plane=_PLANES[k],at=z,poly=part,
                                    height_mm=abs(a[1]-b[1]),widths_mm=[c[0]-a[0],d[0]-b[0]],
                                    angle_deg=degrees(atan2(abs(a[1]-b[1]),abs(a[0]-b[0]))),
                                    closing_edge=tuple(sorted((add_axis(b,k,z),add_axis(d,k,z)))) in edges))
    seen = set()
    for (k,z),lines in levels.items():
        for u,v in lines:
            if (k,u,v) in paired or (k,u,v) in seen:
                continue
            seen.add((k,u,v))
            dx,dy = v[0]-u[0],v[1]-u[1]
            out.append(dict(type='slope',plane=_PLANES[k],at=z,poly=[u,v],
                            rise_mm=dy,run_mm=dx,angle_deg=degrees(atan2(abs(dy),dx))))
    return out



def _sheet(row,s):
    paths = []
    points = []
    def loc(a):
        return (a[0]*s,-a[1]*s)
    def line(nodes,pen=.16,style=''):
        p = list(map(loc,nodes))
        points.extend(p)
        d = 'M'+'L'.join(f'{x:.6f},{y:.6f}' for x,y in p)
        paths.append(f'<path d="{d}" stroke-width="{pen}"{style}/>')
    def center(a,b):
        line([a,b],.16,' stroke-dasharray="7 1 1 1"')
    def marker(o,start,finish,r):
        if r*s<1.4:
            return
        delta = ((finish-start+pi)%tau)-pi
        angles = [start+delta*i/36 for i in range(37)]
        line([(o[0]+r*cos(t),o[1]+r*sin(t)) for t in angles],.135)
    p = row['poly']
    if row['type']=='polygon':
        x,y = row['center']
        r = row['r']
        e = r+1.7/s
        center((x-e,y),(x+e,y))
        center((x,y-e),(x,y+e))
        a,b = loc((x,y))
        for loop in [p]+([row['inner']] if 'inner' in row else []):
            R = dist(loop[0],(x,y))*s
            paths.append(f'<circle cx="{a:.6f}" cy="{b:.6f}" r="{R:.6f}" stroke-width=".115"/>')
            line(loop+loop[:1],.26)
        for u,v in p:
            if min(abs(u-x),abs(v-y))>_E:
                line([(u,v),(x,y)],.12)
    elif row['type']=='slope':
        a,b = p
        origin = min(p,key=lambda pt:pt[1])
        top = max(p,key=lambda pt:pt[1])
        foot = (top[0],origin[1])
        line([a,b],.26)
        line([origin,foot,top])
        marker(origin,0 if foot[0]>origin[0] else pi,
               atan2(top[1]-origin[1],top[0]-origin[0]),
               min(dist(origin,foot)*.36,dist(top,foot)*.6,10/s))
    else:
        a,b,c,d = p
        line([d,a,b,c],.26)
        line([d,c],.26 if row['closing_edge'] else .135)
        x = (a[0]+b[0])/2
        step = 1.7/s if a[1]>d[1] else -1.7/s
        center((x,a[1]+step),(x,d[1]-step))
        low,high = sorted((b,c),key=lambda pt:pt[0])
        line([low,(high[0]+1/s,low[1])],.14)
        marker(low,0,atan2(high[1]-low[1],high[0]-low[0]),min(dist(b,c)*.45,8/s))
    a,b = map(min,zip(*points))
    c,d = map(max,zip(*points))
    return paths,[a,b,c,d]


def profiles(solid,scale,center,baseline,available):
    """Compactly arrange actual-size constructions above the isometric."""
    shapes,blocked = _rings(solid)
    slants = _slants(solid,blocked)
    for spec in sorted(slants,key=lambda r:(r['type']=='slope',-dist(*r['poly'][:2]))):
        if min(max(a)-min(a) for a in zip(*spec['poly']))*scale>=3.:
            shapes.append(spec)
    if not shapes:
        return [],None,[]
    if len(shapes)>32:
        raise ValueError('待构造的辅助轮廓超过 32 个，先选择简化实体或手工指定辅助线')
    gap = 8.
    lines = []
    for name,spec in enumerate(shapes,1):
        ink,(x,y,u,v) = _sheet(spec,scale)
        width = u-x
        if not lines or lines[-1][0]+gap+width>available:
            lines.append([0.,0.,[]])
        row = lines[-1]
        row[0] += width+(gap if row[2] else 0.)
        row[1] = max(row[1],v-y)
        row[2].append((width,ink,x,v,name))
    out = ['<g id="profiles" stroke="#4e6274">']
    width = max(row[0] for row in lines)
    foot = baseline
    for span,h,items in lines:
        t = center-span/2
        for w,ink,x,y,n in items:
            out.append(f'<g id="profile-{n}" transform="translate({t-x:.6f} {foot-y:.6f})">')
            out.extend(ink)
            out.append('</g>')
            t += w+gap
        foot -= h+gap
    out.append('</g>')
    return out,[center-width/2,foot+gap,center+width/2,baseline],shapes
