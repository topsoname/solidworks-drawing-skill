"""Trace a size-only reserve shortfall to the dimensions and physical surfaces.

The rough controls vary independently except for a control shared by two
paths. The finished model stays nominal. Translating the finished model by
dx changes a plane reserve by -normal*dx. These are sensitivity checks,
never manufacturing capability, tolerances or permission to issue a print.
"""
from process_chain import fields, fmt, number, pair, require


def validate_policy(spec):
    fields(spec, ('basis','anchor_mm'), ('anchor_face',))
    require(spec['basis']=='size_limits','仅支持按指定端面复核尺寸极限下的留量')
    number(spec['anchor_mm'])
    if 'anchor_face' in spec:
        require(type(spec['anchor_face']) is int,'需要本次采集的端面编号')


def validate_anchor(spec, profile):
    axial = [dict(anchor_face=p['face'],anchor_mm=p['start'][0])
             for p in profile['profile'] if p['kind']==4001]
    _selection(axial,spec)


def _selection(axial, spec):
    if spec is None:
        return axial
    validate_policy(spec)
    pick = [a for a in axial if number(a['anchor_mm'])==number(spec['anchor_mm'])
            and a['anchor_face']==spec.get('anchor_face',a['anchor_face'])]
    require(len(pick)==1,'起算端面与实面记录不符或不唯一')
    return pick


def _part(row):
    return {key:row[key] for key in ('face','station_mm','product_station_mm','normal')}


def _plane_floor(anchor, normal):
    candidates = [p for p in anchor['planes'] if p['normal']==normal]
    if not candidates:
        return None, []
    low = min(number(p['range_mm'][0]) for p in candidates)
    return low, [_part(p) for p in candidates if number(p['range_mm'][0])==low]


def _fixed(anchor, target):
    """Each limiting plane may occur on a different piece.

    A *single* adjustment for all pieces is possible on the planes alone
    iff target - min(negative) <= min(positive) - target.
    """
    a,neg = _plane_floor(anchor,-1)
    b,pos = _plane_floor(anchor,1)
    require(neg and pos,'有效的轴向比较需要两向实体端面')
    lo,hi = target-a,b-target
    return dict(anchor_mm=anchor['anchor_mm'], anchor_face=anchor['anchor_face'],
                negative_mm=fmt(a),positive_mm=fmt(b),negative=neg,positive=pos,
                at_origin_meets=min(a,b)>=target,
                fixed_shift_window_mm=pair((lo,hi)) if lo<=hi else None,
                best_fixed_plane_floor_mm=fmt((a+b)/2))


def _evaluate(row, sizes):
    return number(row['fixed_mm'])+sum(number(c)*sizes[k] for k,c in row['coefficients'].items())


def _joint(weak, axial, keys, target):
    """Replay the two opposing faces on ONE adverse size combination.

    Repeated widths keep independent tokens. Controls cancelled in the
    signed sum are held at nominal, never independently set to both limits.
    """
    chain = weak['sum']
    values = {k:number(row['printed_mm']) for k,row in keys.items()}
    require(set(chain['coefficients'])<=set(values),'对向端面存在未识别的轴向尺寸')
    terms = []
    for k,coeff in chain['coefficients'].items():
        row = keys[k]
        values[k] = number(chain['limiting_sizes_mm'][k])
        terms.append(dict(key=k,name=row['name'],faces=row['faces'],ends=row['ends'],
                          nominal_mm=row['printed_mm'],value_mm=fmt(values[k]),coefficient=coeff))
    terms.sort(key=lambda t:(t['ends'],t['key']))
    low = number(chain['range_mm'][0])
    require(_evaluate(chain,values)==low==2*number(weak['best_shared_upper_bound_mm']),
            '对向端面的余量和与尺寸极限组合不符')
    replay = []
    for anchor in axial:
        lookup = {p['face']:p for p in anchor['planes']}
        a,b = (lookup[weak[s+'_face']] for s in ('negative','positive'))
        x,y = _evaluate(a,values),_evaluate(b,values)
        require(a['normal']==-1 and b['normal']==1 and x+y==low,
                '同一组尺寸在两个实面上的余量反算不符')
        replay.append(dict(anchor_mm=anchor['anchor_mm'],anchor_face=anchor['anchor_face'],
                           negative_mm=fmt(x),positive_mm=fmt(y)))
    return dict(negative=_part(a),positive=_part(b),terms=terms,replay=replay,
                sum_mm=fmt(low),required_sum_mm=fmt(2*target),nominal_sum_mm=chain['nominal_mm'],
                fixed_mm=chain['fixed_mm'],per_side_upper_bound_mm=fmt(low/2),
                short_by_mm=fmt(max(0,2*target-low)))


def _cylinder(row, target):
    sign = 1 if row['side']=='outer' else -1
    finish = number(row['finished_diameter_mm'])
    adverse = number(row['limiting_sizes_mm'][row['name']])
    low = number(row['range_mm'][0])
    require((adverse-finish)*sign==low*2,'单边余量与直径偏差方向不符')
    return dict(name=row['name'],face=row['face'],side=row['side'],
                nominal_mm=row['nominal_mm'],diameter_mm=row['diameter_mm'],
                finished_diameter_mm=fmt(finish),adverse_diameter_mm=fmt(adverse),
                boundary_mm=fmt(finish+2*sign*target),boundary='min' if sign>0 else 'max',
                lower_mm=fmt(low),short_by_mm=fmt(max(0,target-low)))


def _taper(row, axial, target):
    """A frozen shoulder check can reveal a risk but cannot clear a root."""
    result = dict(name=row['name'],face=row['face'],nominal_mm=row['nominal_mm'],
                  diameter_mm=row['diameter_mm'],fixed_lower_mm=row['fixed_shoulders_and_radius_mm'][0])
    if 'root' not in row:
        return dict(result,scope='fixed_shoulders_only',lower_mm=None,
                    below_target=number(result['fixed_lower_mm'])<target,unknown=True)
    refs = {a['anchor_face'] for a in axial}
    rows = [q for q in row['root']['limits'] if q['anchor_face'] in refs]
    require(len(refs)==len(rows) and {q['anchor_face'] for q in rows}==refs,
            '根部圆角极限缺少对应起算端面')
    valid = [q for q in rows if q['status']=='size_only']
    changed = [q['anchor_face'] for q in rows if q not in valid]
    low = min((number(q['radial_mm'][0]) for q in valid),default=None)
    worst = [dict(anchor_face=q['anchor_face'],anchor_mm=q['anchor_mm'],
                  station_mm=q['limiting_station_mm']) for q in valid if number(q['radial_mm'][0])==low]
    return dict(result,scope='root_and_shoulder',lower_mm=fmt(low) if low is not None else None,
                worst=worst,unsupported_anchors=changed,unknown=bool(changed),
                below_target=low is not None and low<target)


def review(answer, keys, required, policy=None):
    """Use only the checked physical spans and dimension chains from this drawing."""
    target = number(required)
    axial = _selection(answer['axial'],policy)
    require(target>=0 and axial and answer['opposing'] is not None,'缺少可复核的余量或端面')
    fixed = [_fixed(a,target) for a in axial]
    weak = answer['opposing']
    joint = _joint(weak,axial,keys,target)
    tied = [_joint(p,axial,keys,target) for p in weak.get('tied',())]
    require(all(p['sum_mm']==joint['sum_mm'] for p in tied),'并列的对向面余量和不相同')
    radial = [_cylinder(row,target) for row in answer['radial']]
    deferred = [_taper(row,axial,target) for row in answer['deferred']]
    attention = []

    def add(kind,names,detail,**context):
        attention.append(dict(check='stock',kind=kind,view=answer['view'],required_mm=fmt(target),
                              names=sorted(set(names)),detail=detail,**context))

    if number(joint['short_by_mm'])>0:
        cases = [joint,*tied]
        faces = sorted({p[s]['face'] for p in cases for s in ('negative','positive')})
        add('opposing_stock',[r['name'] for p in cases for r in p['terms']],
            f"{len(cases)} 对面分别取各自不利组合，余量和均为 {joint['sum_mm']} mm，"
            f"任意轴向平移后较小一侧至多 {joint['per_side_upper_bound_mm']} mm",
            faces=faces,witness=joint,tied=tied)
    elif any(not q['at_origin_meets'] for q in fixed):
        anchors = [q['anchor_face'] for q in fixed if not q['at_origin_meets']]
        anchor = min(axial,key=lambda a:number(a['minimum_mm']))
        worst = min(anchor['planes'],key=lambda p:number(p['range_mm'][0]))
        add('fixed_stock',[keys[k]['name'] for k in worst['coefficients']],
            f"按端面固定对位，最小单边余量可降到 {worst['range_mm'][0]} mm",
            anchor_faces=anchors,anchor_mm=anchor['anchor_mm'],anchor_face=anchor['anchor_face'],
            face=worst['face'],witness=worst)
    for side,title in (('inner','内孔取上限'),('outer','外圆取下限')):
        hits = [q for q in radial if q['side']==side and number(q['short_by_mm'])>0]
        if hits:
            floor = min(number(q['lower_mm']) for q in hits)
            add('diameter_stock',[q['name'] for q in hits],
                f'{title}，{len(hits)} 处单边余量低于目标，最薄 {fmt(floor)} mm',
                side=side,faces=[q['face'] for q in hits],witness=hits)
    for q in deferred:
        if q['unknown'] or q['below_target']:
            detail = ('根部极限尚未覆盖全部交接位置' if q['unknown'] else '根部余量下界低于目标')
            if q['scope']=='fixed_shoulders_only':
                detail = '只变直径时已低于目标' if q['below_target'] else '只变直径，未覆盖轴肩位置变化'
            add('deferred_stock',[q['name']],detail,face=q['face'],witness=q)
    return dict(basis='nominal' if policy is None else 'size_limits',
                scope=answer['scope'],required_mm=fmt(target),guaranteed=False,
                fixed=fixed,opposing=joint,tied=tied,radial=radial,deferred=deferred,
                attention=attention,attention_count=len(attention))
