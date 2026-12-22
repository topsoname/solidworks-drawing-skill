"""Nominal fixture geometry. No force, friction, stiffness or machine approval inferred."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval

MOTIONS = ('Tx', 'Ty', 'Tz', 'Rx', 'Ry', 'Rz')


def vector(values, n):
    require(isinstance(values, list) and len(values) == n, f'需要 {n} 个分量')
    return tuple(number(x) for x in values)


def _basis(rows):
    """Reduced row basis in the common part frame, independent of row order."""
    basis = {}
    for values in rows:
        row = list(map(Fraction, values))
        for col, v in sorted(basis.items()):
            if row[col]:
                row = [a - row[col]*b for a, b in zip(row, v)]
        pivot = next((j for j, value in enumerate(row) if value), None)
        if pivot is not None:
            new = [t / row[pivot] for t in row]
            for col, old in basis.items():
                if old[pivot]:
                    basis[col] = [a - old[pivot]*b for a, b in zip(old, new)]
            basis[pivot] = new
    return [basis[i] for i in sorted(basis)]


def _rank(rows):
    return len(_basis(rows))


def _held(basis):
    # A coordinate is held iff its unit row belongs to the space. In a reduced
    # basis its pivot row is then exactly that unit row.
    return [MOTIONS[row.index(1)] for row in basis if sum(map(bool, row)) == 1]


def _orthogonal(basis):
    """One null vector per free column of a reduced basis."""
    pivots = {next(i for i, a in enumerate(row) if a): row for row in basis}
    free = []
    for j in range(len(MOTIONS)):
        if j not in pivots:
            v = [0] * len(MOTIONS)
            v[j] = 1
            for i, row in pivots.items():
                v[i] = -row[j]
            free.append(v)
    return free


def _shared(left_free, right_free):
    """Rows enforced separately by both sides, including mixed motion components."""
    motions = _basis(left_free + right_free)
    if len(motions) == len(MOTIONS):
        return []
    return _basis(_orthogonal(motions))


def _equations(basis):
    return [{key: fmt(a) for key, a in zip(MOTIONS, row) if a} for row in basis]


def _diagnose(groups, bases, rank, held):
    """Find the effect of removing each entire group, and exact pair intersections."""
    total = sum(map(len, bases))
    count = sum(g['effective_rows'] for g in groups)
    suffix = [[] for _ in range(len(groups) + 1)]
    for i in reversed(range(len(groups))):
        suffix[i] = _basis(bases[i] + suffix[i+1])
    prefix = []
    overlaps, candidates = [], []
    for i, (g, basis) in enumerate(zip(groups, bases)):
        rest = _basis(prefix + suffix[i+1])
        prefix = _basis(prefix + basis)
        unique = rank - len(rest)
        shared = len(basis) - unique
        remaining = _held(rest)
        g.update(group=i+1, local_rank=len(basis), held=_held(basis),
                 unique_rank=unique, shared_rank=shared,
                 lost_if_removed=[m for m in held if m not in remaining],
                 shared_equations=[])
        if not shared:
            continue
        free = _orthogonal(basis)
        g['shared_equations'] = _equations(_shared(free, _orthogonal(rest)))
        for j, other in candidates:
            common = _shared(other, free)
            if common:
                overlaps.append(dict(groups=[j+1, i+1], rank=len(common),
                                     shared_components=_held(common),
                                     shared_equations=_equations(common)))
        candidates.append((i, free))
    return dict(constraint_groups=groups, overlaps=overlaps,
                within_group_dependencies=count-total,
                between_group_dependencies=total-rank)


def _movements(item):
    """Instantaneous support velocities represented at the common origin."""
    if isinstance(item, dict) and 'slide' in item:
        fields(item, ('slide',))
        direction = vector(item['slide'], 3)
        require(any(direction), '浮动支承滑动方向不能为零')
        return [(*direction, 0, 0, 0)]
    fields(item, ('pivot_mm', 'axes'))
    x, y, z = vector(item['pivot_mm'], 3)
    axes = item['axes']
    require(isinstance(axes, list) and 1 <= len(axes) <= 2,
            '摇摆支承须给同一支点处的一根或两根独立转轴')
    moves = []
    for axis in axes:
        a, b, c = vector(axis, 3)
        # A rotation w about p has origin velocity p cross w.
        moves.append((y*c-z*b, z*a-x*c, x*b-y*a, a, b, c))
    require(_rank(moves) == len(moves), '支承转轴不能为零或平行')
    return moves


def _eliminate(rows, moves, name):
    """Subtract the same physical support motion from each contact velocity."""
    k = len(moves)
    require(len(rows) > k, f'{name} 缺少共同起定位作用的接触点')
    matrix = [[-sum(x*y for x, y in zip(row, v)) for v in moves]+row for row in rows]
    for i in range(k):
        j = next((j for j in range(i, len(matrix)) if matrix[j][i]), None)
        require(j is not None, f'{name} 接触位置与所给浮动方向不能确定有效支承')
        matrix[i], matrix[j] = matrix[j], matrix[i]
        pivot = [x/matrix[i][i] for x in matrix[i]]
        for j in range(i+1, len(matrix)):
            if matrix[j][i]:
                matrix[j] = [x-matrix[j][i]*y for x, y in zip(matrix[j], pivot)]
    effective = [row[k:] for row in matrix[k:]]
    require(_rank(effective), f'{name} 未产生有效定位约束')
    return effective


def restraint(data, locate):
    """Check only the components required for this cut, at the supplied local origin."""
    fields(data, ('contacts', 'required'), ('floating',))
    contacts = data['contacts']
    required = data['required']
    require(isinstance(contacts, list) and contacts, '未给定位接触')
    require(isinstance(required, list) and required and all(x in MOTIONS for x in required),
            '需要明确本序必须限制的运动')
    require(len(required) == len(set(required)), '运动分量重复')
    floating = data.get('floating', {})
    require(isinstance(floating, dict) and (floating or 'floating' not in data),
            '浮动支承须以名称登记')
    groups = {identifier(name): [] for name in floating}
    fixed, named = {}, set()
    moving = {name: set() for name in groups}
    for contact in contacts:
        fields(contact, ('on', 'at', 'normal'), ('support',))
        feature = identifier(contact['on'])
        require(feature in locate, '接触点须落在已指定的定位要素上')
        named.add(feature)
        x, y, z = vector(contact['at'], 3)
        a, b, c = vector(contact['normal'], 3)
        require(a or b or c, '定位法向不能为零')
        # Normal velocity at p is n·v + (p × n)·omega.
        row = [a, b, c, y*c-z*b, z*a-x*c, x*b-y*a]
        if 'support' in contact:
            key = identifier(contact['support'])
            require(key in groups, f'未登记浮动支承 {key}')
            groups[key].append(row)
            moving[key].add(feature)
        else:
            fixed.setdefault(feature, []).append(row)
    require(named == set(locate), '部分定位要素无接触数据')
    details, records, bases = {}, [], []

    def register(features, support, physical, effective):
        records.append(dict(features=sorted(features), support=support, contacts=physical,
                            effective_rows=len(effective)))
        bases.append(_basis(effective))

    for feature, group in sorted(fixed.items()):
        register([feature], None, len(group), group)
    for name, group in sorted(groups.items()):
        moves = _movements(floating[name])
        effective = _eliminate(group, moves, name)
        register(moving[name], name, len(group), effective)
        details[name] = dict(contacts=len(group), free_components=len(moves),
                             local_rank=len(bases[-1]))
    basis = _basis(row for block in bases for row in block)
    rank, held = len(basis), _held(basis)
    missing = [key for key in required if key not in held]
    require(not missing, f'理想接触仍未限制所需运动 {missing}')
    count = sum(g['effective_rows'] for g in records)
    result = dict(rank=rank, held=held, dependent_contacts=count-rank,
                  assumption='nominal_closed_contacts',
                  **_diagnose(records, bases, rank, held))
    if details:
        result.update(floating=details, contact_count=len(contacts), effective_rows=count)
    return result


def check_fixed_locators(op, fixture):
    """Do not reuse a moving contact as a fixed pin or a fixed V-block reference."""
    if not fixture.get('restraint', {}).get('floating'):
        return
    moving = {p['on'] for p in op['restraint']['contacts'] if 'support' in p}
    fixed = {row['on'] for row in fixture.get('location_errors', {}).values()}
    fixed.update(s['shaft'] for s in op['steps'] if 'vee_setting' in s)
    if 'pins' in fixture:
        fixed.update(fixture['pins'][k] for k in ('round', 'diamond'))
    require(not moving.intersection(fixed), '浮动支承与固定销或固定定位误差模型的接触要素须分开核对')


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
    limit2 = sizes[1][0]**2 - 4*residual*(residual+land)
    if ds[1][1]**2 > limit2:
        why = (f'孔距偏差可能导致削边销圆弧带干涉，需让位 {fmt(residual)} mm，'
               f'有效带宽 {fmt(land)} mm')
        if limit2 > land**2:
            why += f'，理想相切直径范围 {pair(sqrt_interval(limit2))} mm'
        raise ValueError(why)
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
