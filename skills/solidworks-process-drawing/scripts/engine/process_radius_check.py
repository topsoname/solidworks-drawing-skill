"""Read back native radius targets after rebuild. The face id belongs only to this scan."""
from math import dist, isclose, pi

from annotation_ink import arrow_line_contacts
from process_chain import require
from process_radius_groups import arc_landing
from process_radius_space import crossing_evidence, _room


def _near(a,b,eps=.001):
    return len(a)==len(b) and dist(a,b)<eps


def _ends(pair,expected):
    return any(_near(pair[0],a) and _near(pair[1],b) for a,b in (expected,expected[::-1]))


def _model_arc(root,matrix,side):
    """Two tangent endpoints in model space for one of the two visible arcs."""
    axis=root['axis']
    u,v=matrix[3*axis:3*axis+2]
    radial=[side*(-v*matrix[3*i]+u*matrix[3*i+1]) for i in range(3)]
    center=[x+d*root['major'] for x,d in zip(root['origin'],radial)]
    first=center.copy()
    first[axis]=root['station']
    last=[x+d*root['wall'] for x,d in zip(root['origin'],radial)]
    return center,[first,last]


def _read_target(target,section,matrix):
    """Silhouette circle data arrive in metres. Section edge data use mm."""
    if section:
        require(target[0]=='edge' and target[1][0]=='circle','需关联真实剖切圆弧')
        _,center,normal,radius,sweep,*ends=target[1]
        require(abs(sweep-pi/2)<1e-6 and len(ends)==2,'剖切圆弧范围不符')
        torus,=[v for v in target[2] if v[:2]==['face',4005]]
        plane,=[v for v in target[2] if v[:2]==['face',4001]]
        require(abs(abs(sum(a*b for a,b in zip(plane[4],normal)))-1)<.000001,
                '剖面法向与圆弧不符')
    else:
        require(target[:2]==['silhouette',3002],'需关联实际圆角的轮廓边')
        ends=target[2:4]
        center=[x*1000 for x in target[4][:3]]
        normal=target[4][3:6]
        radius=target[4][6]*1000
        torus=target[5]
    eye=[matrix[3*i+2] for i in range(3)]
    require(torus[:2]==['face',4005] and (_near(eye,normal,.00001) or
            _near(eye,[-x for x in normal],.00001)),'需核对圆角实体和投影深度')
    return center,ends,radius,torus


def _match_arc(target,data,matrix,raw):
    center,ends,radius,torus=_read_target(target,data['section'],matrix)
    factor=.5 if data['section'] else 1.
    matches=[]
    for root in data['roots']:
        actual=raw[root['face']]
        if (abs(root['radius']-radius)>.0001 or
            not _near([x*1000 for x in torus[4]],actual['props'],.0005) or
            not isclose(torus[2],factor*actual['code'][1],rel_tol=1e-7,abs_tol=.001)):
            continue
        for option in data['options'][root['face']]:
            true_center,points=_model_arc(root,matrix,option['side'])
            if _near(center,true_center) and _ends(ends,points):
                matches.append((root,option))
    require(len(matches)==1,'实面、弧心及相切端点不能唯一对应')
    return matches[0]


def _lines(record,d,op,metrics,neighbors,contour,issue):
    ar,=d['dd']['arrows']
    tip=[v*1000 for v in ar[:2]]
    arc=arc_landing(op['center'],op['radius'],op['quadrant'],tip)
    require(arc['ok'],'箭头落在弧外或压住相切端点')
    ux,uy=ar[3:5]
    vx,vy=[(t-c)/op['radius'] for t,c in zip(tip,op['center'])]
    sign=1 if ux*vx+uy*vy>0 else -1
    side=int(sign==1)
    if 'arrow' in d:
        require(type(d['arrow']) is int and d['arrow'] in (side,3),'箭头属性与实绘方向不符')
    require(_near([ux,uy],[sign*vx,sign*vy],.002) and ar[8]==1 and
            abs(ar[6]*1000-metrics['arrow'])<.005 and
            abs(ar[7]*1000-metrics['arrow_width'])<.005,'箭头方向或尺寸不符')
    lines=[(s[:2],s[3:5]) for s in d['dd']['segs']]
    require(len(lines)==len(record['lines']) and all(
        sum(_ends(pair,r) for r in record['lines'])==1 for pair in lines),'原生引线读回不一致')
    vector=(vx,vy)
    end=_room(tip,vector,side,metrics,[])
    require(len(lines)==2+side,'半径引线缺失或多出线段')
    if side:
        require(any(_ends(pair,(tip,end)) for pair in lines),'箭头背后外伸尾线的方向或长度不符')
    leaders=[b for pair in lines for a,b in (pair,pair[::-1]) if _near(a,tip)
             and (b[0]-a[0])*vx+(b[1]-a[1])*vy<0]
    require(len(leaders)==1,'未找到与箭头相连的半径尺寸线')
    elbow=leaders[0]
    require(abs((elbow[0]-tip[0])*vy-(elbow[1]-tip[1])*vx)<.002,'引线偏离圆弧径向')
    (s,h,p,angle),=d['dd']['display']
    require(abs(h-metrics['height'])<.005 and abs(angle)<.0001 and
            abs(d['position'][0]-p[0]-len(s)*metrics['advance']/2)<.005 and
            abs(p[1]-elbow[1])<.005,'半径字高、字宽或引线位置异常')
    text_end=p[0]+len(s)*metrics['advance']
    require(any(_near(a,elbow) and abs(a[1]-b[1])<.001 and
                min(a[0],b[0])<=p[0]+.005 and max(a[0],b[0])>=text_end-.005
                for pair in lines for a,b in (pair,pair[::-1])),'文字与引线横段脱开')
    crossings=crossing_evidence(tip,elbow,neighbors,clearance=.25*h)
    require(crossings is not None and crossings<=2,'引线接近其他折点或交叉难辨')
    strokes=neighbors+contour
    issue.update(arrow_side=side,tip=tip,end=end,elbow=elbow,opposite_end=_room(tip,vector,1-side,metrics,strokes))
    if _room(tip,vector,side,metrics,strokes) is None:
        hit=next(s for s in strokes if _room(tip,vector,side,metrics,[s]) is None)
        issue.update(kind='radius_arrow',obstacle='dimension' if hit in neighbors else 'outline',
                     segment=[list(p) for p in hit])
        raise ValueError('圆角箭头或尾线碰到轮廓或相邻尺寸')
    return dict(tip=[round(x,5) for x in tip],margin=arc['clearance'],crossings=crossings,
                arrow_side=side,tail=[round(x,5) for x in end])


def _one(record,d,fixture,view,raw,others,expected,issue):
    require(d['name']==record['name'] and d['count']==record['visible']==1 and
            d['type']==5 and not d['override'] and not d['dangling'] and
            _near(record['position'],d['position'][:2]),'半径标注丢失、悬空、覆盖或重复')
    target,=record['targets']
    root,op=_match_arc(target,fixture,view['mat'],raw)
    group,=[g for g in fixture['groups'] if root['face'] in g['faces']]
    issue.update(face=root['face'],station=root['station'],side=op['side'],members=group['faces'],
                 position=record['position'],display=group['display'])
    require(not group['requirement'],'附加要求需要原生公差读回')
    label=group['display']
    prefix=label.split('R')[0]+'R'
    dim=record['dimension']
    require(not dim['hole'] and not dim['par'] and dim['tolerance']=={'type':0} and
            abs(dim['value']*1000-root['radius'])<.0001 and abs(d['value']-root['radius'])<.0001,
            '实测半径、公差或参考状态异常')
    require(dim['fields']==[prefix,'','',''] and d['prefix']==prefix and not d['suffix'] and
            ''.join(d['text'])==label==''.join(v[0] for v in d['dd']['display'])==
            ''.join(v[0] for v in record['text']),'圆角数量、前缀或显示值不符')
    read=_lines(record,d,op,fixture['metrics'],others,fixture['contour'],issue)
    if expected is not None:
        p,=[q for q in expected if set(q['members'])==set(group['faces'])]
        require(p['face']==root['face'] and p['side']==op['side'] and label==p['display']
                and _near(p['position'],record['position']) and _near(p['tip'],read['tip'],.002),
                '复开后的代表弧、字位或箭头已经改变')
        if p.get('arrow_side',int(fixture['section']))!=read['arrow_side']:
            issue['kind']='radius_direction'
            raise ValueError('圆角引线的实绘方向与原计划不同')
        require('tail' not in p or _near(p['tail'],read['tail'],.003),'圆角箭头末端与原计划不同')
    return dict(name=record['name'],display=label,face=root['face'],side=op['side'],
                position=record['position'],members=group['faces'],**read)


def check_native(report,view,data,proof,display,*,expected=None):
    """All roots of one rotational rough state belong to one longitudinal view."""
    name=view['name']
    v=proof['views'][name]
    require(proof['model']['sha256']==report['model_digest'] and v['config']==report['config']
            and _near(v['transform'][:13],view['mat'][:13],.0000002) and v['type']==view['type'],
            '模型、配置、比例或投影视图改变')
    raw={f['j']:f for f in report['faces']}
    all_rows=[d for d in display.values() if d['t']==4]
    observed=[d for d in all_rows if d['type']==5]
    records=[r for r in proof['records'] if r['kind']==4 and r['dimension']['type']==5]
    seen=set()
    verified=[]
    pending=[]
    for record in records:
        key=record['name']
        issue=dict(kind='radius_target',view=name,name=key)
        try:
            require(record['view']==name,'半径标在其他视图')
            matching=[d for d in observed if d['name']==key]
            require(len(matching)==1,'半径显示记录缺失或重复')
            d=matching[0]
            others=[(s[:2],s[3:5]) for r in all_rows if r is not d for s in r['dd']['segs']]
            row=_one(record,d,data,view,raw,others,expected,issue)
            require(not seen.intersection(row['members']),'同一实体圆角重复控制')
            seen.update(row['members'])
            verified.append(row)
        except (ValueError,KeyError,IndexError,TypeError) as exc:
            pending.append(dict(issue,detail=str(exc)))
    if sorted(v['name'] for v in records)!=sorted(d['name'] for d in observed):
        pending.append(dict(kind='radius_inventory',detail='半径尺寸与显示记录不符'))
    # A proven target with a bad arrow still needs correction, not a second
    # dimension. Keep it out of the verified count and point to that one mark.
    located={face for q in pending for face in q.get('members',())}
    missing=sorted(set(v['face'] for v in data['roots'])-seen-located)
    if missing:
        pending.append(dict(kind='radius_missing',faces=missing))
    if expected is not None and len(expected)!=len(records):
        pending.append(dict(kind='radius_plan',detail='原生标注数与本轮计划不符'))
    try:
        contacts=arrow_line_contacts({k:v for k,v in display.items() if v['t']==4})
    except ValueError as exc:
        pending.append(dict(kind='arrow_geometry',detail=str(exc)))
    else:
        if contacts:
            pending.append(dict(kind='arrow_contact',pairs=contacts))
    return dict(complete=not pending,checkpoints=pending,verified=verified,
                physical_count=len(seen),label_count=len(verified))
