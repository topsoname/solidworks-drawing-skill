"""Keep the same radial depth definition and optional traverse across a grind."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _basis(data):
    fields(data, ('kind', 'location', 'reference', 'scale', 'force_N', 'limit'))
    kind = identifier(data['kind'])
    require(kind in ('CHD', 'SHD', 'NHD'), '需明确有效层深种类，不能代用总层深或表面硬度')
    require(data['scale'] == 'HV', '当前仅核对给出实际试验力的维氏硬度曲线')
    force, limit = number(data['force_N']), number(data['limit'])
    require(force > 0 and limit > 0, '实际试验力及判定硬度须为正')
    return dict(kind=kind, scale='HV', force_N=fmt(force), limit=fmt(limit),
                location=identifier(data['location']), reference=identifier(data['reference']))


def _traverse(data, limit, interval):
    """Check one approved profile against its own interval, never replace that interval."""
    fields(data, ('specimen', 'points'), ('zero_correction', 'max_spacing'))
    raw = data['points']
    require(isinstance(raw, list) and len(raw) >= 2, '硬度曲线至少需要两个实际测点')
    correction = bounds(data.get('zero_correction', [0, 0]))
    spacing = None
    if 'max_spacing' in data:
        spacing = number(data['max_spacing'])
        require(spacing > 0, '深度步距上限须为正')
    points = []
    for row in raw:
        require(isinstance(row, list) and len(row) == 2, '各测点依次给出深度与硬度')
        x, h = map(number, row)
        require(x >= 0 and x+correction[0] >= 0 and h > 0, '测点深度或硬度无效')
        if points:
            step = x-points[-1][0]
            require(step > 0, '测点须从表面向内按深度严格递增')
            require(spacing is None or step <= spacing, '测点深度步距超过给定限制')
        points.append((x, h))

    # Values need not be strictly monotone. There must be one downward
    # crossing, bracketed by actual observations on both sides of the limit.
    require(points[0][1] > limit > points[-1][1], '判定硬度两侧须有实测点，不作外推')
    i = next(i for i, (_, h) in enumerate(points) if h <= limit)
    require(all(h < limit for _, h in points[i+1:]), '判定硬度处有平台、重复交点或回升，需复测')
    x0, h0 = points[i-1]
    x1, h1 = points[i]
    crossing = x0+(h0-limit)*(x1-x0)/(h0-h1)
    corrected = [crossing+delta for delta in correction]
    require(interval[0] <= corrected[0] and corrected[1] <= interval[1],
            f'截面曲线在零点修正后得 {pair(corrected)} mm，超出本阶段层深区间，需复核')
    values = dict(specimen=identifier(data['specimen']), points=[pair(p) for p in points],
                  bracket=[i, i+1], crossing=fmt(crossing), zero_correction=pair(correction),
                  corrected=pair(corrected), inspection_verified=False)
    if spacing is not None:
        values['max_spacing'] = fmt(spacing)
    return values


def read(value, check, name):
    """Legacy numeric limits are a dimensional proposal with no declared measurement basis."""
    if not isinstance(value, dict):
        return bounds(value, True), None
    fields(value, ('range', 'basis'), ('traverse',))
    interval = bounds(value['range'], True)
    basis = _basis(value['basis'])
    if 'traverse' in value:
        check[name] = _traverse(value['traverse'], number(basis['limit']), interval)
    return interval, basis
