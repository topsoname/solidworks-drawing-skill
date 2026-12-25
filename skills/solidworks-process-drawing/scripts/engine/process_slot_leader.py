"""Plan and verify actual radius leaders against the projected plate rim.

A clean number is insufficient if the leader appears to land on a different
feature. A transverse crossing in the middle of a straight edge can be fine.
"""
from math import dist, isfinite

from process_chain import require
from process_radius_space import _away, _crosses_box, _meet, _overlap, crossing_evidence
from process_slot_targets import project


def rim_lines(stock, main):
    return sorted(sorted(project(p, main) for p in row['segment'])
                  for row in stock['front'].values() if row['outer'] and 'segment' in row)


def _safe(tip, elbow, size, width, height, rim):
    length = dist(tip, elbow)
    if length < size+.15:
        return None
    base = [x+(y-x)*size/length for x,y in zip(tip,elbow)]
    if _overlap(tip, base, width*.5+.05, rim):
        return None
    return crossing_evidence(tip, elbow, rim, clearance=height*.24)


def witnesses(fixed, body, centers):
    """Trace a placement candidate back to a model edge or a slot centre."""
    lines = []
    for op in fixed:
        k = int(op['type']=='v')
        for tip in op['tips']:
            start = list(tip)
            slot = [c for c in centers if abs(c[k]-tip[k]) < .001]
            if slot and op['role'] in ('origin','pitch','row'):
                start[1-k] = min((c[1-k] for c in slot),key=lambda x:abs(tip[1-k]-x))
            else:
                start[1-k] = min((body[1-k],body[3-k]),key=lambda x:abs(tip[1-k]-x))
            lines.append((start,tip))
    return lines


def path(center, radius, position, half, style, rim, blocked, axis, direction, extensions=()):
    """Use the horizontal text shelf location, not the note insertion point."""
    x,y = position
    hand = 1 if x >= center[0] else -1
    ex = x-hand*(half+style.get('shelf',style['tail']/4))
    elbow = [ex,y-style['advance']]
    tail = [x+hand*half,elbow[1]]
    length = dist(center,elbow)
    if length <= radius:
        return None
    u = [(b-a)/length for a,b in zip(center,elbow)]
    if (u[axis]*direction < .30 or abs(u[1-axis]) < .24 or u[0]*hand <= 0):
        return None
    tip = [v+radius*d for v,d in zip(center,u)]
    if any(_crosses_box(p,elbow,b,.25) for b in blocked for p in (tip,tail)):
        return None
    if any(_meet(a,b,elbow,tail) for a,b in rim):
        return None
    length = style['arrow']
    hits = _safe(tip,elbow,length,style.get('arrow_width',length/4),style['height'],rim)
    if hits is None:
        return None
    along = _safe(tip,elbow,length,style.get('arrow_width',length/4),style['height'],extensions)
    if along is None or any(_meet(a,b,elbow,tail) for a,b in extensions):
        return None
    room = min((_away(p,tip,elbow) for line in rim for p in line), default=style['height'])
    return dict(center_mm=center,tip_mm=tip,elbow_mm=elbow,tail_mm=tail,crossings=hits,
                witness_crossings=along,corner_clearance_mm=round(room,6))


def _partner(lines, point, exclude):
    ends = [p for a,b in lines for p,q in ((a,b),(b,a))
            if dist(q,point)<.004 and dist(p,exclude)>.004 and dist(p,point)>.004]
    require(len(ends)==1,'原生半径引线间断或分叉')
    return ends[0]


def read_path(op, dd, style, rim, adjacent=()):
    """Reconstruct the true tip, elbow and shelf even after native text changes."""
    arrow, = dd['arrows']
    require(len(arrow)>=9 and arrow[8]==1 and all(isfinite(v) for v in arrow[:9])
            and min(arrow[6:8])>0, '槽底原生箭头不完整')
    tip = [x*1000 for x in arrow[:2]]
    lines = [(s[:2],s[3:5]) for s in dd['segs']]
    require(len(lines)==3 and all(len(p)==2 and all(isfinite(z) for z in p)
            for pair in lines for p in pair), '槽底原生尺寸线数据不完整')
    center = op['leader']['center_mm']
    start = [2*a-b for a,b in zip(center,tip)] if op.get('type')=='d' else center
    require(any(dist(x,start)<.004 and dist(y,tip)<.004 for a,b in lines
                for x,y in ((a,b),(b,a))), '自身径向尺寸线没有通过圆心')
    elbow = _partner(lines,tip,start)
    tail = _partner(lines,elbow,tip)
    px,py = op['position_mm']
    require(abs(tail[1]-elbow[1])<.004 and min(elbow[0],tail[0])<px<max(elbow[0],tail[0])
            and 0<py-elbow[1]<style['height'], '槽底引线未接到本尺寸文字下方')
    delta = [b-a for a,b in zip(tip,elbow)]
    reach = dist(tip,elbow)
    require(dist([x*reach for x in arrow[3:5]],delta)<.004
            and abs(dist(center,elbow)-dist(center,tip)-reach)<.004, '引线没有沿箭头径向延伸')
    count = _safe(tip,elbow,arrow[6]*1000,arrow[7]*1000,style['height'],rim)
    require(count is not None and not any(_meet(a,b,elbow,tail) for a,b in rim),
            '槽底引线贴近轮廓转折或箭头与其他轮廓相碰')
    along = _safe(tip,elbow,arrow[6]*1000,arrow[7]*1000,style['height'],adjacent)
    require(along is not None and not any(_meet(a,b,elbow,tail) for a,b in adjacent),
            '槽底引线、横线或箭头与相邻尺寸相碰')
    return dict(tip_mm=tip,elbow_mm=elbow,tail_mm=tail,crossings=count,
                adjacent_crossings=along)
