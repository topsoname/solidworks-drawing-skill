"""Separate pilot limits, finished minor diameter and threaded-gauge records."""
from re import fullmatch

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _checks(record, kind, pilot, minor, mode):
    if kind == 'minor' and isinstance(record, dict) and 'range' in record:
        fields(record, ('instrument', 'range'))
        measured = bounds(record['range'], True)
        require(minor[0] <= measured[0] and measured[1] <= minor[1],
                '攻后小径读数范围未完全落入要求，须复核测量和判定依据')
        if mode == 'cut':
            require(measured[1] >= pilot[0], '实测小径小于全部切削底孔范围，需核实对应工件')
        else:
            require(measured[0] < pilot[1], '实测小径未体现挤压成形的牙顶，需核实对应工件')
        return dict(instrument=identifier(record['instrument']), range=pair(measured))
    fields(record, ('instrument', 'go_conforms', 'no_go_conforms'))
    label = '小径光滑塞规' if kind == 'minor' else '螺纹塞规'
    require(record['go_conforms'] is True, label+'通端未确认符合')
    require(record['no_go_conforms'] is True, label+'止端未确认符合')
    return dict(instrument=identifier(record['instrument']), go_conforms=True, no_go_conforms=True)


def _inspection(record, feature, size, tolerance, pilot, minor, mode):
    fields(record, ('feature', 'thread_size', 'thread_class', 'basis'), ('minor', 'thread'))
    require(record['feature'] == feature and record['thread_size'] == size
            and record['thread_class'] == tolerance, '检验记录的孔、螺纹规格或公差带不符')
    result = dict(feature=feature, thread_size=size, thread_class=tolerance,
                  basis=identifier(record['basis']))
    for kind in ('minor', 'thread'):
        if kind in record:
            result[kind] = _checks(record[kind], kind, pilot, minor, mode)
    require('minor' in result or 'thread' in result, '缺少小径或螺纹检验记录')
    return result


def _designation(size, tolerance, allowed, minor):
    if not size.upper().startswith('M'):
        return
    # Only a plausibility check. No pitch, class or workpiece limits are
    # inferred from a nominal diameter, and no tolerance table is embedded.
    metric = fullmatch(r'M([0-9]+(?:[.][0-9]+)?)(?:[xX×]([0-9]+(?:[.][0-9]+)?))?'
                       r'(?:-((?:[1-9][0-9]?[A-Za-z]{1,2}){1,2}))?(?:-[SNL])?(?:-LH)?', size)
    require(metric, '请核实普通公制螺纹规格和螺距')
    require(fullmatch(r'(?:[1-9][0-9]?[A-Z]{1,2}){1,2}', tolerance),
            '普通公制内螺纹公差带应使用大写字母')
    require(not metric[3] or metric[3] == tolerance, '规格与工件公差带不一致')
    require(metric[2] is None or number(metric[2]) > 0, '公制螺纹螺距无效')
    require(max(allowed[1], minor[1]) < number(metric[1]), '底孔或小径上限已达到公称大径')


def check(spec, feature, hole, travel=None):
    """All ranges come from the stated setup. Do not guess drill size from the pitch."""
    fields(spec, ('tool', 'basis', 'thread_size', 'thread_class', 'material', 'mode',
                  'pilot_limits', 'minor_limits', 'minor_basis'), ('inspection',))
    tool = identifier(spec['tool'])
    size = identifier(spec['thread_size'])
    tolerance = identifier(spec['thread_class'])
    mode = spec['mode']
    require(size == hole['thread']['size'], '底孔依据的螺纹规格与本工步不符')
    require(mode in ('cut', 'form'), '攻丝方式需指定切削或挤压')
    if travel is not None:
        require(mode == 'cut' and travel['tool'] == tool,
                '刀端行程只支持本工步同一支切削丝锥')
    pilot = bounds(hole['diameter'], True)
    allowed = bounds(spec['pilot_limits'], True)
    minor = bounds(spec['minor_limits'], True)
    require(allowed[0] <= pilot[0] and pilot[1] <= allowed[1],
            f'攻前底孔 {pair(pilot)} 未完全落入指定刀具的允许范围 {pair(allowed)}')
    _designation(size, tolerance, allowed, minor)
    if mode == 'cut':
        require(pilot[1] <= minor[1], '切削前底孔可能已大于成品小径上限')
    else:
        require(pilot[0] > minor[0], '挤压前底孔可能不大于成品小径下限，须核对挤压资料')
    report = dict(mode=mode, tool=tool, material=identifier(spec['material']),
                  thread_size=size, thread_class=tolerance, basis=identifier(spec['basis']),
                  minor_basis=identifier(spec['minor_basis']), pilot=pair(pilot),
                  pilot_limits=pair(allowed), minor_limits=pair(minor),
                  lower_margin=fmt(pilot[0]-allowed[0]), upper_margin=fmt(allowed[1]-pilot[1]),
                  released=False)
    checks = {}
    if 'inspection' in spec:
        checks = _inspection(spec['inspection'], feature, size, tolerance, pilot, minor, mode)
        report['inspection'] = checks
    report['unverified'] = [k for k in ('minor', 'thread') if k not in checks]
    return report
