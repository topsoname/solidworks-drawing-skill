"""Recognize an external turned land interrupted by one or more annular grooves.

Keep a separate record for every measured surface. Surface continuity and
the number of identical groove floors are two different drawing statements.
"""
from process_chain import require


def _runs(profile,side,raised):
    """Walk a real alternating contour in increasing axial order, also inside a through bore."""
    require(side in ('inner','outer'),'需指定内壁或外壁')
    rows={d['face']:d for d in profile['profile']}
    segments=sorted((s for s in profile['segments'] if s['side']==side),key=lambda d:d['ends'])
    order=1 if side=='outer' else -1
    sense=-1 if raised else 1
    spans={}
    for i,(a,b,c) in enumerate(zip(segments,segments[1:],segments[2:])):
        if not all('wall_face' in w for w in (a,b,c)):
            continue
        if (a['diameter']!=c['diameter'] or sense*order*(a['diameter']-b['diameter'])<=0 or
                (not raised and a.get('function')!=c.get('function'))):
            continue
        # Separate blind bores can share a nominal diameter across a solid web.
        if a['ends'][1]!=b['ends'][0] or b['ends'][1]!=c['ends'][0]:
            continue
        left,right=b['planes'][::order]
        require(a['planes'][::order][1]==left and c['planes'][::order][0]==right and
                rows[left]['kind']==rows[right]['kind']==4001,'相邻轴段没有共用实际台肩面')
        if rows[left]['side']!=sense or rows[right]['side']!=-sense:
            continue
        spans[i]=i+2
    for i in sorted(set(spans)-set(spans.values())):
        lands=[segments[i]]
        bases=[]
        while i in spans:
            bases.append(segments[i+1])
            i=spans[i]
            lands.append(segments[i])
        yield lands,bases


def groove_runs(profile,side='outer'):
    """Consecutive lands interrupted by recesses, in physical order."""
    for lands,bases in _runs(profile,side,False):
        yield [s['wall_face'] for s in lands],bases


def collar_runs(profile,side='outer'):
    """Cylinders interrupted by at least two genuinely raised rings."""
    for feet,rings in _runs(profile,side,True):
        if len(rings)>1:
            yield feet,rings


def equal_floors(bases, field):
    """Compare what this dimension controls within a single groove run.

    A width is between the two side planes. The cylindrical diameter
    remains independent of both transition radii and the width.
    """
    from itertools import groupby
    require(field in ('diameter','span'),'需指定槽底直径或槽宽')
    for _,run in groupby(bases,key=lambda s:(s[field],s.get('function'))):
        yield list(run)


def groups(profile, mode='auto'):
    require(mode in ('auto','individual'),'未知的间断外圆标注方式')
    if mode=='individual' or profile['has_internal']:
        return []
    result=[]
    # One row of raised rings can also be read as a shorter row of
    # recesses. Include the two journals at its ends only if *every*
    # crest joins the same run, on the very same actual shoulder faces.
    runs=list(groove_runs(profile))
    flanks={tuple(b['wall_face'] for b in rings):feet for feet,rings in collar_runs(profile)}
    for lands,bases in runs:
        result.append(dict(kind='interrupted',faces=lands,quantity=1,
                           interruptions=[s['wall_face'] for s in bases]))
        feet=flanks.get(tuple(lands))
        if feet:
            outside={feet[0]['wall_face'],feet[-1]['wall_face']}
            other={f for row,gaps in runs if row!=lands
                   for f in row+[s['wall_face'] for s in gaps]}
            if not outside.intersection(other) and len(list(equal_floors(feet,'diameter')))==1:
                require(feet[1:-1]==bases,'凸环根部与各环间的实际圆柱不一致')
                result.append(dict(kind='journals',faces=[s['wall_face'] for s in feet],
                                   quantity=len(feet),collars=lands))
                continue
        start=0
        for same in equal_floors(bases,'diameter'):
            if len(same)>1:
                result.append(dict(kind='floors',faces=[s['wall_face'] for s in same],
                                   quantity=len(same),lands=lands[start:start+len(same)+1]))
            start+=len(same)
    used=[f for item in result for f in item['faces']]
    require(len(used)==len(set(used)), '同一外圆参与了两组直径标注')
    return result


def placed(material, groups, ends, direction):
    """Orient the measured wall so its own witness crosses every interruption."""
    assigned={f:g for g in groups for f in g['faces']}
    by_face={row['wall']['face']:row for row in material}
    seen=set()
    for row in material:
        face=row['wall']['face']
        if face in seen:
            continue
        g=assigned.get(face)
        if g is None:
            yield row, None
            continue
        members=sorted((by_face[f] for f in g['faces']),key=lambda q:q['left'])
        seen.update(g['faces'])
        left,right=members[0],members[-1]
        # Compare the material that actually extends beyond either side.
        block=dict(left,a=left['a'],left=left['left'],b=right['b'],right=right['right'])
        others=[p for p in material if p['wall']['face'] not in g['faces']]
        sign,_=direction(block,others,ends)
        # Start a common diameter on the far land. For repeated groove
        # floors use the nearest mouth with an explicit quantity.
        chosen=left if (sign>0)==(g['kind']=='interrupted') else right
        yield dict(chosen,diameter_group=g), sign


def verify(profile, group, row, quantity, lines, tips, axis, base, scale):
    """Prove both sides of the same dimension connect the separated outlines."""
    require(quantity==group['quantity'],'直径数量与实际同组圆柱不符')
    walls={s['wall_face']:s for s in profile['segments'] if 'wall_face' in s}
    members=sorted((walls[f] for f in group['faces']),key=lambda d:scale*sum(d['straight']))
    positions=sorted(base+scale*p for m in members for p in m['straight'])
    x=tips[0][axis]
    require(x<positions[0]-.003 or x>positions[-1]+.003,'合标直径需在本组外部')
    left=x<positions[0]
    index=-1 if left==(group['kind']=='interrupted') else 0
    require(row['face']==members[index]['wall_face'] and len(row['edges'])==1 and
            all(abs(v)<.003 for v in row['paper_shift']), '直径引自错误的轴段或已折弯')
    rim=base+scale*row['edges'][0]
    if group['kind']=='interrupted':
        # When a witness originates at the near rim but is long enough
        # at the arrow end it may still fail to span a far groove.
        for p,q in zip(members,members[1:]):
            a=max(base+scale*u for u in p['straight'])
            b=min(base+scale*u for u in q['straight'])
            require(a<b and min(x,rim)<=a+.003 and max(x,rim)>=b-.003,
                    '合标外圆存在未跨过的间断')
            for tip in tips:
                y=tip[1-axis]
                require(any(abs(u[1-axis]-y)<.003 and abs(v[1-axis]-y)<.003 and
                            min(u[axis],v[axis])<=a+.003 and max(u[axis],v[axis])>=b-.003
                            for u,v in lines),'外圆两侧未用本尺寸的真实界线贯通')
    result=[dict(row,members=group['faces'],quantity=quantity,relation=group['kind'])]
    for m in members:
        f=m['wall_face']
        require(m['diameter']==row['diameter'] and m['side']==row['side'],
                '同组实际圆柱直径或内外方向发生变化')
        if f!=row['face']:
            result.append(dict(row,face=f,straight=m['straight'],ends=m['ends'],
                               function=m.get('function'),edges=[],source=group['kind'],
                               representative=row['face']))
    return result
