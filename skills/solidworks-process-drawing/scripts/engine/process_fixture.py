"""Nominal fixture geometry. No force, friction, stiffness or machine approval inferred."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require

MOTIONS = ('Tx', 'Ty', 'Tz', 'Rx', 'Ry', 'Rz')


def vector(values, n):
    require(isinstance(values, list) and len(values) == n, f'需要 {n} 个分量')
    return tuple(number(x) for x in values)


def _rank(rows):
    """Rank of ideal, closed, frictionless normal contacts. All arithmetic is exact."""
    basis = {}
    for values in rows:
        row = list(map(Fraction, values))
        for col, v in sorted(basis.items()):
            if row[col]:
                row = [a - row[col]*b for a, b in zip(row, v)]
        pivot = next((j for j, value in enumerate(row) if value), None)
        if pivot is not None:
            basis[pivot] = [t / row[pivot] for t in row]
    return len(basis)


def restraint(data, locate):
    """Check only the components required for this cut, at the supplied local origin."""
    fields(data, ('contacts', 'required'))
    contacts = data['contacts']
    required = data['required']
    require(isinstance(contacts, list) and contacts, '未给定位接触')
    require(isinstance(required, list) and required and all(x in MOTIONS for x in required),
            '需要明确本序必须限制的运动')
    require(len(required) == len(set(required)), '运动分量重复')
    rows, named = [], set()
    for contact in contacts:
        fields(contact, ('on', 'at', 'normal'))
        feature = identifier(contact['on'])
        require(feature in locate, '接触点须落在已指定的定位要素上')
        named.add(feature)
        x, y, z = vector(contact['at'], 3)
        a, b, c = vector(contact['normal'], 3)
        require(a or b or c, '定位法向不能为零')
        # Normal velocity at p is n·v + (p × n)·omega.
        rows.append([a, b, c, y*c-z*b, z*a-x*c, x*b-y*a])
    require(named == set(locate), '部分定位要素无接触数据')
    rank = _rank(rows)
    held = []
    for i, motion in enumerate(MOTIONS):
        unit = [int(j == i) for j in range(6)]
        if _rank([*rows, unit]) == rank:
            held.append(motion)
    missing = [key for key in required if key not in held]
    require(not missing, f'理想接触仍未限制所需运动 {missing}')
    return dict(rank=rank, held=held, dependent_contacts=len(rows)-rank,
                assumption='nominal_closed_contacts')


def _pin_fit(spec, holes, nominal_squared):
    """Ideal circular lands. Angular play is a nominal-pitch estimate, not an acceptance test."""
    from math import atan, degrees, sqrt
    fields(spec, ('round_diameter', 'diamond_diameter', 'hole_pitch', 'pin_pitch', 'land_width'),
           ('max_axis_variation',))
    ds = [bounds(spec[k], True) for k in ('round_diameter', 'diamond_diameter')]
    sizes = [bounds(h['diameter'], True) for h in holes]
    hp, pp = bounds(spec['hole_pitch'], True), bounds(spec['pin_pitch'], True)
    require(hp[0]**2 <= nominal_squared <= hp[1]**2, '孔心坐标与孔距区间不一致')
    land = number(spec['land_width'])
    require(0 < land < ds[1][0], '削边销有效圆弧带宽无效')
    gaps = [(lo-high, hi-low) for (lo, hi), (low, high) in zip(sizes, ds)]
    require(all(g[0] >= 0 for g in gaps), '孔与销的极限直径可能产生过盈')
    mismatch = max(abs(hp[1]-pp[0]), abs(pp[1]-hp[0]))
    residual = max(0, mismatch - gaps[0][0]/2)
    # At a land endpoint, x = land/2. With offset u, squared distance from the
    # hole axis increases by u*land + u**2. Use the largest pin and smallest hole.
    require(ds[1][1]**2 + 4*residual*(residual+land) <= sizes[1][0]**2,
            '孔距偏差可能导致削边销圆弧带干涉')
    variation = gaps[0][1]
    if 'max_axis_variation' in spec:
        require(variation <= number(spec['max_axis_variation']), '圆销处轴心的全变动量超出本序限值')
    angle = degrees(atan(float(variation+gaps[1][1])/(2*sqrt(nominal_squared))))
    return dict(round_diametral_gap=pair(gaps[0]), diamond_diametral_gap=pair(gaps[1]),
                max_pitch_mismatch=fmt(mismatch), residual_at_diamond=fmt(residual),
                max_round_axis_offset=fmt(variation/2), round_axis_variation=fmt(variation),
                one_side_angle_deg_estimate=angle, total_angle_deg_estimate=2*angle,
                assumption='free_round_pin_and_ideal_circular_lands')


def round_diamond(data, locate, incoming):
    """Only apply to an explicitly selected round pin and relieved pin on one plane."""
    fields(data, ('round', 'diamond', 'relief'), ('fit',))
    a, b = identifier(data['round']), identifier(data['diamond'])
    require(a != b and a in locate and b in locate, '两销须对应不同的来料定位孔')
    holes = [incoming[n] for n in (a, b)]
    require(all(h.get('kind') == 'hole' and 'xy' in h for h in holes)
            and holes[0]['entry'] == holes[1]['entry'], '一圆一菱需要已核对的共面孔心')
    (x, y), (u, v) = [vector(h['xy'], 2) for h in holes]
    dx, dy = vector(data['relief'], 2)
    require((dx or dy) and (u != x or v != y), '孔距或让位方向为零')
    require((u-x)*dy == (v-y)*dx, '菱形销的让位方向应沿两孔中心连线')
    result = dict(round=a, diamond=b, parallel=True, clearance_checked=False)
    if 'fit' in data:
        require(all(h['end'] == 'through' and not {'thread', 'counterbore'}.intersection(h) for h in holes)
                and not any(obj.get('bore') in (a, b) for obj in incoming.values()),
                '复合层、盲孔或有槽的定位孔需另核对接触区')
        result.update(clearance_checked=True,
                      fit=_pin_fit(data['fit'], holes, (u-x)**2+(v-y)**2))
    return result
