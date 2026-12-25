"""Preserve each controlled distance when identical annular widths share a label."""
from process_chain import require
from process_diameter_groups import collar_runs, groove_runs, equal_floors


def _runs(profile,walls):
    """Identify the full row before testing uniformity of its widths.

    Do not select just the matching middle of a non-uniform run, nor
    bypass an explicit control by reinterpreting a groove as a collar.
    """
    options=[]
    for lands,bases in groove_runs(profile):
        if len(bases)>1:
            options.append((bases,[walls[f] for f in lands[1:-1]],'groove_width','land_width'))
    for feet,rings in collar_runs(profile):
        options.append((rings,feet[1:-1],'collar_width','gap_width'))
    used=set()
    for bases,between,feature,gap in sorted(options,key=lambda r:-len(r[0])):
        ids={s['wall_face'] for s in bases+between}
        if used.isdisjoint(ids):
            used.update(ids)
            yield bases,between,feature,gap


def groups(profile,controls,mode='auto',fixed=()):
    """Identify repeated groove widths and the intervening material.

    Work between the original station planes, never the ends of a fillet.
    Only direct adjacent distances on the same arm can share the notation.
    The origin, the first offset, overall length and both end lands stay put.
    """
    require(mode in ('auto','individual'),'未知的重复槽宽标注方式')
    if mode=='individual' or profile['has_internal']:
        return []
    order={tuple(r['faces']):i for i,r in enumerate(controls) if r['role']=='shoulder'}
    fixed=set(fixed)
    walls={p['wall_face']:p for p in profile['segments'] if 'wall_face' in p}
    labels=[]
    for bases,between,feature,gap in _runs(profile,walls):
        # A run spans one continuous section of one controlled chain.
        # Do not merge sums from a common datum with physical widths.
        run=bases+between
        keys=[tuple(m['planes']) for m in run]
        if not all(k in order for k in keys):
            continue
        steps=sorted(order[k] for k in keys)
        if (steps[-1]-steps[0]+1!=len(steps) or
                len({controls[i]['group']for i in steps})!=1):
            continue
        if len(list(equal_floors(bases,'span')))!=1:
            continue
        # A nonuniform gap must be identifiable individually. Prefer the
        # original continuous chain over scattered identical labels.
        if len(list(equal_floors(between,'span')))!=1:
            continue
        if any(s['wall_face'] in fixed for s in run):
            continue
        for role,items in ((feature,bases),(gap,between)):
            if len(items)<2:
                continue
            ordered=sorted(items,key=lambda m:order[tuple(m['planes'])])
            pairs=[m['planes'] for m in ordered]
            vals=[controls[order[tuple(k)]]for k in pairs]
            require(all(c['value_mm']==m['span'] and c['ends']==m['ends'] for
                        c,m in zip(vals,ordered)),'重复段宽没有量到实际的两侧台肩')
            labels.append(dict(kind=role,quantity=len(pairs),pairs=pairs,
                       walls=[m['wall_face'] for m in ordered],value_mm=ordered[0]['span']))
    pairs=[tuple(pair) for r in labels for pair in r['pairs']]
    require(len(pairs)==len(set(pairs)),'同一轴肩跨度重复合标')
    return labels


def printed(controls,labels):
    """Keep the representative next to the origin, in the reading direction."""
    index={tuple(p):g for g in labels for p in g['pairs']}
    count=0
    for row in controls:
        group=index.get(tuple(row['faces']))
        if group is None:
            count+=1
            yield row
        elif group['pairs'][0]==row['faces']:
            count+=len(group['pairs'])
            yield dict(row,quantity=group['quantity'],relation=group['kind'],
                       prefix=str(group['quantity'])+'×',station_pairs=group['pairs'])
    require(count==len(controls),'有轴向控制量未标或重复')


def width_text(text):
    """One FangSong multiplication sign occupies two digit advances."""
    return len(text)+text.count('×')


def expand(row,size,plan):
    """Associate every reported member without inventing native witnesses.

    Virtual rows are explicitly identified by the representative's real
    face pair. They receive a separate variable in worst-case calculations.
    """
    n=size['quantity']
    if n==1:
        return [row]
    require(not row['reference'] and plan and size['kind']=='length'
            and all(abs(x)<.003 for x in row['paper_shift']),'合注段宽须为直接测量的控制尺寸')
    candidates=[g for g in plan.get('width_groups',[]) if g['pairs'][0]==row['faces']]
    require(len(candidates)==1,'没有对应这条数量标注的实际段宽或间隔')
    g=candidates[0]
    require(n==g['quantity']==len(g['pairs']) and
            abs(row['span']-g['value_mm'])<.00001,'合注段宽或数量与实体不符')
    controls={tuple(q['faces']):q for q in plan['axial']}
    result=[]
    for i,pair in enumerate(g['pairs']):
        direct=controls[tuple(pair)]
        require(direct['role']=='shoulder' and direct['value_mm']==g['value_mm'],
                '隐含重复跨度缺少本序的直接量取依据')
        if not i:
            result.append(dict(row,quantity=n,relation=g['kind'],station_pairs=g['pairs']))
        else:
            result.append(dict(row,faces=pair,ends=direct['ends'],source=g['kind'],
                          representative=row['faces'],paper_shift=[]))
    return result
