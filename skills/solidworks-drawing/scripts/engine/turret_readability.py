"""从孔标注沿实际尺寸界线评估孔位是否好找。只调整整链位置，不更改测量对象。"""
from collections import defaultdict
from copy import deepcopy
from math import dist

from sheet_layout import Layout, crosses
from turret_clearance import _Index, _apply
from turret_compact import station
from turret_continuous import _segments, _profile, _choice, _links, _local, LEVEL, EPS, joints


def anchors(annotations, geometry, views, supports, completed):
    """按已核实的孔口引用登记两向定位。无直接引用时不从重合投影推断孔属。"""
    result = []
    for k, seq in annotations.items():
        if k not in views:
            continue
        meta = views[k]
        mat = meta.get('mat')
        if not mat or len(mat)<13 or abs(meta['scale']-mat[12])>1.e-7:
            continue
        spans = _segments(seq,meta['scale'])
        by_edge = defaultdict(list)
        for n in spans:
            for i in supports.get(k,{}).get(n,()):
                if type(i) is int:
                    by_edge[i].append(n)
        names = {r['n'] for r in seq}
        for h in completed:
            if h.get('view')!=k or not h.get('binding') or h.get('role')=='reverse':
                continue
            idx = h.get('edge')
            if type(idx) is not int or idx not in by_edge:
                continue
            g = geometry[k].get(idx)
            actual,label = h['binding']
            if label not in names or (meta.get('name') and actual!=meta['name']):
                continue
            if not g or len(g)<10 or g[0]!=idx or g[1]!='c' or not h.get('center'):
                continue
            p = [mat[j+9]*1000 + mat[12]*sum(x*u for x,u in zip(g[9],mat[j:9:3]))
                 for j in range(3)]
            if dist(p[:2],g[2:4])>.015 or abs(p[2]-g[6])>.015 or dist(p[:2],h['center'][:2])>.015:
                continue
            for n in sorted(set(by_edge[idx])):
                s = spans[n]
                t,_ = _local(s,p)
                if min(abs(t-s['lo']),abs(t-s['hi']))<EPS:
                    result.append(dict(view=k,hole=label,dimension=n,point=p[:2]))
    return result


def _trace(anchor, s, index, omit=()):
    """按孔心至定位尺寸线的路径计数，一项标注的多条线只算一次。"""
    p = anchor['point']
    at, _ = _local(s,p)
    line = (*p,*station(s,at))
    k = anchor['view']
    skip = {(k,anchor['hole']),(k,anchor['dimension'])}
    hits = {key for key,_,edge in index.near(line)
            if key not in skip and key not in omit and crosses(line,edge)}
    length = dist(line[:2],line[2:])
    height = max(1.,s['row']['text'][0][4])
    # 以下用字号折算，是排版择优的启发条件，不是加工或制图标准限值。
    hard = (length>=16*height and len(hits)>=5) or len(hits)>=9
    return dict(distance=round(length,2),intersections=len(hits),
                cost=length/height+2*len(hits),review=hard)


def _connected(spans):
    graph = defaultdict(set)
    for a,b in _links(spans):
        if abs(spans[a]['lane']-spans[b]['lane'])<LEVEL:
            graph[a].add(b)
            graph[b].add(a)
    groups = {}
    for n in spans:
        if n in groups:
            continue
        seen, stack = set(),[n]
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend(graph[node])
        chain = tuple(sorted(seen,key=lambda t:(spans[t]['lo'],t)))
        for t in chain:
            groups[t] = chain
    return groups


def review(annotations, views, links):
    """把难追的孔同其定位尺寸、连接尺寸放在一起，供增设同向投影或分张时选取。"""
    layout = Layout(annotations,{},{})
    found = defaultdict(list)
    for k,seq in annotations.items():
        if k not in views:
            continue
        spans = _segments(seq,views[k]['scale'])
        chain = _connected(spans)
        for link in links:
            if link['view']!=k:
                continue
            n = link['dimension']
            if n not in spans:
                continue
            detail = _trace(link,spans[n],layout)
            found[k,link['hole']].append(dict(chain=chain[n],dimension=n,**detail))
    return [dict(view=k,hole=h,dimensions=sorted({n for r in seq for n in r['chain']}),
                 difficult=[r['dimension'] for r in seq if r['review']])
            for (k,h),seq in sorted(found.items()) if any(r['review'] for r in seq)]


def review_rebuilt(proof, meta, links):
    """以重建后的实际线段复核，沿用本轮已核实的孔口和尺寸关系，不再访问 CAD。"""
    aliases = {v['n']:k for k,v in meta.items()}
    views = {aliases[n]:dict(scale=rec['transform'][12]) for n,rec in proof['views'].items()}
    rows = defaultdict(list)
    for item in proof['records']:
        k = aliases[item['view']]
        dim = item.get('dimension',{})
        rows[k].append(dict(n=item['name'],t=item['kind'],p=item['position'],
            type=dim.get('type'),value=dim.get('value',0)*1000,hole=dim.get('hole'),
            line=[(*a,*b) for a,b in item.get('lines',())],
            text=[[s,x,y,0.,h,a] for (s,h),((x,y),a) in
                  zip(item.get('text',()),item.get('placement',()))]))
    return review(rows,views,links)


def _pass(annotations, geometry, views, links, *, limits, exclusions=(), details=None,
          strokes=(), locked=()):
    """先试近侧空层，优先减少读图时沿界线穿过的其它标注。已接链的尺寸整体让位。"""
    if not links:
        return []
    current = deepcopy(annotations)
    static = Layout({},geometry,{k:v['scale'] for k,v in views.items()},details=details)
    from turret_proximity import geometry_hulls
    hulls = geometry_hulls(static)
    for i,line in enumerate(strokes):
        static.add(('axis',i),'axis',line)
    moves = []
    index = None
    for k,seq in sorted(current.items()):
        if k not in views:
            continue
        scale = views[k]['scale']
        spans = _segments(seq,scale)
        chain = _connected(spans)
        batches = defaultdict(list)
        for h in links:
            if h['view']==k and h['dimension'] in spans:
                batches[chain[h['dimension']]].append(h)
        symbols = [l for r in seq if r['t'] in (2,5) for l in r.get('line',())]
        for names,batch in batches.items():
            if any((k,n) in locked for n in names):
                continue
            if any(abs(spans[a]['hi']-spans[b]['lo'])>=EPS for a,b in zip(names,names[1:])):
                continue
            for n in names:
                spans[n]['profile'] = _profile(spans[n],symbols)
            if not all(spans[n]['profile'] for n in names):
                continue
            dirs = {spans[n]['profile']['direction'] for n in names}
            if len(dirs)!=1 or not all(dirs):
                continue
            if index is None:
                index = _Index(current,geometry,views,exclusions,details,static)
            own = {(k,n) for n in names}
            def assess(lane):
                return [_trace(h,dict(spans[h['dimension']],lane=lane),index.layout,own) for h in batch]
            level = spans[names[0]]['lane']
            before = assess(level)
            if not any(info['review'] for info in before):
                continue
            sign, = dirs
            base = max(sign*x for n in names for _,_,x in spans[n]['profile']['ends'].values())
            # 外围定位链不为缩短距离穿回实体内部。与投影边、中心符号保持读数间距。
            if hulls.get(k):
                outer = max(sign*_local(spans[names[0]],p)[1] for p in hulls[k])
                if sign*level > outer:
                    base = max(base,outer)
            room = sign*level-base
            best = None
            for d in range(6,int(room)-4,2):
                target = sign*(base+d)
                # 禁止为缩短一条线而把相邻独立尺寸拼成假链。
                if any(other not in names and abs(o['lane']-target)<LEVEL and
                       o['angle']==spans[names[0]]['angle'] for other,o in spans.items()):
                    continue
                proposal = _choice(k,names,spans,target,index,limits,own)
                if not proposal:
                    continue
                after = assess(target)
                if any(v['intersections']>u['intersections'] for u,v in zip(before,after)):
                    continue
                gain = sum(u['cost']-v['cost'] for u,v in zip(before,after))
                ranking = (sum(r['review'] for r in after),-gain+.25*proposal[0])
                if gain>=3 and (best is None or ranking<best[0]):
                    best = ranking,proposal[1]
            if best:
                for m in best[1]:
                    _apply(spans[m['name']]['row'],m)
                    moves.append(m)
                spans = _segments(seq,scale)
                index = None
    if moves and not joints(annotations,views)<=joints(current,views):
        raise ValueError('孔位排版改变了已建立的尺寸链')
    return moves


def plan(annotations, geometry, views, links, **options):
    """只有界线变短才让位。离线用尽前一组释放的空层，每个原生尺寸只移动一次。"""
    if not links:
        return []
    from turret_clearance import project_moves
    current = annotations
    final = {}
    while True:
        steps = _pass(current,geometry,views,links,**options)
        if not steps:
            return list(final.values())
        current = project_moves(current,steps)
        for m in steps:
            final.setdefault((m['view'],m['name']),{}).update(m)
