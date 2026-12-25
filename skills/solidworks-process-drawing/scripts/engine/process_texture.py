"""Read specified profile limits on one controlled face. No annotation or acceptance."""
from copy import deepcopy

from process_chain import fields, fmt, identifier, number, require


_CUT = ('face', 'grind_face', 'turn', 'turn_step', 'turn_groove', 'grind_od', 'mill_flat',
        'drill', 'enlarge', 'bore', 'ream', 'grind_id')
_SIDES = ('upper', 'lower')


def _symbol(item):
    """Read each limit separately under the explicitly named indication standard."""
    fields(item, ('standard', 'removal'), _SIDES)
    require(item['standard'] == 'GB/T 131-2006', '此处只核对 GB/T 131-2006 的指定标注，其他版次另核')
    require(item['removal'] in ('required', 'prohibited', 'unspecified'),
            '须按单面基本符号核实去料要求，不能用周围轮廓符号判定')
    limits = {}
    for side in _SIDES:
        if side not in item:
            continue
        raw = item[side]
        require(isinstance(raw, list) and len(raw) == 2, '极限应包含原参数代号及微米数值')
        code, value = identifier(raw[0]), number(raw[1])
        require(code in ('Ra', 'Ramax', 'Rz', 'Rzmax') and value > 0,
                '仅核对 Ra 或 Rz 及其 max 标识，极限值应为正')
        limits[side] = dict(symbol=code, parameter=code[:2], limit_um=fmt(value),
                            rule='maximum' if code.endswith('max') else '16_percent')
    require(limits, '未给表面结构极限')
    if len(limits) == 2:
        require(limits['lower']['parameter'] == limits['upper']['parameter'],
                '此检查只对同一参数的上下限，多个参数须分别核实')
        require(number(item['lower'][1]) <= number(item['upper'][1]), '表面结构下限大于上限')
    return dict(standard=item['standard'], removal=item['removal'], **limits)


def _check(name, spec, state, controls):
    fields(spec, ('basis', 'requirement'), ('copy',))
    basis = identifier(spec['basis'])
    require(name in controls, '目标须为本序实际加工面，保留面须回查形成该面的工序')
    face = state[name]
    require(face['kind'] in ('plane', 'shoulder', 'end_flat', 'journal', 'shaft', 'hole', 'through_bore'),
            '请分别核实不同加工表面')
    require(not {'thread', 'counterbore', 'intersects'}.intersection(face)
            and not any(v.get('shaft') == name or v.get('bore') == name for v in state.values()),
            '有复合层或键槽的面须另查范围')
    method = controls[name][-1]
    require(method in _CUT or method == 'coat', '面形成方式待核')
    mark = _symbol(spec['requirement'])
    if method in _CUT:
        require(mark['removal'] != 'prohibited', '本序切削与该面禁止去料要求冲突')
    else:
        require(mark['removal'] != 'required', '涂覆不能证明本序外层按去料要求形成，须区分基体和涂层')
    if 'copy' in spec:
        shown = spec['copy']
        fields(shown, ('feature', 'indication'))
        require(shown['feature'] == name, '转录指向另一加工面')
        read = _symbol(shown['indication'])
        for key in ('removal', *_SIDES):
            require(read.get(key) == mark.get(key), f'转录的 {key} 与工序依据不一致')
    return dict(feature=name, kind=face['kind'], basis=basis, method=method, requirement=mark,
                copy_checked='copy' in spec, annotation_verified=False, roughness_measured=False)


def plan(items, state, controls):
    require(isinstance(items, dict) and items, '请按加工面给出表面结构依据')
    result = {}
    for face, spec in items.items():
        name = identifier(face)
        try:
            result[name] = _check(name, spec, state, controls)
        except ValueError as exc:
            raise ValueError(f'{name} · {exc}') from exc
    return result


def bind(result, row):
    """Retain the matching plane or cylindrical wall from the verified outgoing model."""
    if 'surface_texture' not in row['fixture']:
        return
    records = {}
    for name, item in row['fixture']['surface_texture'].items():
        target = result['outgoing'].get(name, {})
        flat = item['kind'] in ('plane', 'shoulder', 'end_flat')
        if flat:
            require('coordinate' in target and ('normal' in target or 'end' in target),
                    f'{name} 读回缺少平面位置或方向')
        else:
            require({'diameter', 'axis', 'center'}.issubset(target),
                    f'{name} 读回缺少实际圆柱面')
        records[name] = dict(item, model_geometry=deepcopy(target))
    result['surface_texture'] = records
