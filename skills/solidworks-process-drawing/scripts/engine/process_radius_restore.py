"""Restore only the arrow property on a fully identified, generated radius group.

No insertion, substitution, inferred radius, or repair of an unrecognised
drawing. Changes are confined to the caller's registered copy in memory.
"""
from process_chain import require
from process_radius_check import _near


def recoverable(result,targets):
    """Require a real contact, a known opposite side and an exact previous plan."""
    if not targets or result.get('complete'):
        return []
    errors=result['checkpoints']
    try:
        if not any(q['kind']=='radius_arrow' for q in errors):
            return []
        if any(q['step']!='radii' or q['kind'] not in ('radius_direction','radius_arrow')
               for q in errors):
            return []
        checks=result['checks']
        verified=checks['radii']['verified']
        if len(errors)+len(verified)!=len(targets) or any(
                not v['complete'] for k,v in checks.items() if k!='radii'):
            return []
        faces=set()
        names=set()
        work=[]
        for q in [*verified,*errors]:
            if q['name'] in names or faces.intersection(q['members']):
                return []
            names.add(q['name'])
            faces.update(q['members'])
            p,=[p for p in targets if set(p['members'])==set(q['members'])]
            if (p['face']!=q['face'] or p['face'] not in p['members'] or
                    q['side']!=p['side'] or q['display']!=p['display'] or
                    not _near(q['position'],p['position']) or not _near(q['tip'],p['tip'],.002)):
                return []
            if 'kind' not in q:
                if q['arrow_side']!=p['arrow_side'] or not _near(q['tail'],p['tail'],.003):
                    return []
                continue
            if (q['view']!=checks['radii']['view'] or q['opposite_end'] is None or
                    type(p['arrow_side']) is not int or p['arrow_side']!=1-q['arrow_side'] or
                    not _near(q['opposite_end'],p['tail'],.003) or
                    not _near(q['elbow'],p['elbow'],.002) or
                    p['prefix']+'R'!=q['display'].split('R')[0]+'R'):
                return []
            work.append((q,p))
        return work
    except (KeyError,IndexError,TypeError,ValueError):
        return []


def restore(batch,radius,work,refresh,verify):
    """Check every reference before the first edit. Regenerate once for all marks."""
    from process_radius_native import _live, _attached, _metadata
    vw,view,data,active=_live(batch,radius)
    require(callable(refresh) and callable(verify) and len(batch.m.GetSheetNames)==1,
            '需要单张工序图的原生刷新及复核方法')
    require(abs(batch.m.Extension.GetUserPreferenceDouble(26,0)*1000-data['metrics']['tail'])<.001,
            '图纸外伸长度发生变化')
    staged=[]
    for issue,p in work:
        a,=[a for a in active if a.GetName==issue['name']]
        require(_attached(batch,vw,view,radius,data,a)==(p['face'],p['side']),
                '圆角关联已变，不能复原箭头')
        di=a.GetSpecificAnnotation
        before=di.ArrowSide
        require(before in (issue['arrow_side'],3),'圆角箭头状态改变')
        _metadata(a,dict(p,arrow_side=before),data)
        staged.append((a,di,before,p,issue))
    changes=[]
    def update():
        refresh(batch.m)
        batch.read()
    try:
        for a,di,old,p,q in staged:
            changes.append(dict(name=q['name'],view=q['view'],members=q['members'],
                                previous=old,drawn=q['arrow_side'],arrow_side=p['arrow_side']))
            di.ArrowSide=p['arrow_side']
        update()
        for a,di,old,p,q in staged:
            _metadata(a,p,data)
            require(_attached(batch,vw,view,radius,data,a)==(p['face'],p['side']),
                    '调整箭头后关联变化')
        after=verify()
        if after['complete']:
            return dict(after,corrected=changes)
    except Exception:
        for a,di,old,p,q in staged[:len(changes)]:
            di.ArrowSide=old
        update()
        raise
    for a,di,old,p,q in staged:
        di.ArrowSide=old
    update()
    original=verify()
    return dict(original,attempted=changes,unresolved=after['checkpoints'])
