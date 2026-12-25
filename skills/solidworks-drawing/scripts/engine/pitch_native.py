"""Prepare and read back one native pitch-circle dimension per confirmed operation."""
from math import atan2, dist, fsum, tau
from association_guard import require


def plan(data,k,ids,ring,ff):
    """All members have already passed rim_options at their true entry planes."""
    from feature_views import _camera,_matches
    from turret_patterns import _front,_coaxial
    from turret_sw_centers import center_plan
    from turret_polar import pitch_angles
    from turret_reproject import dot

    geometry=data.G[k]
    m=_camera(data.views[k])
    require(m and dist(m[2:9:3],ring['normal'])<.00001,'分布圆需正视实际孔口')
    c=[m[j+9]*1000+m[12]*dot(m[j:9:3],ring['center']) for j in range(2)]
    fid=ring['axis_face']
    axis=ff[fid]
    require(any(len(g)==10 and g[1]=='c' and abs(g[5]-360.)<.002 and
                abs(g[4]-2*axis['props'][6])<.001 and fid in data.A[k].get(i,()) and
                dist(g[2:4],c)<.002 and _coaxial(axis,g[9]) and _front(g,m[12]) and
                _matches(m,g[9],(g[2],g[3],g[6])) for i,g in geometry.items()),
            '分布圆中心缺少同视图可见的真实定心圆')
    # The view scanner retains two extra decimal places. Average the
    # complete uniform set only after confirming the true projected axis.
    points=[geometry[i][2:4] for i in ids]
    centroid=[fsum(col)/len(points) for col in zip(*points)]
    d=round(2*fsum(dist(p,centroid) for p in points)/len(points)/m[12],5)
    require(dist(centroid,c)<.0015 and abs(d-ring['diameter'])<.0004,
            '分布圆实际投影与原孔心或直径不符')
    c=centroid
    def angle(i):
        return atan2(geometry[i][3]-c[1],geometry[i][2]-c[0])%tau
    ordered=sorted(ids,key=angle)
    radius=ring['diameter']*m[12]/2.
    require(all(abs(dist(geometry[i][2:4],c)-radius)<.0015 for i in ordered),
            '分布孔的投影中心偏离实际圆周')
    pattern=dict(center=c,diameter=d,members=ordered,even=True)
    row,=center_plan(k,geometry,[],[pattern])
    row['clocking']=pitch_angles(pattern,geometry)
    require(len(row['clocking'])<=1,'等分孔系的角向定位未收敛')
    return row


def combine(series,rings,data):
    """One PCD per physical circle. Keep each process and its own setting angle."""
    from turret_sw_centers import center_plan
    from turret_polar import pitch_angles
    families={}
    for ix,ring in rings.items():
        row=series[ix][1]
        k=row['k']
        matches=[j for j,u in families.items() if u['k']==k and
                 dist(row['center'],u['center'])<.002 and abs(row['diameter']-u['diameter'])<.001]
        require(len(matches)<=1,'分布圆投影过近，无法唯一分组')
        if matches:
            owner,=matches
            prior=rings[owner]
            require(dist(ring['center'],prior['center'])<.001 and
                    dist(ring['normal'],prior['normal'])<.00001 and
                    ring['axis_face']==prior['axis_face'] and ring['carrier']==prior['carrier'],
                    '投影重合的分布圆未确认同一进刀面与轴线，须换视图')
            families[owner]['ops'][ix]=row['ix']
            series[ix]=(series[ix][0],None)
        else:
            families[ix]=dict(k=k,center=row['center'],diameter=row['diameter'],ops={ix:row['ix']})
    sets={}
    for owner,f in families.items():
        k=f['k']
        g=data.G[k]
        c=f['center']
        slots=[dict(edge=i,operation=ix) for ix,ids in f['ops'].items() for i in ids]
        ids=sorted((o['edge'] for o in slots),key=lambda i:atan2(g[i][3]-c[1],g[i][2]-c[0])%tau)
        require(all(dist(g[i][2:4],g[j][2:4])>(g[i][4]+g[j][4])*data.views[k]['scale']*.5+.001
                    for i,j in zip(ids,ids[1:]+ids[:1])),'同一分布圆上的不同加工孔口相交')
        pattern=dict(center=c,diameter=f['diameter'],members=ids,even=len(f['ops'])==1)
        clocking=pitch_angles(pattern,g,slots)
        require(len(clocking)<=len(f['ops']),'分布孔角度归属不明确')
        sets.setdefault(k,[]).append((owner,pattern,clocking))
    result=[]
    for k,groups in sets.items():
        index={tuple(p['members']):(ix,angles) for ix,p,angles in groups}
        for row in center_plan(k,data.G[k],[],[p for _,p,_ in groups]):
            ix,row['clocking']=index[tuple(row['ix'])]
            series[ix]=(series[ix][0],row)
            result.append(row)
    return result


def verify_tip(spec,record,scale):
    """Check the rendered arrow as well as its reference to the centre-mark sketch."""
    from turret_clearance import canonical_leader
    c=spec['center']
    segments=[list(a)+list(b) for a,b in record.get('lines',())]
    leader=canonical_leader(dict(type=6,line=segments))
    require(len(leader)==2 and dist(leader[0][2:],leader[1][:2])<.01 and
            abs(leader[1][1]-leader[1][3])<.002 and
            abs(dist(leader[0][:2],c)-scale*spec['diameter']*.5)<.02,
            '分布圆直径箭头未落在实测节圆上')
    require(all(dist(leader[0][:2],q['p'])>scale*q['d']*.5+.1 for q in spec['members']),
            '分布圆直径箭头误入孔口，需移动标注')


def write(batch,row,cm):
    from turret_writer import decimals
    from turret_sw_centers import insert_pitch
    b=batch.b
    k=row['k']
    require(row.get('pattern',{}).get('xy'),'缺少独立的分布圆直径位置')
    insert_pitch(b,k,row,cm,batch.api['nul'],decimals(row['diameter']))


def clock(batch,row,angles,standard):
    from turret_sw_centers import view_segments,insert_angle
    from angular_text import GB
    b=batch.b
    k=row['k']
    segments=view_segments(b.V[k])
    for spec in row['clocking']:
        spec['angle_standard']=standard or GB
        r=spec['radius']
        ann=insert_angle(b,k,segments,spec,r,batch.api['v'])
        angles.append(dict(k=k,name=ann.GetName,center=spec['c'],start=spec['start'],
                           span=spec['span'],pitch=row['dimension'],angle_standard=spec['angle_standard']))


def verify(item,by,record):
    from bore_pitch import validate
    ring=item['pitch_circle']
    rows=[by[i] for i in item['series']]
    actual=validate(rows,list(by.values()),ring['diameter'])
    require(dist(actual['center'],ring['center'])<.001 and
            dist(actual['normal'],ring['normal'])<.00001,'孔系中心或定位平面在重建后改变')
    if item.get('uniform_tag'):
        text=''.join(str(t[0]) for t in record['text']).replace(' ','')
        require(text.count('均布')==1,'等分标识缺失或重复')
