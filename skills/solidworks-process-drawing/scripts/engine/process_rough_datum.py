"""First-setup datum history and fixed circular pad footprints on named stock planes."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_fixture import vector


def _rectangle(value, label):
    require(isinstance(value, list) and len(value) == 2, f'{label} 需要两个方向的坐标范围')
    return tuple(bounds(interval) for interval in value)


def _squared_distance(point, zone):
    return sum(max(lo-x, x-hi, 0)**2 for x, (lo, hi) in zip(point, zone))


def _support(name, end, spec, contacts):
    fields(spec, ('basis', 'plane_at', 'area', 'avoid', 'pad_radius', 'center_error'))
    source = identifier(spec['basis'])
    height = number(spec['plane_at'])
    axis = 'XYZ'.index(end[1])
    indices = [j for j in range(3) if j != axis]
    area = _rectangle(spec['area'], name)
    require(all(hi > lo for lo, hi in area), f'{name} 毛坯支承区域须有面积')
    require(isinstance(spec['avoid'], dict), '须列明支承禁区或明确无禁区')
    zones = {identifier(k): _rectangle(value, k) for k, value in spec['avoid'].items()}
    radius, shift = number(spec['pad_radius']), number(spec['center_error'])
    require(radius > 0 and shift >= 0, '支承半径须为正，中心最大偏移不得为负')
    reach = radius + shift
    pads = []
    for index, item in enumerate(contacts, 1):
        if item['on'] != name:
            continue
        require('support' not in item, f'{name} 活动支承的扫过区域须另核')
        xyz, normal = vector(item['at'], 3), vector(item['normal'], 3)
        require(xyz[axis] == height and normal[axis] and all(not normal[j] for j in indices),
                f'{name} 第 {index} 个定位接触的位置或法向与毛坯面不一致')
        uv = tuple(xyz[j] for j in indices)
        margin = min(min(x-lo, hi-x) for x, (lo, hi) in zip(uv, area)) - reach
        require(margin >= 0, f'{name} 第 {index} 个支承可能越过已核实的实面边界')
        gaps = {}
        for label, blocked in zones.items():
            d2 = _squared_distance(uv, blocked)
            require(d2 > reach**2, f'{name} 第 {index} 个支承可能触及禁区 {label}')
            gaps[label] = pair([x-reach for x in sqrt_interval(d2)])
        pads.append(dict(contact=index, center=pair(uv), edge_margin=fmt(margin),
                         clearance_to_exclusions=gaps))
    require(pads, f'{name} 缺少固定定位接触，无法核对支承落点')
    return dict(basis=source, axes=['XYZ'[j] for j in indices], plane_at=fmt(height),
                pad_radius=fmt(radius), center_error=fmt(shift), reach=fmt(reach), pads=pads)


class RoughDatums:
    """A raw declaration expires on the first direct cut of the named plane."""
    def __init__(self, spec, stock, planes):
        fields(spec, ('features', 'repeat'))
        raw = spec['features']
        require(isinstance(raw, dict) and raw, '请列明来料中确认未经加工的定位平面及其依据')
        require(spec['repeat'] in ('flag', 'once_per_axis'), '须指定同方向重复粗定位的核对方式')
        self.policy = spec['repeat']
        self.raw = {}
        self.history = {}
        for feature, basis in raw.items():
            name = identifier(feature)
            require(name in planes and stock.get(name, {}).get('kind') == 'plane',
                    f'{name} 粗基准须为已指明外端方向的来料平面')
            self.raw[name] = (planes[name], identifier(basis))

    def check(self, op, row):
        require(row.get('profile') is None and 'reference_trace' in row,
                '毛坯面核对限常规平面工序，专用料型和局部支承须另核')
        refs = row['reference_trace']['uses']
        active = [u['feature'] for u in refs if u['role'] == 'locate'
                  and u['feature'] in self.raw and u['origin'] == 'stock']
        supports = op.get('rough_supports', {})
        if 'rough_supports' in op:
            require(isinstance(supports, dict) and supports and set(supports) == set(active),
                    '支承区域须与本序实际用作粗基准的未加工平面逐一对应')
        if not active:
            return
        reports, added = {}, {}
        for name in active:
            end, basis = self.raw[name]
            axis = end[1]
            prior = self.history.get(axis, [])
            if prior and self.policy == 'once_per_axis':
                raise ValueError(f"{axis} 向重复使用粗基准 {name}，此前工序 {prior[-1]['operation']}")
            report = dict(end=end, basis=basis, earlier_setups=list(prior),
                          repeated=bool(prior), footprint_checked=False)
            if supports:
                require('restraint' in row['fixture'], '毛坯支承区域须对应本序 restraint 实际触点')
                report['footprint'] = _support(name, end, supports[name], op['restraint']['contacts'])
                report['footprint_checked'] = True
            reports[name] = report
            added.setdefault(axis, []).append(name)
        # Multiple contacts and multiple cuts in a single setup are one use.
        for axis, features in added.items():
            self.history.setdefault(axis, []).append(dict(operation=row['id'], features=features))
        row['fixture']['rough_datums'] = dict(repeat_policy=self.policy, features=reports)
