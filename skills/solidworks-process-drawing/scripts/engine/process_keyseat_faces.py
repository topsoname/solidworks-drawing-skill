"""Validate the surviving faces of a straight axial keyseat before sectioning."""
from dataclasses import dataclass
from math import asin, dist, isclose, pi, sqrt

from process_chain import require
from process_compare import AXES, EPS, _read, geometry_signature
from process_edge_projection import project_point
from process_projection import frames, vector


@dataclass(frozen=True)
class Key:
    source: dict
    origin: tuple
    basis: tuple
    axis: str
    radial: str
    span: tuple
    outside: float
    bore: float
    internal: bool
    half: float
    floor: float

    @property
    def radius(self):
        return self.bore if self.internal else self.outside

    @property
    def mouth(self):
        # The junction with the surviving arc lies below the nominal tangent.
        return sqrt((self.radius-self.half)*(self.radius+self.half))

    @property
    def end_area(self):
        r, b = self.radius, self.half
        sector = r*r*asin(b/r)
        strip = b*self.mouth+sector
        removed = 2*b*self.floor-strip if self.internal else strip-2*b*self.floor
        return pi*(self.outside**2-self.bore**2)-removed

    @property
    def axes(self):
        return ('+'+self.axis, self.radial, self.basis[2])

    def point(self, u, v=0., w=0.):
        # u is axial, v is measured from the axis toward the slot, w toward the eye.
        return [o+u*i+v*j+w*k for o, i, j, k in zip(self.origin, *map(vector, self.axes))]


def _identify(report, setup):
    info, _, cylinders = _read(report)
    require(not info['unsupported_faces'] and not info['source_issues'] and
            not report['holes'] and not report.get('wizards'), '需无附加孔记录或异常的整段键槽件')
    outer = [r for r in cylinders if r['side'] == 'outer']
    inner = [r for r in cylinders if r['side'] == 'inner']
    incomplete = [r for r in cylinders if not r['complete']]
    require(len(outer) == len(incomplete) == 1 and len(inner) <= 1
            and 'keyseat_candidate' in incomplete[0], '需要同轴等径件及一条居中的贯通矩形键槽')
    main, = outer
    slot = incomplete[0]['keyseat_candidate']
    axis, radial = main['axis'], slot['direction']
    basis = frames(setup)['F']
    require(basis[2][1] not in (axis, radial[1]), '视向须沿槽宽方向，让剖切面通过轴线和槽底中线')
    if inner:
        hole, = inner
        require(hole['axis'] == axis and dist(hole['span'], main['span']) <= EPS and
                dist(hole['center'], main['center']) <= EPS, '键槽件孔与外圆须同心、贯通且无台阶')
    origin = main['center'][:]
    origin.insert(AXES.index(axis), 0.)
    src = {k: info[k] for k in ('model_digest', 'config', 'geometry_signature')}
    key = Key(src, tuple(origin), tuple(basis), axis, radial, tuple(main['span']),
              main['diameter']/2, inner[0]['diameter']/2 if inner else 0.,
              incomplete[0]['side'] == 'inner', slot['width']/2, slot['axis_to_floor'])
    require(EPS < key.half < key.radius-EPS and key.span[1]-key.span[0] > EPS,
            '键槽宽度或长度退化')
    if key.internal:
        require(key.bore+EPS < key.floor and
                key.floor**2+key.half**2 < (key.outside-EPS)**2, '孔槽底或角部已接近外圆')
    else:
        require(key.bore+EPS < key.floor < key.mouth-EPS, '轴槽底接近内孔或槽侧未保留')
    return key


def _planes(key, report):
    """Check every end, wall and floor independently of face enumeration."""
    faces = [f for f in report['faces'] if f['code'][0] == 4001]
    cylinders = [f for f in report['faces'] if f['code'][0] == 4002]
    require(len(faces) == 5 and len(cylinders) == 1+bool(key.bore)
            and len(report['faces']) == len(faces)+len(cylinders), '键槽件存在多余或缺失的实面')
    result = {'bore' if row['rev'] else 'outside': geometry_signature([row]) for row in cylinders}
    a, b = key.span
    length = b-a
    r, q, m, f = key.outside, key.half, key.mouth, key.floor

    def matches(face, normal, area, limits):
        box = face['code'][2]
        points = [project_point([v-c for v, c in zip(p, key.origin)], key.axes)
                  for p in (box[:3], box[3:])]
        return (dist(project_point(face['props'], key.axes), normal) < 1e-7 and
                isclose(face['code'][1], area, abs_tol=.0001, rel_tol=1e-6) and
                all(abs(p-t) <= EPS for pair, interval in zip(zip(*points), limits)
                    for p, t in zip(sorted(pair), interval)))

    def take(label, normal, area, *limits):
        hits = [face for face in faces if matches(face, normal, area, limits)]
        require(len(hits) == 1, '实面法向、面积或边界不符 '+label)
        result[label] = geometry_signature(hits)
        faces.remove(hits[0])

    for name, station, sign in (('low', a, -1), ('high', b, 1)):
        take(name, (sign, 0, 0), key.end_area, (station, station),
             (-r, r if key.internal else m), (-r, r))
    take('floor', (0, -1 if key.internal else 1, 0), 2*q*length,
         key.span, (f, f), (-q, q))
    for name, sign in (('near', 1), ('rear', -1)):
        take(name, (0, 0, -sign), abs(m-f)*length,
             key.span, sorted((m, f)), (sign*q, sign*q))
    return result


def recognize(report, setup):
    key = _identify(report, setup)
    return key, _planes(key, report)
