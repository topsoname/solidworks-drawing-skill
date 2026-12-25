"""Conditional witnesses for complete faceted projections, kept apart from first answers."""
from projection_frame import AXES
from view_envelope import prepare


def _enabled(rows):
    return all('hidden' in t['lines'] and sum(map(len,t['lines'].values()))<=24
               for t in rows.values())


def search(rows,eps,*,one=False):
    """Short, bounded search. An empty set is inconclusive."""
    if not _enabled(rows):return []
    from projection_hulls import find as hulls
    from projection_panels import find as panels
    found={}
    from projection_cross_prisms import find as crossing
    from projection_layers import find as layers
    for find in (crossing,layers,hulls,panels):
        for m in find(rows,eps,cap=1 if one else 10):
            # Use the actual set of 3D creases, never a silhouette or volume.
            proof=m['proof']
            edges=proof['boundary']
            key=tuple(edges)
            if key in found:continue
            found[key]=m
            if one or len(found)>=12:return list(found.values())
    return list(found.values())


def supplement(meta,models,rows,eps):
    """Also question an exact silhouette when two oblique outlines can hide other bases."""
    if not _enabled(rows):return meta,models
    matched=any(m.get('discrepancy_mm')==0 for m in models)
    if matched and not (len(rows)==2 and meta['scope'] in ('silhouette_intersection','extruded_cuts')
                        and all(any(min(abs(q-p)for p,q in zip(a,b))>eps
                                    for a,b in t['lines']['visible']) for t in rows.values())):
        return meta,models
    try:
        proposals=search(rows,eps)
        if matched:
            if not proposals:return meta,models
            from projection_shadow import independent
            proof=independent(models[0]['shape'],rows,eps)
            if not any(m['proof']['boundary']==proof['boundary'] for m in proposals):
                proposals.insert(0,dict(models[0],proof=proof))
            if len(proposals)<2:return meta,models
    except (ValueError,RuntimeError,OverflowError) as exc:
        return dict(meta,facet_explanation=str(exc)),models
    if not proposals:
        return dict(meta,facet_explanation='限定的棱面组合中未找到相容实体'),models
    return dict(meta,scope='faceted_candidates',complete=False,
                state='ambiguous' if len(proposals)>1 else 'consistent_envelope'),proposals


def options(job):
    """Post-attempt option audit. Never feed these witnesses into draft correction."""
    if (not isinstance(job,dict) or set(job)-{'given','options','direction','epsilon'}
            or not isinstance(job.get('given'),dict) or not job['given']
            or not isinstance(job.get('options'),dict) or not 1<=len(job['options'])<=12):
        raise ValueError('给出已知投影、单个待核方向及不超过十二种完整方案')
    v=job.get('direction')
    given=job['given']
    if not isinstance(v,str) or v not in AXES or v in given:
        raise ValueError('核对方向须为未给出的基本投影')
    eps=job.get('epsilon',.001)
    out={}
    for name,drawing in job['options'].items():
        if not isinstance(name,str) or not name.strip():raise ValueError('每种方案需要单独命名')
        try:
            rows,_=prepare({**given,v:drawing},eps)
            if not _enabled(rows):
                out[name]=dict(status='review',reason='仅支持完整虚实线和每图不超过二十四段直棱')
                continue
            proposals=search(rows,eps,one=True)
        except (ValueError,RuntimeError,OverflowError) as e:
            out[name]=dict(status='review',reason=str(e))
            continue
        if not proposals:
            out[name]=dict(status='review',reason='在本次搜索范围内未能构造见证实体')
            from projection_support import inspect as trace
            try:out[name]['support']=trace(rows,v,eps)
            except (ValueError,RuntimeError,OverflowError):
                out[name]['support']=dict(state='unavailable')
            from projection_bands import inspect
            try:
                detail=inspect(rows,v,eps)
            except (ValueError,RuntimeError,OverflowError) as exc:
                out[name]['bands_note']=str(exc)
                continue
            if detail:
                out[name]['bands']=detail
                state=detail['state']
                out[name]['reason']={
                    'edge_contact':'分两段等截面可复现全部图线，但有四个面共用一条棱。需核对零厚度接触。',
                    'projection_match_only':'两段等截面可复现图线，仍需核实实体有效性。',
                    'no_matching_profile':'两段等截面未能吻合全部实虚线，不排除其他构型。'
                }[state]
            continue
        m=proposals[0]
        out[name]=dict(status='witnessed',**{k:m[k]for k in
                       ('proof','vertices','facets','partition_view','relief','crossing')if k in m})
    return dict(complete=False,options=out,
                witnessed=[k for k,d in out.items() if d['status']=='witnessed'],
                review=[k for k,d in out.items() if d['status']=='review'])
