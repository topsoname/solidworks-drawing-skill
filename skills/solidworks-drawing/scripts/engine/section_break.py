"""Partial orthographic sections of a single ordinary solid.

The break line is the edge of the *removed* material. Clipping it to the
outer silhouette would draw through ports. Clipping to just the section
plane would erase the wall in front of a closed cavity. Use the envelope
of the actual front volume to split a proposed break into open intervals,
then test material on the viewing ray inside each interval.
"""
from math import dist, fsum, pi, sin
from center_pattern import _crossings
from projection_frame import AXES
from projection_intervals import number, xy
from section_planes import sections, _bounds, Unclear
from section_linework import _retain
from step_sight import _project, _Rays
from study_views import strokes, path

_E = 1.e-6
_SIDES = {'left': (0,-1), 'right': (0,1), 'bottom': (1,-1), 'top': (1,1)}


def _guided(view,spec,bounds):
    """Generate a shallow S in an explicitly designated free band."""
    if not isinstance(spec,dict) or 'band' not in spec:
        return spec
    if (not isinstance(view,str) or view not in AXES or set(spec)!={'side','at','band'} or
            not isinstance(spec['side'],str) or spec['side'] not in _SIDES):
        raise ValueError('用范围或点列二选一指定局部剖边界')
    a,b = xy(spec['band'])
    n,_ = _SIDES[spec['side']]
    def span(i):
        d = AXES[view][i]
        return sorted(row[abs(d)-1]*(1 if d>0 else -1) for row in bounds)
    x0,x1 = span(n)
    if not x0 <= a < b <= x1 or b-a < 10*_E:
        raise ValueError('波浪线可调带须位于本视图范围内')
    y0,y1 = span(1-n)
    width = min(b-a,.3*(y1-y0))
    points = []
    for j in range(41):
        t = j/40.
        y = y0+(y1-y0)*t
        x = .5*(a+b)+width*(.66*(t-.5)+.09*sin(4*pi*t+.18))
        points.append([y,x] if n else [x,y])
    return dict(side=spec['side'],at=spec['at'],wave=points)


def _station(view,spec):
    if (view not in AXES or not isinstance(spec,dict) or set(spec)!={'side','at','wave'}
            or not isinstance(spec['side'],str) or spec['side'] not in _SIDES
            or not isinstance(spec['wave'],list) or len(spec['wave']) < 3):
        raise ValueError('局部剖需要基本视向、切深坐标、剖开侧和波浪线点列')
    at = number(spec['at'])
    pts = [list(xy(p)) for p in spec['wave']]
    n,sign = _SIDES[spec['side']]
    if pts[0][1-n] > pts[-1][1-n]:
        pts.reverse()
    if not all(b[1-n]-a[1-n] > _E for a,b in zip(pts,pts[1:])):
        raise ValueError('波浪线沿分隔方向应逐点前进')
    a,b = pts[0],pts[-1]
    if all(abs((q[0]-a[0])*(b[1]-a[1])-(q[1]-a[1])*(b[0]-a[0]))
           <= _E*dist(a,b) for q in pts[1:-1]):
        raise ValueError('直线不表示局部剖的波浪形分界')
    return at,n,sign,pts


def _ranges(pts, outlines, body, view):
    rays = _Rays(body)
    runs = []
    for a,b in zip(pts,pts[1:]):
        length = dist(a,b)
        unit = [(q-p)/length for p,q in zip(a,b)]
        def locate(t):
            return [x+y*t for x,y in zip(a,unit)]
        for edge in outlines:
            if 'a' not in edge or not edge['visible']:
                continue
            def offset(p):
                return (p[0]-a[0])*unit[1]-(p[1]-a[1])*unit[0]
            if max(abs(offset(edge[key])) for key in ('a','b')) < _E:
                raise Unclear('分界线与真实轮廓或其延长线重合，调整控制点')
        cuts = [0.]
        for t in sorted(_crossings(a, unit, outlines)):
            if cuts[-1]+_E < t < length-_E:
                cuts.append(t)
        cuts.append(length)
        for lo,hi in zip(cuts,cuts[1:]):
            # A seam or a tangent at a sample is not permission to draw.
            hit = rays.probe(view,locate((lo+hi)*.5))
            if hit['state']=='uncertain':
                raise Unclear('分界线取样落在轮廓或相切位置，调整分界线')
            present = bool(hit['material'])
            if not runs or runs[-1]['draw']!=present:
                runs.append(dict(draw=present,points=[locate(lo)],length_mm=0.))
            row = runs[-1]
            row['points'].append(locate(hi))
            row['length_mm'] += hi-lo
    return runs


def _prepare(solid,view,spec,original=None):
    check_linework=isinstance(spec,dict) and 'linework' in spec
    if check_linework:
        from section_linework import _input
        spec=dict(spec)
        shown=spec.pop('linework')
        _input(shown)
    bounds = _bounds(solid)
    at,n,sign,pts = _station(view,_guided(view,spec,bounds))
    def span(i):
        k = AXES[view][i]
        return sorted(row[abs(k)-1]*(1 if k>0 else -1) for row in bounds)
    low,high = span(1-n)
    if pts[0][1-n] > low+_E or pts[-1][1-n] < high-_E:
        raise Unclear('分界线须到达两侧，程序将裁去轮廓外的线段')
    if any(not span(n)[0]+_E < q[n] < span(n)[1]-_E for q in pts):
        raise Unclear('分界位置横向超出轮廓范围')
    sec, = sections(solid,view,[dict(id='break',kind='break',at=at)])
    if sec['status']!='planned' or not sec['regions']:
        raise Unclear(sec.get('reason','局部剖未得到可靠的材料截面'))
    opposite = next(v for v in AXES if AXES[v][2]==-AXES[view][2])
    removed = _retain(solid,opposite,at,bounds)
    remaining = _retain(solid,view,at,bounds)
    front,other_f = _project(removed,view)
    back,other_b = _project(remaining,view)
    if other_f or other_b:
        raise Unclear('局部剖存在未解析的轮廓，保留原图')
    runs = _ranges(pts, front, removed, view)
    if not any(q['draw'] for q in runs):
        raise Unclear('分界线完全落在空白位置')
    report = dict(status='resolved',side=spec['side'],at=at,
                  draw=[r['points'] for r in runs if r['draw']],
                  omit=[r['points'] for r in runs if not r['draw']],
                  drawn_mm=fsum(r['length_mm'] for r in runs if r['draw']),
                  removed_mm=fsum(r['length_mm'] for r in runs if not r['draw']))
    def boundary(direction):
        extension = span(n)[int(direction>0)]+10.*direction
        p,q = list(pts[-1]),list(pts[0])
        p[n]=q[n]=extension
        return pts+[p,q]
    rear=strokes(back)
    if check_linework:
        from section_break_edges import linework
        lines=linework(view,solid,original,shown,pts,n,sign,rear,sec['regions'])
        report['linework']=lines
        if lines.get('add') or any(c['status']!='agrees' for c in lines.get('checks',())):
            report['status']='review'
    return report,sec['regions'],rear,boundary(sign),boundary(-sign)


def trace(solid,view,spec,*,original=None):
    """Return only ink justified by actual removed material. Never edit CAD."""
    try:
        return _prepare(solid,view,spec,original)[0]
    except (RuntimeError,Unclear) as exc:
        return dict(status='review',reason=str(exc),draw=[],omit=[])


def _polyline(points,k):
    return 'M'+'L'.join(f'{x*k:.7f} {-y*k:.7f}' for x,y in points)


def _ring(ring,k):
    if 'radius' in ring:
        return path(dict(ring,start_rad=0.,sweep_rad=2*pi),k)+'Z'
    segments = ring['edges']
    result = _polyline([segments[0]['a']],k)
    for edge in segments:
        if 'semi_major' in edge:
            from math import ceil,degrees
            from projected_ellipse import point
            width=edge['sweep_rad']
            n=max(1,ceil(abs(width)/pi))
            a,b=edge['semi_major']*k,edge['semi_minor']*k
            phi=-degrees(edge['rotation_rad'])
            for i in range(1,n+1):
                x,y=point(edge,edge['start_rad']+width*i/n)
                result+=f'A{a:.7f} {b:.7f} {phi:.8f} 0 {int(width<0)} {x*k:.7f} {-y*k:.7f}'
            continue
        if 'radius' in edge:
            r = edge['radius']*k
            theta = edge['sweep_rad']
            result += f'A{r:.7f} {r:.7f} 0 {int(abs(theta)>pi)} {int(theta<0)} '
        else:
            result += 'L'
        x,y = edge['b']
        result += f'{k*x:.7f} {-k*y:.7f}'
    return result+'Z'


def overlay(solid,view,spec,k,unsectioned):
    """Place the section and external outline in complementary clip regions."""
    try:
        result,regions,back,opened,kept = _prepare(solid,view,spec)
    except (RuntimeError,Unclear) as exc:
        raise ValueError(str(exc)) from exc
    ink = ['<defs>']
    for name,pts in (('local',opened),('outer',kept)):
        ink.append(f'<clipPath id="{name}-{view}"><path d="{_polyline(pts,k)}Z"/></clipPath>')
    ink.append(f'<pattern id="hatch-{view}" patternUnits="userSpaceOnUse" width="2.8" height="2.8" '
               'patternTransform="rotate(-45)"><path d="M.1 0V2.8" stroke-width=".17"/></pattern></defs>')
    ink.append(f'<g clip-path="url(#outer-{view})">')
    ink.extend(p for p in unsectioned if 'class="visible"' in p)
    ink.append(f'</g><g clip-path="url(#local-{view})">')
    for patch in regions:
        d = ''.join(_ring(r,k) for r in (patch['outer'],*patch['openings']))
        ink.append(f'<path d="{d}" fill-rule="evenodd" fill="url(#hatch-{view})" stroke="none"/>')
    ink.extend(f'<path d="{path(e,k)}" stroke-width=".45" class="section-visible"/>'
               for e in back if e['visible'])
    ink.append('</g>')
    ink.extend(f'<path class="break-line" d="{_polyline(row,k)}" stroke-width=".19"/>'
               for row in result['draw'])
    ink.extend(p for p in unsectioned if 'class="axis"' in p)
    return result,ink
