"""Compact two-axis controls on a pierced or stepped U-slot plate."""
from process_chain import require
from process_plate_centers import plate_marks
from process_plate_corridors import _items, _obstructions, chains, separations, shift_width
from process_slot_layout import (_axis, _clear, _crowded, _linear, _ref, _rim,
                                 _thickness, _xy)
from process_slot_targets import project


def _nearest(stock, group, view, k, level):
    def gap(key):
        return abs(project(stock['front'][key]['center'],view)[1-k]-level)
    ordered = sorted(group,key=gap)
    require(ordered and (len(ordered)==1 or gap(ordered[1])-gap(ordered[0])>.0001),
            '无法确定应指向的最近一排孔槽')
    return ordered[0]


def _location(spec, stock, shape, view, level, style):
    axis = spec['axis']
    k = view['axes'].index(axis)
    refs, rims = [], []
    for x,group in zip(spec['ends'],spec['candidates'],strict=True):
        if group:
            rim = _nearest(stock,group,view,k,level)
            rims.append(rim)
            refs.append(_ref(rim))
        else:
            refs.append(_rim(stock,shape,axis,x,view,level))
    ends = [_axis(view,axis,x)[1] for x in spec['ends']]
    return dict(_linear(spec,view,refs,ends,level,style),rims=rims)


def _paper_sign(view, axis, sign):
    k = view['axes'].index(axis)
    return sign if view['transform'][3*axis+k] > 0 else -sign


def _preferred(spec, stock, shape, view, mouth, body):
    """A shared slot row reads from the mouth. Other rows use the closer rim."""
    rims = spec['candidates'][1]
    if any(s['arc'] in rims for s in shape['slots']):
        return mouth
    j = 1-view['axes'].index(spec['axis'])
    pts = [project(stock['front'][key]['center'],view)[j] for key in rims]
    return -1 if min(pts)-body[j] < body[j+2]-max(pts) else 1


def _fixed(stock,shape,view,scheme,style,body,chain_side):
    u,v = shape['across'],shape['depth']
    mouth = _paper_sign(view,v,1 if shape['slots'][0]['opening'][0]=='+' else -1)
    rows = []
    used = {(axis,side):0 for axis in (u,v) for side in (-1,1)}
    # The outer length is read past the short arm. Reserve one shelf for
    # the radius and through notes between the arm and the dimension line.
    used[v,-chain_side] = 1

    def next_level(axis,side, *, take=True):
        j = 1-view['axes'].index(axis)
        edge = body[j+2 if side>0 else j]
        level = edge+side*(style['first']+style['step']*used[axis,side])
        if take:
            used[axis,side] += 1
        return level

    for spec in scheme['controls']:
        if spec['role']!='width':
            continue
        i = spec['members'][0]
        slot = shape['slots'][i]
        ends = [_axis(view,u,slot['center'][u]+sgn*slot['radius'])[1] for sgn in (-1,1)]
        refs = [_ref(key) for key in slot['sides']]
        level = next_level(u,mouth)
        rows.append(dict(_linear(spec,view,refs,ends,level,style),slot=i,members=spec['members']))
    for axis in (u,v):
        specs = [s for s in scheme['controls'] if s['role'] in ('locate','spacing') and s['axis']==axis]
        if specs[0]['mode']=='chain':
            side = chain_side if axis==v else -mouth
            level = next_level(axis,side)
            rows.extend(chains(specs,stock,shape,scheme,view,level,style,body))
        else:
            features = _items(stock,scheme,view)
            k = view['axes'].index(axis)
            for spec in specs:
                preferred = chain_side if axis==v else _preferred(spec,stock,shape,view,mouth,body)
                for side in (preferred,-preferred):
                    level = next_level(axis,side,take=False)
                    trial = _location(spec,stock,shape,view,level,style)
                    if not any(_obstructions([trial],features,k)):
                        rows.append(trial)
                        used[axis,side] += 1
                        break
                else:
                    raise ValueError('两侧定位界线均穿过另一孔槽，应重新安排共同基准标注')
    for spec in sorted((q for q in scheme['controls'] if q['role'] in ('arm','overall')),
                       key=lambda q:q['role']):
        axis = spec['axis']
        if spec['role']=='arm':
            side = _paper_sign(view,u,spec['sign'])
        elif axis==u:
            side = min((-mouth,mouth),key=lambda x:used[axis,x])
        else:
            side = -chain_side
        level = next_level(axis,side)
        ends = [_axis(view,axis,x)[1] for x in spec['ends']]
        refs = [_rim(stock,shape,axis,x,view,level) for x in spec['ends']]
        rows.append(_linear(spec,view,refs,ends,level,style))
    shift_width(rows,_extensions(stock,view,rows),style)
    return rows


def _extensions(stock,main,fixed):
    """Trace candidate witnesses to their chosen rim, including the shorter arm."""
    lines = []
    for row in fixed:
        k = int(row['type']=='v')
        for ref in row['refs']:
            item = stock['front'][ref['edge']]
            points = [project(p,main) for p in item.get('segment') or [item['center']]]
            tip = min(row['tips'],key=lambda p:abs(p[k]-points[0][k]))
            if (len(points)==2 and min(p[1-k]for p in points)<tip[1-k]<
                    max(p[1-k] for p in points)):
                continue
            start = min(points,key=lambda p:abs(p[1-k]-tip[1-k]))
            end = tip[:]
            end[1-k] += 2. if tip[1-k]>start[1-k] else -2.
            lines.append((start,end))
    return lines


def arrange_plate(stock,shape,main,side,scheme,st,frame,blocked,rim,body,end):
    from process_plate_leaders import place_leaders
    u = shape['across']
    arms = shape['arms']
    best = -_paper_sign(main,u,arms[0]['sign']) if arms else 1
    faults = []
    for chain_side in (best,-best):
        try:
            fixed = _fixed(stock,shape,main,scheme,st,body,chain_side)
        except ValueError as exc:
            faults.append(str(exc))
            continue
        if _crowded(fixed) or any(not _clear(q['envelope'],frame,blocked+[end]) for q in fixed):
            continue
        witnesses = _extensions(stock,main,fixed)
        taken = blocked+[q['envelope'] for q in fixed]
        for flank in (-1,1):
            opts,symbols = _thickness(stock,shape,side,scheme,st,flank)
            thickness = next((q for q in opts if _clear(q['envelope'],frame,taken+[body])),None)
            if not thickness:
                continue
            reserved = taken+[thickness['envelope'],end]
            leaders = place_leaders(stock,shape,main,scheme,st,frame,reserved,rim,body,
                                    witnesses,chain_side,fixed)
            if leaders is not None:
                return dict(dimensions=fixed+leaders+[thickness],rim_mm=rim,
                            center_groups=plate_marks(main,scheme),skins=symbols,
                            splits=separations(scheme,fixed),
                            main_box=_xy(body),side_box=_xy(end))
    raise ValueError(faults[0] if faults else '板件孔槽尺寸、外形或引线空间不足')
