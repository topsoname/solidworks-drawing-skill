"""检具定位次序来自实际支承和挡肩接触链。输入为本零件装配分析结果。"""
from math import isclose


def _dot(a, b):
    return sum(x*y for x, y in zip(a,b))


def _carriers(group):
    out={}
    for hit in group.get('contacts',()):
        carrier=hit.get('carrier')
        if not carrier or not hit.get('faces'):
            return {}
        out.setdefault(carrier,set()).update(hit['faces'])
    if not out or set().union(*out.values())!=set(group['faces']):
        return {}
    return out


def locate(analysis, *, primary_face=None):
    """复用定位方式，不复用图号、面号、直径、配合或公差值。多解时保留已确定的要素。"""
    groups=analysis['groups']
    candidates=[]
    for base in groups:
        if base['role']!='guide_seat' or base.get('confidence')!='high':continue
        stations=_carriers(base)
        if len(stations)<2:continue
        for stop in groups:
            if stop['role']!='guide_stop' or stop.get('confidence')!='high':continue
            blocks=_carriers(stop)
            if not blocks or not blocks.keys()<stations.keys():continue
            if abs(_dot(base['normal'],stop['normal']))>1.e-5:continue
            main=set().union(*(stations[j] for j in blocks))
            aux=set().union(*(stations[j] for j in stations.keys()-blocks.keys()))
            if not main or not aux or main&aux or set(stop['faces'])&(main|aux):continue
            candidates.append((main,aux,stop))
    if len(candidates)!=1:
        return dict(faces={},order=[],complete=False,reason='不能唯一确定与检具挡肩接触的支承列')
    main,aux,stop=candidates[0]
    faces={'A1':sorted(main),'A2':sorted(aux),'B':sorted(stop['faces'])}
    result=dict(faces=faces,order=['A1-A2','B'],complete=False)
    centers=[]
    for item in groups:
        if item.get('confidence')!='high' or not item.get('diameter') or not item.get('intervals'):continue
        ids=set(item['faces'])
        if primary_face is None:
            if item['role']!='motor_register' or not ids.intersection(item.get('direct_mates',())):continue
        elif primary_face not in ids:
            continue
        if 'engagements' in item:
            physical = [q for q in item['engagements'] if q['face'] in ids and
                        (q['direct_mate'] and q.get('end_faces') if primary_face is None
                         else q['face']==primary_face)]
            if not physical or (primary_face is None and len({q['instance'] for q in physical})!=1):
                continue
            ids={q['face'] for q in physical}
            spans=dict(zip(item['faces'],item['intervals']))
            item=dict(item, faces=sorted(ids), intervals=[spans[i] for i in sorted(ids)],
                      engagements=physical)
        for axis in analysis.get('axes',()):
            if not ids.issubset(axis['bores']) or not axis.get('bearing_seats'):continue
            if abs(_dot(stop['normal'],axis['direction']))<.99999:continue
            centers.append((item,axis))
    if len(centers)!=1:
        result['reason']='主定位轴线待按配合与检验方式确定'
        return result
    seat,axis=centers[0]
    faces['C']=sorted(seat['faces'])
    if 'engagements' in seat:
        result['engagements']=seat['engagements']
    result['order'].append('C')
    result.update(complete=True,axis={k:axis[k] for k in ('center','direction')},
                  diameter=seat['diameter'],intervals=seat['intervals'],fit=seat.get('fit'))
    return result


def _registers(fs, geometry, filename, mates, components):
    """用同一实例的圆柱配合和相邻端面重合识别定心段，排除端盖和螺钉。"""
    from math import dist
    from pathlib import PureWindowsPath
    labels = {}
    for path, model in (components or {}).get('models', {}).items():
        labels.setdefault(PureWindowsPath(path).name.casefold(), set()).add(model.get('名称') or '')
    matches = {}
    for pair in (mates or {}).get('mates', ()):
        refs = pair.get('entities', ())
        if len(refs) != 2 or pair.get('kind') not in (0,1):
            continue
        for ref, peer in (refs, refs[::-1]):
            if not filename or not ref.get('file') or ref['file'].casefold() != filename.casefold():
                continue
            if not peer.get('file') or not peer.get('name') or not ref.get('name'):
                continue
            roles = labels.get(peer['file'].casefold(), set())
            if len(roles) != 1:
                continue
            role = next(iter(roles))
            if not any(word in role for word in ('分度盘','伺服电机','主电机','主轴套','主轴座')):
                continue
            expected = 4002 if pair['kind'] == 1 else 4001
            if ref.get('kind') != expected or peer.get('kind') != expected or 'area' not in ref:
                continue
            box = ref.get('ref') or ()
            if len(box) != 6:
                continue
            ids = [i for i,f in fs.items() if f['code'][0] == expected and
                   abs(f['code'][1]-ref['area']) < .01 and dist(f['code'][2], box) < .01]
            if len(ids) != 1:
                continue
            if expected == 4002:
                cyl = peer.get('cyl') or ()
                props = fs[ids[0]]['props']
                if len(cyl) < 7 or abs(cyl[6]-props[6]) > .01:
                    continue
            key = ref['name'],peer['file'],peer['name'],role
            matches.setdefault(key, {0:set(),1:set()})[pair['kind']].add(ids[0])
    for axis in geometry['C_candidates']:
        unit = axis['axis']
        for row in axis['profile']:
            for key, evidence in matches.items():
                if row['face'] not in evidence[1]:
                    continue
                for i in evidence[0]:
                    face = fs[i]
                    if abs(_dot(face['props'][:3], unit)) < .99999:
                        continue
                    box = face['code'][2]
                    mid = [(x+y)*.5 for x,y in zip(box[:3],box[3:])]
                    station = _dot(mid, unit)
                    on_axis = [p+station*u for p,u in zip(axis['line_point'],unit)]
                    if any(x < a-.01 or x > b+.01 for x,a,b in zip(on_axis,box[:3],box[3:])):
                        continue
                    # 允许入口倒角或退刀槽造成小的轴向间隔，不将远处端面认作该段肩面。
                    gap = min(abs(station-x) for x in row['interval'])
                    if gap <= max(.01, .025*row['diameter']):
                        yield axis,row,dict(member=key[2],role=key[3],end_face=i,
                                            gap=round(gap,6))


def from_geometry(part, *, filename='', mates=None, components=None, primary_face=None):
    """缺滑块的装配也可从本体恢复支承和内挡肩。无配合证据时保留主轴候选。"""
    from turret_datums import infer
    fs = {f['j']: f for f in part['faces']}
    g = infer(fs, part.get('bores', {}), part.get('wizards', ()))
    result = dict(faces={},order=[],complete=False,source='pad_topology',frame=g['frame'],
                  candidates=g['C_candidates'],opposite=g['B_opposite'],
                  evidence=g.get('shoulder_evidence'),mounts=g['pads'])
    if 'no_verified_four_pad_pattern' in g.get('ambiguities', ()):
        from annular_plate import simple_annulus
        reason = ('请确认安装端面、定心要素及孔组是否需要定向基准。'
                  if simple_annulus(part) else '请按本件的装配或检验方式确认定位基准。')
        return dict(result, source='unconfirmed', reason=reason)
    if any(len(g[key]) != 2 for key in ('A1','A2','B')) or not g.get('frame'):
        return dict(result, reason='未唯一核实支承列及主列内挡肩')
    result['faces'] = {key:g[key] for key in ('A1','A2','B')}
    result['surface_keys'] = {key:[[fs[i]['code'],fs[i]['props'][:3]] for i in g[key]]
                              for key in ('A1','A2','B')}
    result['order'] = ['A1-A2','B']
    if g.get('shoulder_evidence') != 'solid_inner_perforated_outer':
        return dict(result,reason='需核实内挡肩与检具实际接触关系')
    if primary_face is not None:
        confirmed = [(a,r,dict(source='confirmed')) for a in g['C_candidates']
                     for r in a['profile'] if r['face'] == primary_face]
    else:
        confirmed = list(_registers(fs,g,filename,mates,components))
    if len(confirmed) != 1:
        return dict(result, reason='主孔需唯一的定心配合和同一配对件端面证据')
    axis,band,contact = confirmed[0]
    result['faces']['C'] = [band['face']]
    result['order'].append('C')
    result.update(complete=True,axis=dict(center=axis['line_point'],direction=axis['axis']),
                  diameter=band['diameter'],intervals=[band['interval']],contact=contact,fit=None)
    return result


def verify(fixture,proof,adjacent,*,fit=None,position_groups=None,position_targets=None):
    """核对读回的基准字母、投影边邻面、C 孔轴向区间、配合及关键孔位置度的引用次序。"""
    if not fixture.get('complete'):
        raise ValueError(fixture.get('reason','定位关系不完整'))
    names=fixture['faces']
    text=lambda z:''.join(s[0]for s in z['text']).replace(' ','')
    def require(value,message):
        if not value:raise ValueError(message)
    records=proof['records']
    labels={}
    datum_views={}
    for row in records:
        if row['kind']!=2 or text(row) not in names:continue
        letter=text(row)
        require(letter not in labels and len(row['targets'])==1,'基准重名或关联不唯一 '+letter)
        labels[letter]=row['targets'][0]
        datum_views[letter]=row['view']
    require(set(names)==set(labels),'检具基准不完整')
    for letter in ('A1','A2','B'):
        require(set(names[letter]).intersection(adjacent[letter]),'基准未落在接触面 '+letter)
        if 'surface_keys' in fixture:
            from math import dist
            link=labels[letter]
            require(link and link[0]=='edge' and len(link)>=3,'基准未关联支承边 '+letter)
            hits=[sig for sig,normal in fixture['surface_keys'][letter] for r in link[2]
                  if r[:2]==['face',4001] and abs(sig[1]-r[2])<.002
                  and dist(sig[2],r[3])<.003 and _dot(normal,r[4])>.99999]
            require(len(hits)==1,'读回基准支承面几何不匹配 '+letter)
    target=labels['C']
    d=fixture['diameter']
    direction=fixture['axis']['direction']
    # 直径智能尺寸上的基准通过属主视图、实际尺寸和两条相对母线逐级还原。
    if target[0]=='dimension':
        found=[r for r in records if r['view']==datum_views['C'] and r['kind']==4
               and r['name']==target[1] and abs(1000*r['dimension']['value']-d)<.001]
        require(len(found)==1,'C 未关联本视图的主孔尺寸')
        lines=found[0]['targets']
        require(len(lines)==2 and all(t[0]=='edge' and t[1][0]=='line' for t in lines),
                '主孔直径须实测两侧母线')
        left,right = [sorted(t[1][1:3],key=lambda p:_dot(p,direction)) for t in lines]
        from math import dist
        origin=fixture['axis']['center']
        require(all(abs(dist(a,b)-d)<.001 and
                    abs(_dot(a,direction)-_dot(b,direction))<.001 and
                    dist([(x+y)/2 for x,y in zip(a,b)],
                         [c+u*(_dot(a,direction)-_dot(origin,direction))
                          for c,u in zip(origin,direction)])<.001 for a,b in zip(left,right)),
                '主孔两侧母线不同轴或不在同一段')
        target=lines[0]
    require(target[0]=='edge' and target[1][0]=='line','须通过主孔剖视母线核实轴向区间')
    ends=target[1][1:3]
    interval=sorted(_dot(point,direction) for point in ends)
    require(any(max(abs(a-b) for a,b in zip(span,interval))<.01 for span in fixture['intervals']),
            'C 与实际止口轴向区间不同')
    for point in ends:
        delta=[x-c for x,c in zip(point,fixture['axis']['center'])]
        radial=_dot(delta,delta)-_dot(delta,direction)**2
        require(radial>0 and isclose(radial**.5,d/2,abs_tol=.001),'C 不在指定孔轴线')
    diam=[r for r in records if r['kind']==4 and r['view']==datum_views['C'] and target in r['targets']
          and abs(1000*r['dimension']['value']-d)<.001]
    require(len(diam)==1,'C 的配合直径尺寸不唯一')
    if fit is not None:require(fit in text(diam[0]),'主孔配合与本次确认不符')
    controls=[r for r in records if r['kind']==5 and '<IGTOL-POSI>' in text(r)]
    if position_targets is not None:
        actual=[(r['view'],r['targets'][0][1]) for r in controls
                if len(r['targets'])==1 and r['targets'][0][0]=='dimension']
        require(len(actual)==len(controls) and sorted(actual)==sorted(map(tuple,position_targets)),
                '位置度未关联实际安装孔组')
    pos=[text(r) for r in controls]
    if position_groups is not None:require(len(pos)==position_groups,'关键安装孔位置度数量不符')
    for row,s in zip(controls,pos):
        if 'frames' not in row:
            require(s.endswith(''.join(fixture['order'])),'位置度引用次序不符')
            continue
        frames=[r for r in row['frames'] if r['symbol']=='<IGTOL-POSI>']
        order=list(fixture['order'])
        require(frames and all(r['datums']==order+['']*(3-len(order)) for r in frames),
                '位置度共同基准分格或引用顺序不符')
    return dict(labels=sorted(labels),mount_controls=len(pos),diameter=d)
