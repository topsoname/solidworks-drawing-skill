"""Reconstruct a unique missing OD in a new work copy, never edit a source.

Only a confirmed continuous diameter can replace an early cut. Work on the
full meridian. Retain the original bore, shoulder radii, end breaks and axis.
"""
from math import dist,fsum,isclose
from process_chain import require
from process_deferred_cone import _wall
from process_diameter_groups import groove_runs

EPS=.00001


def _runs(profile,scope):
    errors=scope['checkpoints']
    if not errors or any(q['kind']!='premature_outer_cut' and
            (q['kind']!='stage_diameters' or q['side']!='outer') for q in errors):
        return
    bad=[q for q in errors if q['kind']=='premature_outer_cut']
    sequence=[q['expected_mm'] for q in errors if q['kind']=='stage_diameters']
    if len(sequence)!=1 or not bad:
        return
    # A single uninterrupted OD may bridge several separated wrong cuts.
    # Keep a unique correspondence to the complete, ordered route.
    walls=sorted((s for s in profile['segments'] if s['side']=='outer'),key=lambda q:q['ends'])
    if not all('wall_face' in s for s in walls):
        return
    index={s['wall_face']:i for i,s in enumerate(walls)}
    spans=[]
    for lands,bases in groove_runs(profile):
        for a,b,base in zip(lands,lands[1:],bases):
            first,last=walls[index[a]],walls[index[b]]
            lo,hi=first['straight'][1],last['straight'][0]
            matches=[k for k,v in enumerate(bad) if first['diameter']+EPS>=v['minimum_diameter_mm']
                     and any(min(hi,y)-max(lo,x)>EPS for x,y in v['cuts_mm'])]
            if len(matches)!=1:
                continue
            spans.append(dict(first=a,last=b,diameter_mm=first['diameter'],interval_mm=[lo,hi],
                              floor=base['wall_face'],product_face=bad[matches[0]]['product_face']))
    if not spans:
        return
    spans.sort(key=lambda z:z['interval_mm'])
    for v in bad:
        for lo,hi in v['cuts_mm']:
            if not any(a['product_face']==v['product_face'] and
                       a['interval_mm'][0]<=lo+EPS and a['interval_mm'][1]>=hi-EPS for a in spans):
                return
    drop={f for s in spans for f in (s['floor'],s['last'])}
    result=[s['diameter'] for s in walls if s['wall_face'] not in drop]
    if (len(drop)!=2*len(spans) or len(result)!=len(sequence[0]) or
            any(abs(d-r)>EPS for d,r in zip(result,sequence[0]))):
        return
    return spans


def _wire(rows):
    return [dict(side=s['side'],kind=s['kind'],start=s['start'][:],stop=s['stop'][:],
                 center=None if s['center'] is None else s['center'][:]) for s in rows]


def restoration(profile,scope):
    """Pure proposal. No CAD geometry, registration or approval is changed."""
    spans=_runs(profile,scope)
    if not spans:
        return None
    rows=profile['profile']
    positions={s['face']:i for i,s in enumerate(rows)}
    patched=rows[:]
    for gap in reversed(spans):
        i,j=positions[gap['first']],positions[gap['last']]
        if not i+1<j or j>=len(patched):
            return None
        h=gap['diameter_mm']/2
        inside=patched[i+1:j]
        if not all(s['side'] in ('outer',1,-1) and
                   max(s['start'][1],s['stop'][1])<=h+EPS for s in inside):
            return None
        if any(abs(r-h)>EPS for r in (patched[i]['start'][1],patched[j]['stop'][1])):
            return None
        gap['removed_faces']=[s['face'] for s in inside]
        patched[i:j+1]=[dict(patched[i],stop=patched[j]['stop'])]
    for prev,nxt in zip(patched,patched[1:]):
        require(prev['stop']==nxt['start'],'补回外圆后轮廓未接续')
    volume=fsum((1 if s['side']=='outer' else -1)*_wall(s).measures()[2]
                for s in patched if s['side'] in ('outer','inner'))
    added=volume-profile['volume_mm3']
    require(added>0,'补回槽口后的材料体积未增加')
    return dict(action='new_turning_copy',released=False,approved=False,axis=profile['axis'],
                origin=profile['origin'][:],patches=spans,wire=_wire(patched),
                volume_mm3=volume,added_mm3=added,through=profile['through'])


def verify(recipe,rebuilt):
    """Compare the entire newly observed profile. Fresh gap and route checks still follow."""
    require(recipe['action']=='new_turning_copy' and recipe['axis']==rebuilt['axis'] and
            dist(recipe['origin'],rebuilt['origin'])<EPS and recipe['through']==rebuilt['through'],
            '修正后的回转轴线或中心贯通状态不一致')
    a,b=recipe['wire'],_wire(rebuilt['profile'])
    require(len(a)==len(b),'未修改的台阶、内孔、倒角或圆角发生变化')
    for i,(before,after) in enumerate(zip(a,b)):
        require(before['side']==after['side'] and before['kind']==after['kind']
                and all(dist(before[k],after[k])<EPS for k in ('start','stop'))
                and ((before['center'] is after['center'] is None) or
                     (before['center'] and after['center'] and
                      dist(before['center'],after['center'])<EPS)),f'新模型截面第 {i+1} 段不符')
    require(isclose(rebuilt['volume_mm3'],recipe['volume_mm3'],rel_tol=1.e-8,abs_tol=.0001),
            '新模型体积与回转积分不符')
    return dict(checked_segments=len(b),added_mm3=recipe['added_mm3'],requires_new_gap=True)
