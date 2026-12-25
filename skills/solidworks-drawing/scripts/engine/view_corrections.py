"""Compare entire registered practice views, then provide corrected linework.

Use the common display priority for coincident projected edges. The input
must exclude dimensions, hatching, centrelines and conventional symbols.
An absent hidden field means hidden strokes were intentionally omitted.
No drawing file, native attachment or solid is ever modified.
"""
from math import dist, radians, tau
import projected_ellipse as ell
from projection_intervals import number, xy, _trace_line, _trace_arc
from section_linework import _minus, _record
from view_envelope import edge, segments

_KINDS=('visible','hidden')


def _parse(record,eps):
    if not isinstance(record,dict):
        a,b=edge(record,eps)
        return dict(a=a,b=b)
    if 'semi_major' in record:
        if set(record)-{'center','semi_major','semi_minor','rotation_deg','start_deg','sweep_deg'}:
            raise ValueError('未识别的椭圆数据')
        return ell.parse(record,eps)
    if set(record)-{'center','radius','start_deg','sweep_deg'}:
        raise ValueError('圆弧给出圆心、半径和角度，直线给两个端点')
    p=xy(record.get('center'))
    r=number(record.get('radius'))
    t=radians(number(record.get('start_deg',0)))%tau
    w=radians(number(record.get('sweep_deg',360)))
    if r<=eps or not 0<w<=tau or w*r<=2*eps:raise ValueError('请核对圆弧尺寸')
    return dict(center=p,radius=r,start_rad=t,sweep_rad=w)


def _decode(lines,eps):
    if (not isinstance(lines,dict) or not {'visible'}<=set(lines)<=set(_KINDS)
            or any(not isinstance(rows,(list,tuple)) for rows in lines.values())):
        raise ValueError('整幅投影要给实线，若明确不含虚线就给 hidden 空列表')
    return [dict(_parse(e,eps),visible=k=='visible') for k,row in lines.items() for e in row]


def _length(e):
    if 'a' in e:return dist(e['a'],e['b'])
    return e['sweep_rad']*e.get('radius',e.get('semi_major'))


def _clean(raw,hidden,eps):
    raw=[e for e in raw if hidden or e['visible']]
    straight=segments(e for e in raw if 'a' in e)
    # Avoid discarding the visibility state when an arc is interrupted.
    arcs=[]
    for visible in (True,False):
        for e in raw:
            if 'a' in e or e['visible']!=visible:continue
            if _length(e)<=2*eps or min(e.get('radius',1.e20),e.get('semi_minor',1.e20))<=eps:
                return None
            arcs.extend(dict(r,visible=visible) for r in _minus([e],arcs,eps))
    if any(_length(t)<=2*eps for t in straight):return None
    return straight+arcs


def _changes(source,observed,eps):
    for e in source:
        v='visible' if e['visible'] else 'hidden'
        form=_record(e)
        trace=_trace_line if 'a' in e else ell.trace if 'semi_major' in e else _trace_arc
        for run in trace(form,observed,eps):
            actual=run['state']
            if actual==v:continue
            if 'a' in e:span=[run['a'],run['b']]
            else:span=dict(form,start_deg=run['start_deg'],sweep_deg=run['sweep_deg'])
            yield dict(stroke=span,observed=actual,required=v)


def _edit(target,actual,eps):
    add=[]
    remove=[]
    change=[]
    for row in _changes(target,actual,eps):
        (add if row['observed']=='missing' else change).append(row)
    for row in _changes(actual,target,eps):
        if row['observed']=='missing':
            remove.append(dict(stroke=row['stroke'],observed=row['required'],required='missing'))
    return dict(add=add,remove=remove,restyle=change)


def _encode(target,hidden):
    out={k:[] for k in (_KINDS if hidden else ('visible',))}
    for e in target:
        out['visible' if e['visible'] else 'hidden'].append(
            [e['a'],e['b']] if 'a' in e else _record(e))
    return out


def review(geometry,draft,*,epsilon=.00001,other=0):
    """Report each partial span once. Provide a new compatible exercise view."""
    eps=number(epsilon)
    if eps<1.e-6:raise ValueError('分辨率不足')
    actual=_decode(draft,eps)
    if other:return dict(status='review',reason='unresolved_curves')
    hidden='hidden' in draft
    src=_clean(geometry,hidden,eps)
    prev=_clean(actual,hidden,eps)
    if not src or prev is None:return dict(status='review',reason='check_resolution_or_projection')
    edits=_edit(src,prev,eps)
    if not any(edits.values()):return dict(status='agrees')
    proposed=_encode(src,hidden)
    again=_clean(_decode(proposed,eps),hidden,eps)
    if again is None or any(_edit(src,again,eps).values()):
        return dict(status='review',reason='inconsistent_reprojection')
    result=dict(status='different',edits=edits,revised=proposed)
    if all('a' in t for t in actual+src) and edits['remove'] and edits['add']:
        from projection_support import single_joint
        strokes={k:[edge(e,eps)for e in items] for k,items in draft.items()}
        joint=single_joint(strokes,src,eps)
        if joint:result['joint_review']=joint
    return result


def drafts(job,report):
    """Check drafts only AFTER independent reconstruction. No closest-option vote."""
    data=job['drafts']
    if not isinstance(data,dict) or not data or set(data)-set(job.get('output',['F','L','U'])):
        raise ValueError('待核草图须属于已要求的输出方向')
    eps=job.get('epsilon',.001)
    out={}
    for v,options in data.items():
        if (not isinstance(options,dict) or not options
                or any(not isinstance(k,str) or not k.strip() for k in options)):
            raise ValueError('各份草图须分别命名')
        by={}
        for key,c in report['candidates'].items():
            if c.get('discrepancy_mm',0)!=0:continue
            lines=c['views'][v]
            visual=[dict(a=a,b=b,visible=kind=='visible') for kind in _KINDS for a,b in lines[kind]]
            visual+=lines.get('curves',[])
            by[key]={tag:review(visual,row,epsilon=eps) for tag,row in options.items()}
        hits={name:[k for k,res in rows.items() if res['status']=='agrees'] for name,rows in by.items()}
        entry=out[v]=dict(per_candidate=by,compatible=hits,status='review')
        if (not by or report['state'] not in {'unique_on_grid','consistent_envelope','ambiguous'}
                or any(r['status']=='review' for rows in by.values() for r in rows.values())):continue
        if len({('hidden' in r) for r in options.values()})>1:
            entry['reason']='mixed_visibility_policy'
            continue
        same=set.intersection(*(set(row) for row in hits.values()))
        any_hit=set.union(*(set(row) for row in hits.values()))
        if len(same)==1 and same==any_hit and len(by)==len(report['candidates']):
            entry.update(status='consistent_with_candidates',match=next(iter(same)))
        elif not any_hit:entry.update(reason='no_exact_option')
        else:entry.update(reason='multiple_or_candidate_dependent')
    return out
