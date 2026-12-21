"""A terminal, one-sided flat cut into a retained cylindrical journal (mm)."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval


def _chord(diameter, depth, leg, end):
    # Exactly the same D and h occur on both sides of the product. In particular,
    # D-h is the input itself if the dimension starts at the opposite generator.
    if depth <= leg:
        return 0
    return sqrt_interval(4*(depth-leg)*(diameter-depth-leg))[end]


def dimensions(diameter, length, leg, by, limits):
    """Exact extrema for a shallow cap. An absent section has zero chord."""
    d, D = diameter
    c, C = leg
    l, L = length
    a, b = limits
    if by == 'across':
        h, H = d-b, D-a
        k, K = a-D/2, b-d/2
    else:
        h, H = a, b
        a, b = d-H, D-h
        k, K = d/2-H, D/2-h
    require(h > 0 and k > 0, '铣扁必须实际去料并在所有极限下保留轴心')
    require(l > C, '需在倒角之后留出等宽铣扁段')
    # For fixed h<R both D and h increase the chord. For fixed across,
    # chord² = 4 (D-across-c)(across-c), decreasing in across when across>R.
    width = _chord(d, h, 0, 0), _chord(D, H, 0, 1)
    tip = _chord(d, h, C, 0), _chord(D, H, c, 1)
    gap = max(0, c-H), max(0, C-h)
    contacts = []
    if h < C:
        contacts.append('short')
    if h <= C and c <= H:
        contacts.append('tangent')
    if H > c:
        contacts.append('chord')
    return dict(depth=pair((h, H)), across=pair((a, b)), axis_distance=pair((k, K)),
                full_width=pair(width), end_width=pair(tip), end_gap=pair(gap),
                full_width_length=pair((l-C, L-c)), flat_length=pair((l-gap[1], L-gap[0])),
                end_contact=contacts)


def cut(bar, name, step, before, contacts, grip):
    fields(step, ('method', 'feature', 'source', 'end', 'normal', 'length'), ('depth', 'across'))
    source, end = identifier(step['source']), identifier(step['end'])
    require(name not in before, '铣扁平面须单独命名')
    require(source in bar.journals, '铣扁须给出实际外圆')
    wall = before[source]
    require(end in (bar.faces[0], bar.faces[-1]) and end in wall['ends'], '铣扁须从本段外端面起算')
    normal = step['normal']
    require(normal in ('+X', '-X', '+Y', '-Y', '+Z', '-Z') and normal[1] != bar.axis,
            '铣扁面法向须垂直于轴线并指定正负方向')
    require(('across' in step) != ('depth' in step), '对边剩余高度与铣深须选定一个控制尺寸')
    by = 'across' if 'across' in step else 'depth'
    length = bounds(step['length'], True)
    trims = wall.get('chamfers', {})
    other = next(x for x in wall['ends'] if x != end)
    remote = bounds(trims[other]['size'], True)[1] if other in trims else 0
    require(length[1]+remote < number(wall['length'][0]), '铣扁越过本段可用圆柱或没有保留整圆')
    edge = trims.get(end)
    leg = bounds(edge['size'], True) if edge else (0, 0)
    geom = dimensions(bar.diameters[source], length, leg, by, bounds(step[by], True))
    require(end not in contacts and (not edge or edge['feature'] not in contacts),
            '切入端面或倒角与本次定位夹紧重叠，需另核接触范围')
    require(source not in contacts or grip and grip['feature'] == source,
            '夹持或定位同一轴段时须指定保留的外夹接触带')
    result = dict(kind='end_flat', source=source, end=end, normal=normal,
                  length=pair(length), controlled=by, **geom)
    if edge:
        result['chamfer'] = edge['feature']
    if bar.bore:
        offset = sum(bar.offsets[source].values(), bar.bore_offset)
        residual = number(geom['axis_distance'][0]) - bar.inside[1]/2 - offset
        require(residual > 0 and residual >= bar.minimum, '铣扁后通孔剩余壁厚不足')
        result['bore_wall'] = dict(minimum=fmt(residual), max_offset=fmt(offset))
    bar.flat = name, result
    return dict(source=source, end=end, normal=normal, length=result['length'],
                controlled=by, limits=result[by])
