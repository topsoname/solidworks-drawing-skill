"""Join radial seat evidence to one occurrence in a captured assembly."""
from collections import defaultdict
from math import pi
from bearing_seat import evaluate
from turret_functional_faces import _role, _flanges, _dot


def _full(area,d,length):
    target=pi*d*length
    return area is not None and abs(area-target)<max(.02,target*.00002)


def inspect(report,faces,interfaces,axes,outer,links,conditions):
    """No COM or drawing edits. A plane mate identifies a candidate, not a full land."""
    if not isinstance(conditions,dict) or any(not isinstance(s,str) or not s.strip()
            or not isinstance(v,dict) for s,v in conditions.items()):
        raise ValueError('按完整装配实例名给出轴承工况')
    rows=defaultdict(list)
    adjacent=defaultdict(list)
    for group in axes+outer:
        for q in group['members']:
            name=q['name']
            adjacent[q['face']].append(q)
            if name in conditions or _role(q.get('part_name') or '')=='bearing':
                rows[name].append(q)
    if not rows and not conditions:return
    parts={s['name']:interfaces['parts'][s['key']] for s in interfaces['leaves']}
    out=report['bearing_checks']=[]
    available=defaultdict(list)
    checked={(x['link'],x['face']) for x in links if x['mate']==0}
    for p in _flanges({q['j']:q for q in faces},interfaces):
        if len(p['faces'])==1 and (p['member'],p['faces'][0]) in checked:
            available[p['member']].append(p)
    for name in sorted(set(rows)|set(conditions)):
        candidates=rows[name]
        ids=sorted({q['face'] for q in candidates})
        issue=[]
        record=dict(instance=name,faces=ids,candidate_only=True,issues=issue)
        out.append(record)
        if len(candidates)!=1:
            issue.append('ambiguous_ring_contact' if candidates else 'missing_ring_contact')
        else:
            q,=candidates
            i=q['face']
            own=faces[i]
            seat='housing' if own['rev'] else 'shaft'
            peer=parts[name]['faces'][q['entity']]
            d=2*own['props'][6]
            lower,upper=q['engagement']
            bore=q['stop']-q['start']
            shaft=q['shaft_span'][1]-q['shaft_span'][0]
            length,other=(bore,shaft) if seat=='housing' else (shaft,bore)
            record.update(face=i,entity=q['entity'],seat=seat,nominal=d,span=[lower,upper],
                          direct_mate=q['direct_mate'],shoulder_candidates=[])
            if not q['direct_mate']:issue.append('confirm_ring_mate')
            if own.get('shop_stock'):issue.append('check_cast_surface')
            if abs(q['diameter']-q['shaft'])>1.e-6 or q['delta']>.005:
                issue.append('check_coaxial_sizes')
            if not (_full(own['code'][1],d,length) and _full(peer.get('area'),d,other)):
                issue.append('confirm_complete_seat')
            if any(z is not q and min(upper,z['engagement'][1])-max(lower,z['engagement'][0])>.01
                   for z in adjacent[i]):
                issue.append('overlapping_members')
            # The same diameter can appear at both ends. Require a plane mate
            # of this instance and an endpoint on the actual engagement.
            for p in available[name]:
                if abs(_dot(p['normal'],q['axis']))<.999999:continue
                z=_dot(p['point'],q['axis'])
                if min(abs(z-lower),abs(z-upper))>.01:continue
                record['shoulder_candidates'].append(p['faces'][0])
            spec=dict(conditions.get(name,{}))
            if set(spec)&{'kind','id','nominal','seat'}:
                raise ValueError('轴承座类型和公称尺寸从配对面读取，不可由规则代填')
            if not issue:
                review=record['assessment']=evaluate(dict(spec,seat=seat,nominal=d))
                issue.extend(review['issues'])
                if len(record['shoulder_candidates'])!=1:
                    issue.append('check_shoulder_contact')
            if name not in conditions and 'check_standard_scope' not in issue:
                issue.append('check_standard_scope')
        if issue:
            report['review'].append(dict(faces=ids,instances=[name],reason='轴承配合及挡肩需按装配实例核实',
                                         bearing_issues=issue.copy()))
