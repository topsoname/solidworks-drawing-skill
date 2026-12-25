"""Verify C callouts against the actual bevel, its neighbor and a visible leader."""
from math import dist, hypot

from process_chain import require
from process_chamfer_path import extension
from process_rough_stations import _project


def _on_segment(p,a,b):
    v=[b[i]-a[i] for i in range(2)]
    w=[p[i]-a[i] for i in range(2)]
    length=hypot(*v)
    return (length>.001 and abs(v[0]*w[1]-v[1]*w[0])<=.002*length and
            -.002*length<=sum(t*u for t,u in zip(v,w))<=length**2+.002*length)


def _tip(p,a,b,lines):
    """A short bevel may have an arrow on its native straight extension."""
    leaders=[(u,v) for a1,b1 in lines for u,v in ((a1,b1),(b1,a1))
             if dist(u,p)<.002 and dist(p,v)>.001 and
             abs((b[0]-a[0])*(v[1]-p[1])-(b[1]-a[1])*(v[0]-p[0]))>.002*dist(a,b)]
    require(len(leaders)==1,'缺少从箭头出发的唯一引线')
    if _on_segment(p,a,b):
        return 0.
    candidates=[]
    for start,far in ((a,b),(b,a)):
        for u,v in lines:
            for i,j in ((u,v),(v,u)):
                if (dist(i,start)<.002 and _on_segment(p,i,j) and
                        _on_segment(i,far,j) and _on_segment(p,far,j)):
                    candidates.append(dist(p,start))
    require(len(candidates)==1,'箭头不在倒角实边或与其相接的原生延长线上')
    return round(candidates[0],5)


def _edge(curve,profile):
    axis=profile['axis']
    def meridian(p):
        r=dist([0. if i==axis else x for i,x in enumerate(p)],profile['origin'])
        return [p[axis],r]
    return sorted(meridian(p) for p in curve[1:3])


def _neighbor(bevel,line,profile,mat,wall):
    # Projecting onto the meridian discards which side of the axis the two
    # edges came from. Validate the 3-D vertex and the entire trimmed side.
    ends=line[1][1:3]
    touch=[p for p in bevel[1][1:3] if any(dist(p,q)<.0002 for q in ends)]
    require(len(touch)==1,'未连接到倒角的真实空间端点')
    a,b=[[_project(p,i,mat) for i in (0,1)] for p in ends]
    require(abs(dist(a,b)-dist(*ends)*mat[12])<.0002,'相邻边不在真实剖切平面上')
    coords=_edge(line[1],profile)
    kinds={v[1] for v in line[2] if v[0]=='face'}
    adjacent=[]
    for v in profile['profile']:
        if v['kind'] not in kinds.intersection((4001,4002)):
            continue
        pair=sorted([v['start'],v['stop']])
        if not any(dist(i,j)<.0002 for i in pair for j in (wall['start'],wall['stop'])):
            continue
        full=(v['kind']==4001 and pair[0][1]==0 and
              all(dist(i,pair[1])<.0002 for i in coords) and
              abs(dist(*ends)-2*pair[1][1])<.0002)
        if full or (all(dist(i,j)<.0002 for i,j in zip(coords,pair))
                    and abs(dist(*ends)-v['length'])<.0002):
            adjacent.append(v)
    require(len(adjacent)==1,'倒角所接的端面或圆柱母线不完整、重合或已换面')


def _cut(profile,record,size,mat):
    bevel,line=record['targets']
    require(bevel[0]==line[0]=='edge' and bevel[1][0]==line[1][0]=='line' and
            any(r[:2]==['face',4003] for r in bevel[2]),'需在真实圆锥面上关联剖切斜边')
    points=_edge(bevel[1],profile)
    walls=[v for v in profile['profile'] if v['kind']==4003 and
           all(dist(a,b)<.0002 for a,b in zip(points,sorted([v['start'],v['stop']])))]
    require(len(walls)==1,'无法按两端点定位工序倒角')
    wall=walls[0]
    leg=float(size['printed_mm'])
    require(all(abs(abs(a-b)-leg)<.0002 for a,b in zip(*points)),'图示倒角边长与轴向或径向尺寸不同')
    _neighbor(bevel,line,profile,mat,wall)
    # The real model line must project at true length in this section.
    a,b=[[_project(p,i,mat) for i in (0,1)] for p in bevel[1][1:3]]
    require(abs(dist(a,b)-mat[12]*wall['length'])<.001,'倒角投影不反映实长')
    return wall,points,a,b


def _outer(profile,record,display,size,mat):
    from math import pi
    from process_chamfer_outline import projected,size as actual
    from process_turning_bevels import ordinary
    q=projected(record,mat)
    leg=actual(record,display,mat)
    i=q['axis']
    require(i==profile['axis'] and all(abs(x-y)<.0002 for j,(x,y) in
            enumerate(zip(profile['origin'],q['center'])) if j!=i),'外形倒角支承轴线不一致')
    points=sorted([[q['end'][i],q['rad']],[q['root'][i],q['rad']+leg]])
    hits=[c for c in ordinary(profile,dict(form='ordinary_45'))['corners']
          if c['side']=='outer' and all(dist(u,v)<.0002 for u,v
          in zip(points,sorted([c['root'],c['end']])))]
    require(len(hits)==1 and abs(float(size['printed_mm'])-leg)<.00001,
            '外圆倒角实际所在台阶或边长错误')
    corner,=hits
    rows={v['face']:v for v in profile['profile']}
    radii=[pt[1] for pt in (rows[corner['plane']]['start'],rows[corner['plane']]['stop'])]
    require(abs(pi*(max(radii)**2-min(radii)**2)-q['plane'][2])<.003,
            '外圆倒角所接端面的实际内外径不符')
    return rows[corner['face']],points,q['a'],q['b']


def _match(profile,record,display,size,mat):
    from process_chamfer_outline import outlined
    wall,points,a,b=(_outer(profile,record,display,size,mat) if outlined(record)
                     else _cut(profile,record,size,mat))
    result=dict(name=size['name'],text=size['text'],face=wall['face'],leg_mm=float(size['printed_mm']),
                ends=points,side=wall['side'])
    if display['dd']['arrows']==[]:
        path=extension(a,b,record,display)
        return dict(result,leader='along_edge',path=path,extension_mm=path['extension_mm'])
    p,=display['dd']['arrows']
    extra=_tip([x*1000 for x in p[:2]],a,b,record['lines'])
    return dict(result,leader='arrow',extension_mm=extra)


def _general(profile,proof,rule):
    from process_turning_bevels import ordinary
    from process_chamfer_note import general_note
    inventory=ordinary(profile,rule)
    target=inventory['general_mm']
    note=general_note(proof)
    require((note is None and target is None) or
            (note and note['leg_mm']==target and note['name']),
            '未注倒角技术要求与本序指定范围或数值不符')
    if target is None:
        return []
    return [dict(face=c['face'],side=c['side'],leg_mm=target,source='general',
                 name=note['name'],ends=sorted([c['root'],c['end']]))
            for c in inventory['corners'] if c['leg_mm']==target]


def _members(profile,rule,row,size,display,mat):
    """One native anchor. Reconstruct the other members from the current solid."""
    from process_chamfer_groups import callouts,quantity_prefix
    from process_turning_bevels import ordinary
    n=size.get('quantity',1)
    prefix=quantity_prefix(n)+'C'
    require(size['text'].replace(' ','').startswith(prefix),'倒角数量与可见文字不符')
    if n==1:
        return [row]
    require(rule is not None and rule.get('grouping','auto')=='auto',
            '合标需已确认本序的一般 45 度倒角')
    inventory=ordinary(profile,rule)
    text,=display['dd']['display']
    groups=callouts(profile,inventory,mat[12],text[1])
    matches=[g for g in groups if row['face'] in g['faces']]
    require(len(matches)==1 and len(matches[0]['faces'])==n and
            abs(matches[0]['leg_mm']-row['leg_mm'])<.00001,
            '倒角数量不能唯一覆盖本组实际棱边')
    corners={c['face']:c for c in inventory['corners']}
    faces=matches[0]['faces']
    result=[dict(row,members=faces)]
    for f in faces:
        if f==row['face']:
            continue
        c=corners[f]
        require(c['leg_mm']==matches[0]['leg_mm'],'非代表倒角尺寸已变化')
        result.append(dict(face=f,name=row['name'],text=row['text'],source='repeat',
                           representative=row['face'],leg_mm=c['leg_mm'],side=c['side'],
                           ends=sorted([c['root'],c['end']])))
    return result


def check_chamfers(profile,proof,display,view,sizes,*,rule=None):
    mat=proof['views'][view]['transform']
    expected={v['face'] for v in profile['profile'] if v['kind']==4003}
    records={(r['view'],r['name']):r for r in proof['records'] if r['kind']==4}
    rows=[]
    seen=set()
    checks=[]
    if rule is not None:
        try:
            rows=_general(profile,proof,rule)
            seen.update(q['face'] for q in rows)
        except (KeyError,IndexError,TypeError,ValueError) as e:
            checks.append(dict(kind='general_chamfer',detail=str(e)))
    for size in sizes:
        if size['view']!=view or size['kind']!='chamfer':
            continue
        name=size['name']
        try:
            require(not size['reference'],'参考标注不能作为加工控制尺寸')
            from process_chamfer_outline import outlined
            item=records[view,name]
            if outlined(item):
                require(proof['views'][view]['type']==7 and not profile['has_internal'],
                        '外轮廓倒角不属于本次轴类外形视图')
            row=_match(profile,item,display[size['key']],size,mat)
            if rule is not None and rule.get('leader')=='along_edge':
                require(row['leader']=='along_edge','指定沿边引出但读回的是其他样式')
            items=_members(profile,rule,row,size,display[size['key']],mat)
            require(all(r['face'] not in seen for r in items),'重复倒角标注')
        except (KeyError,IndexError,TypeError,ValueError) as exc:
            checks.append(dict(kind='chamfer_association',name=name,detail=str(exc)))
            continue
        rows.extend(items)
        seen.update(r['face'] for r in items)
    for face in sorted(expected-seen):
        checks.append(dict(kind='unaccounted_cone',face=face))
    return dict(measurements=rows,checkpoints=checks,complete=not checks)
