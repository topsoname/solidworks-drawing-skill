"""原生线性尺寸的整链排版。只改变箭头和位置，坐标均为图纸毫米。"""
from collections import defaultdict
from copy import deepcopy
from math import dist
from statistics import median

from sheet_layout import Layout, bounds, crosses, inside, overlap
from turret_clearance import _apply, _Index, _within
from turret_compact import interval, station

# 尺寸线端点按三位小数读回，匹配精度与图幅及字号无关。
EPS = .006
LEVEL = .025
# 现行模板的原生闭合箭头长 4.08 mm，双箭底之间另留少量空白。
HEAD = 4.08
TWO_HEADS = 2*HEAD+.16


def _segments(rows, scale):
    return {r['n']: dict(s, row=r) for r in rows if (s := interval(r, scale))}


def _links(spans):
    """只连接前段终点与后段起点。同起点、部分重叠、方向不同都不能拼接。"""
    starts = defaultdict(list)
    for name, s in spans.items():
        starts[s['angle'], round(s['lo'] / EPS)].append(name)
    for name, s in spans.items():
        i = round(s['hi'] / EPS)
        for j in (i-1, i, i+1):
            for other in starts[s['angle'], j]:
                if name != other and abs(s['hi']-spans[other]['lo']) < EPS:
                    yield name, other


def joints(annotations, views):
    """只统计共线相接的实际尺寸段，排除文字尾线、公差框和直径。"""
    out = set()
    for k, seq in annotations.items():
        if k not in views:
            continue
        spans = _segments(seq, views[k]['scale'])
        for a, b in _links(spans):
            if abs(spans[a]['lane']-spans[b]['lane']) < LEVEL:
                out.add((k, a, b))
    return out


def measured(proof):
    """从重建后实际显示的尺寸线重新判定。无需重新查询 CAD 或依赖选取顺序。"""
    views = {k: dict(scale=v['transform'][12]) for k, v in proof['views'].items()}
    rows = defaultdict(list)
    for r in proof['records']:
        d = r.get('dimension', {})
        if d.get('type') not in (2, 11, 12) or not r.get('placement'):
            continue
        rows[r['view']].append(dict(n=r['name'], t=4, type=d['type'], p=r['position'],
            hole=d.get('hole'), value=1000*d['value'],
            text=[[t[0],r['placement'][0][1]] for t in r.get('text',())] or [[r['placement'][0][1]]],
            line=[(*p,*q) for p,q in r['lines']]))
    return joints(rows, views)


def verify(proof, expected):
    missing = set(map(tuple, expected)) - measured(proof)
    if missing:
        raise ValueError('重建后连续尺寸链断开 ' + str(sorted(missing)[:5]))


def _local(s, p):
    u, v = s['axis']
    return p[0]*u+p[1]*v, p[1]*u-p[0]*v


def _profile(s, symbols):
    """分辨原生界线、理论正确尺寸框、尺寸线及尾段。支持读回时反向的线段。"""
    row = s['row']
    if row.get('par') or row.get('linked') or len(row['text']) != 1:
        return
    t, = row['text']
    if not t[0].strip() or '<MOD-DIAM>' in t[0] or t[0].startswith(('⌀','Φ','Ø')):
        return
    lo, hi, lane = s['lo'], s['hi'], s['lane']
    ends, frame, tail = {}, [], []
    for line in row['line']:
        a, b = line[:2], line[2:]
        p, x = _local(s, a)
        q, y = _local(s, b)
        if abs(p-q)<EPS and min(abs(p-lo), abs(p-hi))<EPS:
            if abs(x-lane) < abs(y-lane):
                a,b,x,y = b,a,y,x
            if abs(y-lane)>3.5 or abs(x-lane)<.02 or (x-lane)*(y-lane)>.02:
                return
            end = min((lo, hi), key=lambda z:abs(p-z))
            if end in ends:
                return
            ends[end] = (a, b, x)
        elif max(abs(x-lane),abs(y-lane))<EPS and (
                (abs(min(p,q)-lo)<EPS and abs(max(p,q)-hi)<EPS)
                or abs(max(p,q)-lo)<EPS or abs(min(p,q)-hi)<EPS):
            if min(p,q)<lo-EPS or max(p,q)>hi+EPS:
                tail.append(abs(p-q))
        elif row.get('tol') == 1:
            frame.append(line)
        else:
            return
    if len(ends)!=2 or len(frame) != (4 if row.get('tol')==1 else 0):
        return
    # 孔框、基准指针不能脱开所属尺寸独自移动。
    for z in symbols:
        for p in (z[:2], z[2:]):
            # 面公差可能与长界线共用投影线。只把真正接触尺寸线或框的指针视为联动。
            if (abs(_local(s,p)[1]-lane)<.03 or frame) and any(
                    inside(line, (p[0]-.03,p[1]-.03,p[0]+.03,p[1]+.03)) for line in row['line']):
                return
    offsets = [lane-x for _,_,x in ends.values()]
    direction = 0 if offsets[0]*offsets[1]<0 else (1 if offsets[0]>0 else -1)
    ink = bounds((t[0],0.,0.,t[3],t[4],0.),4,pad=.11)
    pos = _local(s, t[1:3])[0]-s['t']
    left, right = pos+ink[0], pos+ink[2]
    for line in frame:
        for p in (line[:2],line[2:]):
            at = _local(s,p)[0]-s['t']
            left, right = min(left, at-.12), max(right, at+.12)
    return dict(ends=ends, frame=frame, direction=direction, left=left, right=right,
                outside=(len(tail)==2 or row.get('side')==1))


def _routes(spans, links, delta):
    """现有链作为不可分的块。枚举分叉和可行子链，较长的接续优先。"""
    following = defaultdict(list)
    previous = defaultdict(list)
    for a,b in links:
        if abs(spans[a]['lane']-spans[b]['lane']) < LEVEL:
            following[a].append(b)
            previous[b].append(a)
    blocks = {}
    for first in sorted(spans):
        if previous[first]:
            continue
        block = [first]
        while len(following[block[-1]])==1:
            b, = following[block[-1]]
            if len(previous[b])!=1:
                break
            block.append(b)
        if following[block[-1]] or any(not spans[n].get('profile') for n in block):
            continue
        sides = {spans[n]['profile']['direction'] for n in block} - {0}
        if len(sides)<=1:
            blocks[first] = tuple(block)
    nexts = defaultdict(list)
    prevs = defaultdict(list)
    for a,b in links:
        if b in blocks:
            nexts[a].append(b)
            prevs[b].append(a)
    isolated = {a for a,b in blocks.items() if len(b)==1}

    def extend(path, count):
        for b in sorted(nexts[path[-1]]):
            group = path + blocks[b]
            levels = [spans[n]['lane'] for n in group]
            sides = {spans[n]['profile']['direction'] for n in group} - {0}
            if len(sides)!=1:
                continue
            # 远隔的层或原图内部的尺寸须有同一界线起点，不能只看投影坐标。
            p, q = spans[path[-1]], spans[b]
            same = abs(p['profile']['ends'][p['hi']][2]-q['profile']['ends'][q['lo']][2]) < EPS
            if not same and (abs(p['lane']-q['lane'])>delta or
                             not p['profile']['direction'] or not q['profile']['direction']):
                continue
            # 在分叉处不能只取最长链。例如 A 可接 B 或 C，而 C 已能接 D。
            # A-B、C-D 比 A-C-D 留下一个独立 B 更紧凑。
            left, right = set(group[:-1]), set(group[1:])
            orphan = sum(bool(prevs[n] or nexts[n]) and set(prevs[n])<=left and set(nexts[n])<=right
                         for n in isolated.difference(group))
            yield (orphan, -count, -len(group), max(levels)-min(levels), group)
            yield from extend(group, count+1)

    for block in blocks.values():
        yield from extend(block, 1)


def _witness(s, lane):
    u, v = s['axis']
    ls = []
    for a,b,x in s['profile']['ends'].values():
        d = lane-s['lane']
        if (lane-x)*(s['lane']-x)<=0:
            if s['profile']['direction']:
                return
            d -= 2*(_local(s,b)[1]-s['lane'])
        if abs(d)>LEVEL and abs(lane-x)<2.5:
            return
        ls.append((*a,b[0]-v*d,b[1]+u*d))
    return ls


def _arrow_collision(s, lane, a, b, outside):
    # 纸面毫米，包含标准箭头底宽与轮廓粗线的半宽。直边恰好止于箭头也算碰撞。
    for x,sign in ((s['lo'],1),(s['hi'],-1)):
        end = x+sign*(-HEAD if outside else HEAD)
        if inside((*a,*b),(min(x,end)-.06,lane-.7,max(x,end)+.06,lane+.7)):
            return True
    return False


def _crowded(index, main, s, lane):
    """尺寸线不能落在轮廓上。平行轮廓需同时给文字和箭头留白。"""
    area=(min(main[0],main[2])-5.,min(main[1],main[3])-5.,
          max(main[0],main[2])+5.,max(main[1],main[3])+5.)
    for _,role,line in index.static.near(area):
        if role=='axis':
            continue
        if crosses(line,main):
            return True
        a,b = _local(s,line[:2]), _local(s,line[2:])
        if _arrow_collision(s,lane,a,b,s['hi']-s['lo']<TWO_HEADS):
            return True
        lo,hi = sorted((a[0],b[0]))
        if (abs(a[1]-b[1])<EPS and -1.2 < a[1]-lane < 4.5 and
                min(s['hi'],hi)-max(s['lo'],lo)>.2):
            return True
    return False


def _hit_tip(k, s, static, geometry):
    """原图已连成链时也检查箭头。只取同视图的可见直边，避免用补全圆误判。"""
    main = (*station(s,s['lo']),*station(s,s['hi']))
    area=(min(main[0],main[2])-5.,min(main[1],main[3])-5.,
          max(main[0],main[2])+5.,max(main[1],main[3])+5.)
    for (view,i),role,line in static.near(area):
        if role!='e' or view!=k or geometry[k][i][1]!='l':
            continue
        a,b = _local(s,line[:2]), _local(s,line[2:])
        if _arrow_collision(s,s['lane'],a,b,s['profile']['outside']):
            return True
    return False


def _blocked_runs(k,spans,static,geometry):
    for band in _bands(spans):
        group = []
        for n in band['names']:
            if group and abs(spans[group[-1]]['hi']-spans[n]['lo'])>EPS:
                if len(group)>1 and any(_hit_tip(k,spans[i],static,geometry) for i in group):
                    yield group
                group = []
            group.append(n)
        if len(group)>1 and any(_hit_tip(k,spans[i],static,geometry) for i in group):
            yield group


def _places(s, first, last):
    """窄段先留在界线之间。只在开口端允许外置，禁止越过相邻段借位。"""
    g = s['profile']
    lo, hi, mid = s['lo'], s['hi'], (s['lo']+s['hi'])/2
    low, high = lo-g['left'], hi-g['right']
    old = s['t']
    if low <= high:
        yield max(low,min(high,mid))
        if low<=old<=high and abs(old-mid)>.05:
            yield old
        for j in range(1, min(21, int(hi-lo)+1)):
            for at in (mid-.5*j,mid+.5*j):
                if low<=at<=high:
                    yield at
    if first:
        if lo-abs(g['left'])-16 < old < lo-g['right']-1.:
            yield old
        for gap in (4.5, 3., 2.25, 6., 8.):
            yield lo-g['right']-gap
    if last:
        if hi-g['left']+1. < old < hi+abs(g['right'])+16:
            yield old
        for gap in (4.5, 3., 2.25, 6., 8.):
            yield hi-g['left']+gap

def _choice(k, group, spans, lane, index, limits, own):
    blocks, paths, boxes = [], [], []
    for n in group:
        s = spans[n]
        lo, hi = s['lo'], s['hi']
        if any(m not in group and o['angle']==s['angle'] and abs(lane-o['lane'])<5.8
               and min(o['hi'],hi)-max(o['lo'],lo)>.02 for m,o in spans.items()):
            return
        ls = _witness(s,lane)
        if not ls:
            return
        main = (*station(s,lo,lane), *station(s,hi,lane))
        if _crowded(index,main,s,lane):
            return
        ls.append(main)
        if any(index.crosses_text(line,own) for line in ls):
            return
        paths.extend(ls)
        blocks.append(ls)

    result = []
    cost = 0.
    for n, ls in zip(group, blocks):
        s = spans[n]
        g = s['profile']
        row = s['row']
        lo, hi = s['lo'], s['hi']
        # 相邻链段在共用端点可共用箭头。短段不能把两只宽箭头硬塞入尺寸线。
        outside = hi-lo < TWO_HEADS
        t, = row['text']
        for at in _places(s, n==group[0], n==group[-1]):
            xy = station(s, at, lane)
            dx,dy = xy[0]-row['p'][0], xy[1]-row['p'][1]
            if dist(row['p'][:2],xy)<.01 and outside==g['outside']:
                lines = row['line']
            else:
                lines = list(ls)
                for a,b,c,d in g['frame']:
                    lines.append((a+dx,b+dy,c+dx,d+dy))
                for e,edge,direction in ((lo,at+g['left'],-1),(hi,at+g['right'],1)):
                    reach = max(6.35 if outside else 0., (edge-e)*direction+.18)
                    if reach>.19:
                        lines.append((*station(s,e,lane),*station(s,e+direction*reach,lane)))
            box = bounds(t,4,dx,dy,pad=.11)
            if not _within(box,limits) or index.hit(bounds(t,4,dx,dy,pad=.24),own):
                continue
            if any(index.crosses_text(line,own) for line in lines):
                continue
            if any(overlap(box,b) or any(inside(l,b) for l in lines) for b in boxes):
                continue
            if any(inside(l,box) for l in paths if l not in ls):
                continue
            if not all(_within((x,y,x,y),limits) for l in lines for x,y in (l[:2],l[2:])):
                continue
            if g['frame'] and any(index.hit((x-.1,y-.1,x+.1,y+.1),own)
                                  for l in lines[3:7] for x,y in (l[:2],l[2:])):
                continue
            cost += .3*abs(at-(lo+hi)/2) + (0 if lo<at<hi else 5.)
            m = dict(view=k,name=n,xy=xy,line=lines)
            if outside!=g['outside'] or row.get('side') in (2,3):
                m['side'] = int(outside)
            boxes.append(box)
            paths.extend(lines[3:])
            if dist(row['p'][:2],xy)>.01 or outside!=g['outside']:
                result.append(m)
            break
        else:
            return
    if result:
        return cost, result


def _position(k, group, spans, index, limits, delta, *, displaced=False):
    levels = [spans[n]['lane'] for n in group]
    center = median(levels)
    own = {(k,n) for n in group}
    # 原层不通时改用附近的等间距空层。每项将完整界线、文字、框线和外伸段一并试排。
    lanes = {center,*levels}
    if displaced:
        lanes.update(center+d for distance in range(1,int(delta)+1)
                     for d in (distance,-distance))
    for n in group:
        level = spans[n]['lane']
        lanes.update(level+d for d in (-9.,-7.,-6.,-5.,-3.,3.,5.,6.,7.,9.))
    best = None
    for z in sorted(lanes,key=lambda v:(abs(v-center),v)):
        if max(abs(v-z) for v in levels)>max(delta,max(levels)-min(levels)):
            continue
        penalty = .25*sum(abs(v-z) for v in levels)+.35*abs(z-center)
        if best and penalty >= best[0]:
            continue
        plan = _choice(k,group,spans,z,index,limits,own)
        if plan:
            cost, result = plan
            score = cost+penalty
            if not best or score<best[0]:
                best = score,result
    if best:
        return best[1]


def _exchange(k, group, spans, index, limits, occupied, current, geometry, views,
              exclusions, details):
    """两段共用同一界线起点时，试把中间挡路的一条独立尺寸换到腾出的原层。"""
    if len(group)!=2:
        return
    a, b = (spans[n] for n in group)
    p, q = a['profile']['ends'][a['hi']], b['profile']['ends'][b['lo']]
    if abs(p[2]-q[2])>=EPS:
        return
    for incoming, kept in ((a,b),(b,a)):
        lane = kept['lane']
        block = [n for n,s in spans.items() if n not in group and s['angle']==a['angle']
                 and abs(s['lane']-lane)<5.8 and min(s['hi'],b['hi'])-max(s['lo'],a['lo'])>.02]
        if len(block)!=1 or block[0] in occupied:
            continue
        single, = block
        spare = spans[single]
        if not spare.get('profile') or spare['profile']['direction']!=kept['profile']['direction']:
            continue
        own = {(k,n) for n in (*group,single)}
        free = {n:s for n,s in spans.items() if n!=single}
        for shift in (0.,2.,-2.):
            trial = _choice(k,group,free,lane+shift,index,limits,own)
            if not trial:
                continue
            # 在局部副本同时回放三项。新链的箭头、偏差框、延长线均须给移开的尺寸让位。
            updates = {m['name']:m for m in trial[1]}
            changed = {**current,k:[deepcopy(row) if row['n'] in updates else row
                                    for row in current[k]]}
            altered = dict(spans)
            for row in changed[k]:
                name = row['n']
                if name in updates:
                    _apply(row,updates[name])
                    altered[name] = dict(spans[name],lane=lane+shift,row=row)
            check = _Index(changed,geometry,views,exclusions,details,index.static)
            for offset in (0.,2.,-2.,4.,-4.):
                pos = incoming['lane']+offset
                alternative = _choice(k,[single],altered,pos,check,limits,{(k,single)})
                if alternative:
                    return trial[1]+alternative[1]


def _bands(spans):
    rows = []
    for name,s in sorted(spans.items(),key=lambda kv:(kv[1]['angle'],kv[1]['lane'],kv[1]['lo'])):
        if (not rows or rows[-1]['angle']!=s['angle']
                or abs(s['lane']-rows[-1]['lane'])>LEVEL):
            rows.append(dict(angle=s['angle'],lane=s['lane'],lo=s['lo'],hi=s['hi'],names=[]))
        r = rows[-1]
        r['lo'], r['hi'] = min(r['lo'],s['lo']), max(r['hi'],s['hi'])
        r['names'].append(name)
    result = []
    for r in rows:
        r['names'].sort(key=lambda n:spans[n]['lo'])
        sides = {spans[n]['profile']['direction'] for n in r['names'] if spans[n].get('profile')}
        if not all(spans[n].get('profile') for n in r['names']) or len(sides)!=1 or 0 in sides:
            continue
        r['side'], = sides
        r['width'] = r['hi']-r['lo']
        result.append(r)
    return result


def _tighten(spans):
    """吸附相近的分段层，收回接链后腾出的整层空位。不改变两条尺寸链的内外顺序。"""
    rows = _bands(spans)
    for a in rows:
        names = a['names']
        level = median(spans[n]['lane'] for n in names)
        if max(abs(spans[n]['lane']-level) for n in names)>.01:
            yield names,level
        for b in rows:
            if a is b or a['angle']!=b['angle'] or a['side']!=b['side']:
                continue
            common = min(a['hi'],b['hi'])-max(a['lo'],b['lo'])
            gap = a['side']*(level-b['lane'])
            if (abs(gap)<=4.1 and common < -7 and a['width'] < b['width'] and
                    len(names)<len(b['names'])):
                yield names,b['lane']
            if (15.5 < gap <= 32 and min(len(names),len(b['names']))>=2 and
                    common > .65*max(a['width'],b['width'])):
                target = b['lane']+10*a['side']
                if not any(s['angle']==a['angle'] and n not in names and
                           (s['lane']-level)*(s['lane']-target)<0 and
                           min(a['hi'],s['hi'])>max(a['lo'],s['lo']) for n,s in spans.items()):
                    yield names,target


def plan(annotations, geometry, views, *, limits, exclusions=(), details=None,
         strokes=(), locked=(), delta=48.):
    """全图求解，只接受新增连接且不拆开现有链的方案。每个标注只返回一个最终位置。"""
    current = deepcopy(annotations)
    static = Layout({},geometry,{k:v['scale'] for k,v in views.items()},details=details)
    for i,line in enumerate(strokes):
        static.add(('axis',i),'axis',line)
    result = {}
    index = None
    seen = set()
    while True:
        state = tuple((k,r['n'],round(r['p'][0],4),round(r['p'][1],4),r.get('side'))
                      for k,seq in current.items() for r in seq
                      if r.get('type') in (2,11,12) and r.get('p'))
        if state in seen:
            raise ValueError('尺寸链排版未收敛')
        seen.add(state)
        updated = False
        for k,seq in sorted(current.items()):
            if k not in views:
                continue
            scale = views[k]['scale']
            spans = _segments(seq,scale)
            symbols = [line for row in seq if row['t'] in (2,5) for line in row.get('line',())]
            for n,s in spans.items():
                if (k,n) not in locked:
                    s['profile'] = _profile(s,symbols)
            old = list(_links(spans))
            joined = {n for a,b in old if abs(spans[a]['lane']-spans[b]['lane'])<LEVEL for n in (a,b)}
            used = set()
            for *_,group in sorted(_routes(spans,old,delta)):
                if used.intersection(group):
                    continue
                if index is None:
                    index = _Index(current,geometry,views,exclusions,details,static)
                steps = _position(k,group,spans,index,limits,delta)
                if not steps:
                    steps = _exchange(k,group,spans,index,limits,joined|used,current,
                                      geometry,views,exclusions,details)
                if not steps:
                    continue
                for m in steps:
                    n = m['name']
                    row = spans[n]['row']
                    _apply(row,m)
                    spans[n].update(interval(row,scale))
                    result.setdefault((k,n),{}).update(m)
                used.update(group)
                used.update(m['name'] for m in steps)
                index = None
                updated = True
            if used:
                continue
            for group in _blocked_runs(k,spans,static,geometry):
                if index is None:
                    index = _Index(current,geometry,views,exclusions,details,static)
                steps = _position(k,group,spans,index,limits,delta,displaced=True)
                if not steps:
                    continue
                for m in steps:
                    n = m['name']
                    _apply(spans[n]['row'],m)
                    result.setdefault((k,n),{}).update(m)
                index = None
                updated = True
                used.update(group)
                break
            if used:
                continue
            for names,lane in _tighten(spans):
                if index is None:
                    index = _Index(current,geometry,views,exclusions,details,static)
                trial = _choice(k,names,spans,lane,index,limits,{(k,n) for n in names})
                if not trial:
                    continue
                for m in trial[1]:
                    n = m['name']
                    _apply(spans[n]['row'],m)
                    result.setdefault((k,n),{}).update(m)
                updated = True
                index = None
                break
        if not updated:
            break
    if result and not joints(annotations,views) <= joints(current,views):
        raise ValueError('排版没有保留原尺寸链接点')
    return list(result.values())


def recover(annotations, geometry, views, expected, *, limits, exclusions=(), details=None, strokes=()):
    """原生尺寸被相邻编辑带离原层时，只恢复既有的接点。禁止按数值、最近标注猜测。"""
    original = joints(annotations,views)
    missing = set(map(tuple,expected))-original
    if not missing:
        return []
    current = deepcopy(annotations)
    static = Layout({},geometry,{k:v['scale'] for k,v in views.items()},details=details)
    for i,line in enumerate(strokes):
        static.add(('axis',i),'axis',line)
    moves = {}
    for k in sorted({t[0] for t in missing}):
        rows = current[k]
        spans = _segments(rows,views[k]['scale'])
        eligible = set(_links(spans))
        graph = defaultdict(set)
        for q,a,b in original | missing:
            if q!=k:
                continue
            if (a,b) not in eligible:
                raise ValueError(f'{k}/{a}/{b} 测量方向、实际端点或引用已不同，不能强接')
            graph[a].add(b)
            graph[b].add(a)
        symbols = [l for r in rows if r['t'] in (2,5) for l in r.get('line',())]
        roots = {a for q,a,_ in missing if q==k}
        while roots:
            seen,stack = set(),[min(roots)]
            while stack:
                n = stack.pop()
                if n not in seen:
                    seen.add(n)
                    stack.extend(graph[n])
            roots.difference_update(seen)
            group = sorted(seen,key=lambda n:(spans[n]['lo'],n))
            if not all((a,b) in eligible for a,b in zip(group,group[1:])):
                raise ValueError(f'{k}/{group} 尺寸链存在分支')
            for n in group:
                s = spans[n]
                s['profile'] = _profile(s,symbols)
                if not s['profile']:
                    raise ValueError(f'{k}/{n} 含联动框或未知界线，无法安全调层')
            index = _Index(current,geometry,views,exclusions,details,static)
            own = {(k,n) for n in group}
            options = []
            for lane in sorted({spans[n]['lane'] for n in group}):
                trial = _choice(k,group,spans,lane,index,limits,own)
                if trial:
                    extent = sum(abs(lane-x) for n in group
                                 for _,_,x in spans[n]['profile']['ends'].values())
                    options.append(((len(trial[1]),trial[0],extent),trial[1]))
            if options:
                action = min(options,key=lambda pair:pair[0])[1]
            else:
                action = _position(k,group,spans,index,limits,12.,displaced=True)
            if not action:
                raise ValueError(f'{k}/{group} 没有整链可用的空层')
            for m in action:
                _apply(spans[m['name']]['row'],m)
                moves[k,m['name']] = m
            spans = _segments(rows,views[k]['scale'])
    if not (original|missing)<=joints(current,views):
        raise ValueError('整链复位后仍有未接续的界线')
    return list(moves.values())


def stabilize(batch, annotations, geometry, views, layout, moved, **options):
    """在本次写入内校正邻项漂移。只读链段的当前位置，有位移才重取受影响视图。"""
    from turret_clearance import project_moves
    from turret_moves import _xy
    wanted = {tuple(t) for t in layout['joints']}
    if not wanted:
        return moved,0
    current = project_moves(annotations,layout['moves'])
    affected = defaultdict(set)
    for k,a,b in wanted:
        affected[k].update((a,b))
    def drift():
        changed = set()
        for k,names in affected.items():
            lookup = {r['n']:r['p'] for r in current[k]}
            for n in sorted(names):
                if dist(_xy(batch.ob[k][n]),lookup[n][:2])>.012:
                    changed.add(k)
                    break
        return changed
    changed = drift()
    if not changed:
        return moved,0
    for k in changed:
        seq = []
        for a in batch.ob[k].values():
            r = batch.api['anno4'](batch.b,k,a,True)
            if r['t']==4:
                r['type'] = a.GetSpecificAnnotation.Type2
            seq.append(r)
        current[k] = seq
    repair = recover(current,geometry,views,wanted,**options)
    actual = {(r['view'],r['name']):r for r in moved}
    if repair:
        for r in batch.drag(repair):
            ident = r['view'],r['name']
            if ident in actual and actual[ident]['locked']!=r['locked']:
                raise ValueError(f'{ident} 调层时原尺寸关联改变')
            actual.setdefault(ident,{}).update(r)
        current = project_moves(current,repair)
        if drift():
            raise ValueError('整链校正后附近尺寸再次滑移，停止写入')
    if 'endpoints' in layout:
        from turret_short import dot_plan
        layout['endpoints'] = dot_plan(current,geometry,views,details=options.get('details'))
    return list(actual.values()),len(repair)
