"""Shared-end decisions for a contiguous axial chain, in paper millimetres."""
from math import dist, isfinite
from process_chain import require


def crowded(span, text_width, arrow, height, heads=(1,1), dot=None):
    """Paper space left after ink, not a second collision test.

    Allow a pair of half-height reading gaps. Limit that reserve on very
    small sheets to a fifth of the actual interval. A dot already used at
    a common end frees the difference between a head and half the dot.
    This is a workshop layout preference, not a numerical standard.
    """
    half=(dot if dot is not None else arrow/4)/2
    used=text_width+sum(arrow if h==1 else half for h in heads)
    return span-used < min(height,span/5)-.003


def digits(points,k,text,at,step):
    """Printed digit centres along a direct axial dimension, in paper mm.

    A single multiply sign occupies two figure advances in this template.
    End text placed beyond the two witnesses does not occupy the span.
    """
    if not text or not all(c in '0123456789.×' for c in text):
        return ()
    from process_turning_widths import width_text
    a,b=[p[k] for p in points]
    x=at-step*width_text(text)/2
    out=[]
    for c in text:
        size=(2 if c=='×' else 1)*step
        if c.isdigit() and a<x+size/2<b:
            out.append(x+size/2-a)
        x+=size
    return tuple(out)


def observed_digits(points,k,item):
    """Measure the actual advance from the native start and anchor."""
    from math import cos,sin
    from process_turning_widths import width_text
    runs=item['dd'].get('display',())
    if len(runs)!=1 or len(runs[0])!=4 or 'position' not in item:
        return ()
    text,h,start,angle=runs[0]
    if not text or abs((cos(angle),sin(angle))[k]-1.)>.0001:
        return ()
    at=item['position'][k]
    step=2*(at-start[k])/width_text(text)
    if not 0<step<h or abs(item['position'][1-k]-points[0][1-k])>.003:
        return ()
    return digits(points,k,text,at,step)


def _mutual_intrusion(left,right,span):
    # A shared pair of outside tips pointing in opposite directions may
    # leave both numbers over the other dimension's arrow. This is a
    # reading-order choice; a collision still requires actual ink.
    return (any(span-x<=right['heads_mm'][0]+.003 for x in left.get('digits',())) and
            any(x<=left['heads_mm'][1]+.003 for x in right.get('digits',())))


def conflicts(rows):
    """Return shared node indices. A dot replaces both native tips at that node.

    The line on an outer arrow can be longer than the head itself. Two
    different neighbours can also send arrow bases into the same narrow span.
    """
    hits = {}
    widths = [dist(row['points'][0], row['points'][1]) for row in rows]
    for i, (left,right) in enumerate(zip(rows,rows[1:])):
        require(dist(left['points'][1],right['points'][0]) <= .003,
                '共端箭头检查不能跨过断开的尺寸线')
        a,b = left['outside'],right['outside']
        if None in (a,b):
            continue
        if a!=b:
            hits[i]='coincident_heads'
        elif a and (widths[i]<=right['reach'][0]+.003 or widths[i+1]<=left['reach'][1]+.003):
            hits[i]='outer_stroke'
        elif a and _mutual_intrusion(left,right,widths[i]):
            hits[i]='adjacent_figures'
    for j in range(1,len(rows)-1):
        if not all(row['outside'] for row in rows[j-1:j+2]):
            continue
        advance = rows[j-1]['heads_mm'][1]+rows[j+1]['heads_mm'][0]
        if widths[j] <= advance+.003:
            hits.setdefault(j-1,'facing_bases')
            hits.setdefault(j,'facing_bases')
    return hits


def heads(points, outside, lengths, tails):
    require(len(points)==len(lengths)==len(tails)==2 and
            all(isfinite(n) and n>=0 for n in [*lengths,*tails]), '缺少实际箭头或尾线长度')
    return dict(points=points, outside=outside, heads_mm=lengths,
                reach=[max(n+.3,t) for n,t in zip(lengths,tails)])


def strokes(points, axis, arrows, lines):
    """Only the same assigned dimension may account for its own tail."""
    result=[]
    require(len(arrows)==len(points)==2,'缺少尺寸两端')
    for i,p in enumerate(points):
        reach=0.
        for seg in lines:
            require(len(seg)==6 and all(isfinite(t) for t in seg),'轴向尺寸显示段无效')
            u,v=seg[:2],seg[3:5]
            if max(abs(p[1-axis]-q[1-axis]) for q in (u,v))>.003:
                continue
            if min(dist(p,q) for q in (u,v))<=.003:
                reach=max(reach,*( (2*i-1)*(q[axis]-p[axis]) for q in (u,v)))
        # Changing a head to a dot does not remove its native tail.
        result.append(reach)
    return result


def clearance(display, view):
    """Check actual SW arrow wings even on parts without any radius dimension."""
    from annotation_ink import arrow_line_contacts
    dims={v['name']:v for v in display.values() if v['t']==4 and v.get('view')==view}
    hits=arrow_line_contacts(dims)
    issues=[dict(kind='arrow_contact',name=who,other=other,view=view,
                 witness_mm=line) for who,other,line in hits]
    return dict(complete=not issues,checkpoints=issues)
