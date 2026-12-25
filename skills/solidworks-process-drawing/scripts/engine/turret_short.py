"""窄段优先内置数字，分开处理箭头方向和端点形式。尺寸与工艺值不变。"""
from collections import defaultdict
from copy import deepcopy
from math import dist

from association_guard import require
from sheet_layout import Layout, bounds, inside
from turret_clearance import _Index, _apply, _within
from turret_compact import station
from turret_continuous import (EPS, LEVEL, HEAD, TWO_HEADS, joints, _choice, _profile,
                               _local, _segments, _witness)
from turret_readability import _connected


def _fits(s, at):
    g = s['profile']
    return at+g['left']>=s['lo']-EPS and at+g['right']<=s['hi']+EPS


def _narrow(s):
    g = s['profile']
    length = s['hi']-s['lo']
    return (g and not s['row'].get('tol') and length<=max(TWO_HEADS,6*s['row']['text'][0][4])
            and length >= g['right']-g['left']+.16-EPS)


def _need(s):
    if not _narrow(s):
        return False
    return (not _fits(s,s['t']) or
            (s['hi']-s['lo']<TWO_HEADS and s['row'].get('side')!=1))


def _crossed(index,s,lane,own):
    """比较箭头本体和界线相交的数量，共用的界线端点不重复计算。"""
    count = 0
    outside = s['hi']-s['lo']<TWO_HEADS
    for at,sign in ((s['lo'],-1),(s['hi'],1)):
        d = sign if outside else -sign
        tip = (*station(s,at+d*.12,lane),*station(s,at+d*HEAD,lane))
        for key,_,line in index.layout.near(tip):
            if key in own:
                continue
            a,b = _local(s,line[:2]),_local(s,line[2:])
            x,y = sorted((at+.12*d,at+HEAD*d))
            if abs(a[1]-b[1])>.03 and inside((*a,*b),(x,lane-.47,y,lane+.47)):
                count += 1
    return count


def _trial(k, names, needed, spans, index, limits, lane):
    own = {(k,n) for n in names}
    trial = _choice(k,names,spans,lane,index,limits,own)
    if not trial:
        return
    proposed = {m['name']:m for m in trial[1]}
    wins = changes = 0
    for n in names:
        s = spans[n]
        target = proposed.get(n)
        at = _local(s,target['xy'])[0] if target else s['t']
        if _fits(s,s['t']) and not _fits(s,at):
            return
        if n not in needed:
            continue
        if not _fits(s,at) or not target:
            return
        wins += 1
        changes += _crossed(index,s,lane,own)
    return (-wins,changes,abs(lane-spans[names[0]]['lane']),trial[0]),trial[1]


def _local_fit(k,s,index,limits):
    """同层长链中有不可移动项时，仍可只改本段的箭头和字位。"""
    row = s['row']
    own = {(k,row['n'])}
    lo,hi = s['lo'],s['hi']
    g = s['profile']
    lane = s['lane']
    outside = hi-lo<TWO_HEADS
    if not g['ends'] or g['frame']:
        return
    at = (lo+hi)*.5
    at = max(lo-g['left'],min(at,hi-g['right']))
    if not _fits(s,at):
        return
    pos = station(s,at)
    dx,dy = pos[0]-row['p'][0],pos[1]-row['p'][1]
    b = bounds(row['text'][0],4,dx,dy,pad=.15)
    if not _within(b,limits) or index.hit(b,own):
        return
    lines = _witness(s,lane)
    if not lines:
        return
    lines.append((*station(s,lo),*station(s,hi)))
    if outside:
        for edge,sign in ((lo,-1),(hi,1)):
            x,y = station(s,edge+sign*6.35)
            tail = (*station(s,edge),x,y)
            if index.crosses_text(tail,own) or not _within((x,y,x,y),limits):
                return
            lines.append(tail)
    return dict(view=k,name=row['n'],xy=pos,line=lines,side=int(outside))


def _trade(k, group, spans, seq, current, geometry, views, limits, exclusions, details, index, locked):
    """一条界线挡住短段时，局部互换平行整链的次序，保持原层数及原来的图幅占用。"""
    from itertools import permutations
    root = spans[group[0]]
    sign = root['profile']['direction']
    if not sign or any(_fits(spans[n],spans[n]['t']) for n in group):
        return
    mid = (root['hi']+root['lo'])*.5
    symbols = [l for r in seq if r['t'] in (2,5) for l in r.get('line',())]
    neighbors = []
    for other in set(_connected(spans).values()):
        a,b = spans[other[0]],spans[other[-1]]
        if (a['angle']!=root['angle'] or abs(a['lane']-root['lane'])>40 or
            not a['lo']-7<mid<b['hi']+7 or b['hi']-a['lo']>45):
            continue
        if any(abs(spans[n]['hi']-spans[m]['lo'])>=EPS for n,m in zip(other,other[1:])):
            continue
        for n in other:
            spans[n]['profile'] = _profile(spans[n],symbols)
        if any(not spans[n]['profile'] or (k,n) in locked or spans[n]['row'].get('tol')
               or spans[n]['profile']['direction']!=sign for n in other):
            continue
        neighbors.append(other)
    if group not in neighbors or not 2<=len(neighbors)<=4:
        return
    neighbors.sort(key=lambda q:(sign*spans[q[0]]['lane'],q),reverse=True)
    lanes = [spans[q[0]]['lane'] for q in neighbors]
    if min(abs(x-y) for x,y in zip(lanes,lanes[1:]))<5.8:
        return
    skip = {n for q in neighbors for n in q}
    kept = {m:s for m,s in spans.items() if m not in skip}
    unbound = [r for r in seq if r['n'] not in skip]
    # 从最外层向内试排，后放的数字必须避让已经确定的外层界线。
    cost = lambda qs: sum(abs(lane-spans[q[0]]['lane']) for lane,q in zip(lanes,qs))
    for order in sorted(permutations(neighbors),key=cost):
        if order[0]!=group:
            continue
        rows,placed,plans = list(unbound),dict(kept),[]
        for names,lane in zip(order,lanes):
            placed.update({n:spans[n] for n in names})
            test = _Index({**current,k:rows},geometry,views,exclusions,details,index.static)
            trial = _choice(k,names,placed,lane,test,limits,{(k,n) for n in names})
            updates = {m['name']:m for m in trial[1]} if trial else {}
            if not updates and abs(lane-spans[names[0]]['lane'])>=LEVEL:
                break
            ok = True
            for n in names:
                s = spans[n]
                row = deepcopy(s['row'])
                if n in updates:
                    _apply(row,updates[n])
                at = _local(s,row['p'])[0]
                if ((n in group or _fits(s,s['t'])) and not _fits(s,at)):
                    ok = False
                    break
                if n not in updates and (any(test.hit(bounds(t,4,pad=.11),()) for t in row['text'])
                              or any(test.crosses_text(l,()) for l in row['line'])):
                    ok = False
                    break
                rows.append(row)
                placed[n] = dict(s,row=row,lane=lane)
            if not ok:
                break
            plans.extend(updates.values())
        else:
            return plans


def plan(annotations, geometry, views, *, limits, exclusions=(), details=None, strokes=(), locked=()):
    """既检查单段也检查已成链尺寸。先用原层，受阻才整链就近改层，不将既有内置数字挤出。"""
    current = deepcopy(annotations)
    static = Layout({},geometry,{k:m['scale'] for k,m in views.items()},details=details)
    for i,ln in enumerate(strokes):
        static.add(('axis',i),'axis',ln)
    before = joints(annotations,views)
    moves = []
    index = None
    for k,seq in sorted(current.items()):
        if k not in views:
            continue
        scale = views[k]['scale']
        spans = _segments(seq,scale)
        symbols = [l for r in seq if r['t'] in (2,5) for l in r.get('line',())]
        chains = sorted(set(_connected(spans).values()))
        frozen = set(locked)
        for names in chains:
            for n in names:
                s = spans[n]
                s['profile'] = _profile(s,symbols)
            needed = {n for n in names if (k,n) not in frozen and _need(spans[n])}
            if not needed:
                continue
            if index is None:
                index = _Index(current,geometry,views,exclusions,details,static)
            first = spans[names[0]]
            best = None
            if (all(spans[n]['profile'] and (k,n) not in frozen for n in names) and
                    all(abs(spans[a]['hi']-spans[b]['lo'])<EPS for a,b in zip(names,names[1:]))):
                offsets = [0.]
                if any(not _fits(spans[n],spans[n]['t']) for n in needed):
                    # 邻层优先，外放不得无限制拉长尺寸界线。
                    sign = first['profile']['direction'] or 1
                    offsets += [d*j for j in (1,2,4,6,8,9,10,12,15,18,20,24,27,30,32,36)
                                for d in (-sign,sign)]
                for d in offsets:
                    lane = first['lane']+d
                    if d and any(o['angle']==first['angle'] and m not in names
                                 and abs(o['lane']-lane)<LEVEL for m,o in spans.items()):
                        continue
                    trial = _trial(k,names,needed,spans,index,limits,lane)
                    if trial and (best is None or trial[0]<best[0]):
                        best = trial
                    if best and best[0][1]==0:
                        break
            if not best and len(names)==1 and not _fits(first,first['t']):
                traded = _trade(k,names,spans,seq,current,geometry,views,limits,
                                exclusions,details,index,frozen)
                if traded:
                    best = None,traded
            if best:
                changes = best[1]
            else:
                changes = []
                for n in sorted(needed):
                    s = spans[n]
                    pos = _local_fit(k,s,index,limits)
                    if pos:
                        changes.append(pos)
                        _apply(s['row'],pos)
                        index = _Index(current,geometry,views,exclusions,details,static)
            if changes:
                if best:
                    for m in changes:
                        _apply(spans[m['name']]['row'],m)
                moves.extend(changes)
                frozen.update((k,m['name']) for m in changes)
                index = None
                spans = _segments(seq,scale)
    if moves and not before<=joints(current,views):
        raise ValueError('调整窄段箭头导致整链断开')
    return moves


def _obstruction(index,geometry,k,s,edge,sign):
    """只用实有的直边与界线，避免将遮蔽圆的推测轮廓当成箭头障碍。"""
    at = s[edge]
    segment = (*station(s,at),*station(s,at+sign*HEAD))
    x,y,u,v = segment
    near = (min(x,u)-.7,min(y,v)-.7,max(x,u)+.7,max(y,v)+.7)
    a,b = sorted((at+sign*.12,at+sign*HEAD))
    lane = s['lane']
    box = (a,lane-.56,b,lane+.56)
    for (view,i),role,line in index.static.near(near):
        if role!='e' or view!=k or geometry[k][i][1]!='l':
            continue
        p,q = _local(s,line[:2]),_local(s,line[2:])
        if inside((*p,*q),box):
            return True
    # 一条偶然相交的线不改端点。两条不同位置的横线同时切到一个短箭头时，字与箭头难辨。
    cuts = set()
    for key,_,line in index.layout.near(near):
        if key==(k,s['row']['n']):
            continue
        p,q = _local(s,line[:2]),_local(s,line[2:])
        if abs(p[0]-q[0])<EPS and inside((*p,*q),box):
            cuts.add(round(p[0],2))
    return len(cuts)>=2


def outside_reach(s, end):
    """从显示数据量取该端的外伸，单位为纸面毫米，保留箭底所需长度。"""
    at=s[end]
    sign=-1 if end=='lo' else 1
    reach=HEAD+.30
    for line in s['row'].get('line',()):
        (x,y),(u,v)=_local(s,line[:2]),_local(s,line[2:])
        if max(abs(y-s['lane']),abs(v-s['lane']))>EPS:
            continue
        if min(abs(x-at),abs(u-at))<EPS:
            reach=max(reach,sign*(x-at),sign*(u-at))
    return reach


def common_dot(p,q,blocked_left=False,blocked_right=False):
    """两外置箭头在共同端挤进邻段时才合用实心点。先核实同一尺寸线的同一点。"""
    if (p['angle']!=q['angle'] or abs(p['lane']-q['lane'])>=EPS
            or abs(p['hi']-q['lo'])>=EPS):
        return False
    if any(s['row'].get('side')!=1 or s['row'].get('tol') or
           s['row'].get('locked_ends') or s['row'].get('linked') for s in (p,q)):
        return False
    return (blocked_left or blocked_right or
            q['hi']-q['lo']<=outside_reach(p,'hi')+EPS or
            p['hi']-p['lo']<=outside_reach(q,'lo')+EPS)


def dot_plan(annotations,geometry,views,*,details=None):
    """两个短段共用端若箭底越过下一界线，在两段同一端用圆点。单端受轮廓挤压也单独判别。"""
    index = _Index(annotations,geometry,views,(),details)
    result = []
    for k,rows in sorted(annotations.items()):
        if k not in views:
            continue
        spans = _segments(rows,views[k]['scale'])
        symbols = [l for r in rows if r['t'] in (2,5) for l in r.get('line',())]
        blocked = {}
        for n,s in spans.items():
            s['profile'] = _profile(s,symbols)
            if (s['row'].get('locked_ends') or not _narrow(s) or not _fits(s,s['t']) or s['hi']-s['lo']>=TWO_HEADS or
                    not s['profile']['outside'] or s['row'].get('side')!=1):
                continue
            blocked[n] = {e:_obstruction(index,geometry,k,s,e,d) for e,d in (('lo',-1),('hi',1))}
        for group in sorted(set(_connected(spans).values())):
            requested = defaultdict(set)
            if len(group)==1 and group[0] in blocked:
                n, = group
                for end,why in blocked[n].items():
                    if why and not all(blocked[n].values()):
                        requested[n].add(end)
            for a,b in zip(group,group[1:]):
                if a not in blocked or b not in blocked:
                    continue
                p,q = spans[a],spans[b]
                if common_dot(p,q,blocked[a]['hi'],blocked[b]['lo']):
                    requested[a].add('hi')
                    requested[b].add('lo')
            for n,ends in sorted(requested.items()):
                s = spans[n]
                points = [station(s,s[side]) for side in ('lo','hi')]
                result.append(dict(view=k,name=n,ends=points,styles=[3 if side in ends else 1
                                    for side in ('lo','hi')],value=s['row']['value']))
    return result


def _match_heads(a,job):
    """按纸面实际端点对应 SW 的两只箭头。API 返回顺序可以与尺寸增量方向相反。"""
    dim = a.GetSpecificAnnotation
    require(a.GetType==4 and not a.IsDangling and dim.Type2 in (2,11,12)
            and not dim.GetOverride and not dim.IsHoleCallout
            and job.get('arrow_side',1) in (0,1,3) and dim.ArrowSide==job.get('arrow_side',1)
            and abs(dim.GetDimension2(0).SystemValue*1000-job['value'])<.0001,
            '箭头没有对应原始线性尺寸')
    data = a.GetDisplayData
    require(data.GetArrowHeadCount==2,'未能唯一识别两端箭头')
    heads = [data.GetArrowHeadAtIndex(i) for i in range(2)]
    order = []
    for item in heads:
        matches = [i for i,p in enumerate(job['ends']) if dist(p,[1000*z for z in item[:2]])<.045]
        require(len(matches)==1 and matches[0] not in order,'原生箭头与两端界线不对应')
        order.append(matches[0])
    return [int(q[8]) for q in heads],[job['styles'][i] for i in order]


def _native(views,plan):
    by_view = defaultdict(set)
    for job in plan:
        by_view[job['view']].add(job['name'])
    targets = {}
    for k,names in by_view.items():
        for a in views[k].GetAnnotations or ():
            if a.GetType!=4:
                continue
            name = a.GetName
            if name in names:
                require((k,name) not in targets,'同视图存在多项同名尺寸')
                targets[k,name] = a
    require(len(targets)==len(plan),'缺失窄段箭头尺寸')
    return targets


def apply_dots(batch,plan):
    """先核对整组箭头与尺寸对象，已有样式不重复改，保留公司模板和文档默认值。"""
    if not plan:
        return 0
    from association_guard import same_entities
    batch.api['require_copy'](batch.m)
    targets = _native(batch.b.V,plan)
    work = []
    for job in plan:
        k,n = job['view'],job['name']
        a = targets[k,n]
        require(a==batch.ob[k][n],'箭头原生尺寸已被替换')
        current,want = _match_heads(a,job)
        if current!=want:
            refs = list(a.GetAttachedEntities3 or ())
            require(refs and all(e is not None for e in refs) and current==[1,1],
                    '不能覆盖其他箭头样式或缺少原始引用')
            work.append((a,job,refs,want))
    for a,job,refs,want in work:
        require(a.GetSpecificAnnotation.SetArrowHeadStyle2(False,*want),'原生端点样式未生效')
        require(same_entities(refs,a.GetAttachedEntities3 or ()) and _match_heads(a,job)[0]==want,
                '箭头样式、实测尺寸或关联发生变化')
    return len(work)


def verify_dots(views,plan):
    targets = _native(views,plan)
    for job in plan:
        current,want = _match_heads(targets[job['view'],job['name']],job)
        require(current==want,'重建后窄尺寸端点符号改变')
    return len(plan)
