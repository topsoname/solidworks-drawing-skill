"""Shared slot and pierced-hole stations on two independent plate axes (mm)."""
from collections import defaultdict
from math import dist

from process_chain import require
from process_compare import EPS


def _row_sets(centers, axis, along):
    """Use actual centres, never rounded dimensions or distance cutoffs."""
    rows = []
    for p in sorted(centers, key=lambda e: (e['point'][axis], e['point'][along])):
        x = p['point'][axis]
        if not rows or abs(rows[-1][0]['point'][axis]-x) > EPS:
            require(not rows or x-rows[-1][-1]['point'][axis] > EPS, '孔心坐标近似成串，不能唯一分行')
            rows.append([])
        rows[-1].append(p)
    for row in rows:
        row.sort(key=lambda e: e['point'][along])
        require(all(b['point'][along]-a['point'][along] > EPS for a,b in zip(row,row[1:])),
                '同一个实际中心不能重复计数')
    return rows


def _components(centers, links):
    """Group both directions at once so an intersection owns just one cross."""
    graph = {p['arc']: set() for p in centers}
    for a,b in links:
        graph[a].add(b)
        graph[b].add(a)
    groups, seen = [], set()
    for c in graph:
        if c in seen:
            continue
        todo, group = [c], []
        while todo:
            k = todo.pop()
            if k not in seen:
                seen.add(k)
                group.append(k)
                todo.extend(sorted(graph[k]-seen))
        groups.append([key for key in graph if key in group])
    return groups


def routing(stock, shape, datums, order, origin, row):
    """One coordinate per distinct station, anchored in the specified direction."""
    u,v = shape['across'],shape['depth']
    slots = shape['slots']
    centers = [dict(arc=slots[i]['arc'], point=slots[i]['center'][:], slot=i) for i in order]
    controls, links = [], []
    groups = defaultdict(list)
    holes = [h['key'] for h in stock['holes']]
    by_key = stock['front']
    require(set(holes) == {k for k,r in by_key.items() if not r['outer']},
            '存在未展开的板内轮廓')
    for key in sorted(holes, key=lambda k: tuple(by_key[k]['center'][i] for i in (v,u))):
        circle = by_key[key]
        require(not circle['endpoints'] and circle['sweep']==360. and
                stock['back'][key]['sweep']==360. and stock['walls'][key]['rev'] is True,
                '只对同一道下料中两面贯穿的整圆孔合标')
        centers.append(dict(arc=key, point=circle['center'][:]))
        groups[round(circle['diameter'],6)].append(key)
    for axis,other,datum,mode in ((u,v,origin,datums['positioning']),
                                  (v,u,row,datums.get('depth_positioning','common'))):
        stations = _row_sets(centers,axis,other)
        stations.sort(key=lambda s: abs(s[0]['point'][axis]-datum))
        previous, prior = datum, []
        for points in stations:
            level = points[0]['point'][axis]
            keys = [p['arc'] for p in points]
            links.extend([a,b] for a,b in zip(keys,keys[1:]))
            start, refs = (previous,prior) if mode=='chain' else (datum,[])
            require(abs(level-start)>EPS, '中心与起算面重合')
            controls.append(dict(role='spacing' if refs else 'locate', axis=axis,
                                 ends=[start,level], candidates=[refs,keys], mode=mode,
                                 value_mm=round(abs(level-start),6)))
            previous, prior = level, keys
    for arm in shape['arms']:
        controls.append(dict(role='arm',axis=v,edges=[arm['flat']],ends=arm['ends'][:],
                             value_mm=arm['length'],sign=arm['sign']))
    for diameter,keys in sorted(groups.items(), reverse=True):
        controls.append(dict(role='bore', members=keys, quantity=len(keys),
                             value_mm=diameter, suffix='贯穿'))
    return dict(centers=centers, links=links, components=_components(centers,links)), controls


def _match(r,s):
    if r['role']!=s['role'] or r.get('axis')!=s.get('axis') or abs(r['value']-s['value_mm'])>EPS:
        return False
    if s['role']=='arm':
        return r['short'] in s['edges'] and abs(r['opposite']-s['ends'][1])<=EPS
    if s['role']=='bore':
        return r['rim'] in s['members'] and r['quantity']==s['quantity'] and r['suffix']==s['suffix']
    points = s['candidates']
    if s['role']=='locate':
        return abs(r['datum']-s['ends'][0])<=EPS and r['rims'][0] in points[1]
    return any(all(key in row for key,row in zip(pair,points,strict=True))
               for pair in (r['rims'],r['rims'][::-1]))


def verify_routes(scheme, rows, splits=()):
    """Check every controlled interval and every shared endpoint in sheet space."""
    kinds = ('locate','spacing','arm','bore')
    allowed = list(splits)
    rest = [r for r in rows if r['role'] in kinds]
    checks, matches, joints, previous = [], [], [], {}
    for s in scheme['controls']:
        if s['role'] not in kinds:
            continue
        hits = [r for r in rest if _match(r,s)]
        if len(hits)!=1:
            checks.append(dict(kind='plate_station', expected=s,
                               detail='实测对象、控制跨度、贯穿说明或合标数量不符'))
            continue
        r, = hits
        matches.append(r['name'])
        rest.remove(r)
        if s.get('mode')!='chain':
            continue
        axis = s['axis']
        if axis in previous:
            a = previous[axis]
            gap = min(dist(p,q) for p in a['tips'] for q in r['tips'])
            info = dict(axis=axis, previous=a['name'], following=r['name'],
                        station=s['ends'][0], separation_mm=round(gap,8))
            if gap<=.003:
                joints.append(info)
            else:
                options = [item for item in allowed if item['axis']==axis and
                           abs(item['station']-info['station'])<=EPS and
                           abs(item['separation_mm']-gap)<.003 and item['reason']=='avoid_opening']
                if len(options)==1:
                    allowed.remove(options[0])
                else:
                    checks.append(dict(kind='plate_chain_break', **info, detail='同一定位链在纸面未共端'))
        previous[axis] = r
    for record in rest:
        checks.append(dict(kind='plate_unexpected',observed=record,detail='多余或误挂的板件标注'))
    if allowed:
        checks.append(dict(kind='plate_split',detail='原生尺寸未按避孔方案分开'))
    return dict(complete=not checks, matched=matches, joints=joints, splits=list(splits), checkpoints=checks)
