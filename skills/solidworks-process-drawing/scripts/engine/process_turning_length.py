"""Tie a named part-off state to the actual end faces of one rough turning view."""
from process_chain import bounds, fields, fmt, number, require
from process_parting import parting


def length_at_cut(spec, profile, dimensions, *, binding=None):
    """Compare the nominal model at the declared stage. Tool Z and model axis can differ."""
    fields(spec, ('axial','state','free_end'), ('cut_length','kerf'))
    state = spec['state']
    require(state in ('cut','faced'), '请指定本序是刚切下还是已修切断端')
    axis = 'XYZ'[profile['axis']]
    free = spec['free_end']
    require(free in ('-'+axis, '+'+axis), '自由端须对应当前工序模型回转轴上的一个外端')
    source = parting(dict(units='mm', **{k:v for k,v in spec.items() if k not in ('state','free_end')}))
    checks = list(source['checkpoints'])
    controls = [d for d in dimensions if d['role']=='overall']
    require(len(controls)==1, '须有唯一控制两外端的总长尺寸')
    op, = controls
    ends = profile['axial_limits']
    require(ends==op['ends'] and len(op['faces'])==2, '总长没有量到实际两个外端')
    stations = {row['face']:row for row in profile['profile'] if row['kind']==4001}
    for j, face in enumerate(op['faces']):
        row = stations[face]
        require(row['side']==2*j-1 and row['start'][0]==row['stop'][0]==ends[j],
                '自由端或切断端没有对应实际外端平面')
    length = number(round(ends[1]-ends[0],7))
    require(length==number(op['value_mm']), '工序总长与实测轴向跨度不一致')
    i = int(free[0]=='+')
    result = dict(source=source, state=state, free_end=free, free_face=op['faces'][i],
                  opposite_face=op['faces'][1-i], overall_mm=fmt(length),
                  scope='nominal_overall', checkpoints=checks, released=False)
    key = 'cut_length' if state=='cut' else 'after_facing'
    if key in source:
        result['stage_range_mm'] = source[key]
        a,b = bounds(source[key])
        if not a <= length <= b:
            other = source.get('after_facing' if state=='cut' else 'cut_length')
            message = '本序两端实测总长不在所给切断或修端范围内'
            if other and bounds(other)[0] <= length <= bounds(other)[1]:
                message = '当前模型总长符合另一道工序，请核实切断与修端的先后状态'
            checks.append(dict(kind='stage_length', detail=message, measured_mm=fmt(length),
                               expected_mm=source[key], faces=op['faces']))
    elif not checks:
        checks.append(dict(kind='missing_stage_length', detail='缺少修端后的控长要求'))
    if binding is not None:
        overall = [b for b in binding if b['operation']['role']=='overall']
        require(len(overall)==1 and overall[0]['operation']==op and overall[0]['name'],
                '没有可追到两外端的原生总长')
        view = overall[0]['view']
        require(isinstance(view,str) and view.strip(), '总长缺少目标视图')
        result.update(name=overall[0]['name'], view=view)
    return dict(result, complete=not checks)
