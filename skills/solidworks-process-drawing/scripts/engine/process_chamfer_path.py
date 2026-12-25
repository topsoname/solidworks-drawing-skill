"""A native along-edge C dimension has a continuous extension and no arrow."""
from math import dist,isfinite
from re import fullmatch
from process_chain import require

_GAP=.002


def _xy(p):
    require(isinstance(p,(list,tuple)) and len(p)>=2 and all(
        type(v) in (float,int) and isfinite(v) for v in p[:2]),'倒角标注缺少纸面坐标')
    return list(p[:2])


def _same(pair,other):
    return any(max(dist(x,y) for x,y in zip(pair,order))<_GAP for order in (other,other[::-1]))


def _strokes(record,display):
    lines=record['lines']
    require(isinstance(lines,list) and 2<=len(lines)<=3,'应有一条实际斜引线和文字横线')
    strokes=display['dd']['segs']
    require(len(strokes)==len(lines),'原生倒角显示线数不一致')
    result=[]
    remaining=list(lines)
    for seg in strokes:
        require(len(seg)==6,'倒角引线显示段格式不符')
        pair=(_xy(seg),_xy(seg[3:]))
        hits=[line for line in remaining if len(line)==2 and _same(pair,line)]
        require(len(hits)==1,'实际倒角线段与原生显示不一致')
        remaining.remove(hits[0])
        result.append(pair)
    return result


def _along(far,end,point):
    """Coordinate distance from the bevel end on the outward continuation."""
    direction=[q-p for p,q in zip(far,end)]
    delta=[p-q for p,q in zip(point,end)]
    length=dist(end,far)
    if abs(delta[0]*direction[1]-delta[1]*direction[0])>=_GAP*length:return -1.
    return sum(u*v for u,v in zip(direction,delta))/length


def extension(a,b,record,display):
    """Follow the visible line from either true end to the full text shelf.

    SOLIDWORKS may retain a short coincident witness on the same extension.
    It must be covered by the longer leader, with no stray line on the other side.
    """
    a,b=_xy(a),_xy(b)
    require(display['dd']['arrows']==[] and dist(a,b)>.002 and
            abs(abs(a[0]-b[0])-abs(a[1]-b[1]))<_GAP,'沿边式倒角须为实际 45 度斜边')
    row,=display['dd']['display']
    label,height,origin,angle=row
    require(isinstance(label,str) and fullmatch(r'(?:(?:[2-9]|[1-9][0-9]+)-)?C[0-9]+(?:\.[0-9]+)?',label) and height>0 and abs(angle)<1.e-6,'倒角应呈水平 C 尺寸')
    x,y=_xy(origin)
    u,v=_xy(display['position'])
    require(u>x and v>y,'倒角注字原点或字位不明确')
    strokes=_strokes(record,display)
    shelves=[pair for pair in strokes if max(abs(p[1]-y)for p in pair)<_GAP]
    require(len(shelves)==1,'须从斜边接到唯一的文字横线')
    shelf=shelves[0]
    strokes.remove(shelf)
    left,right=sorted(shelf)
    require(left[0]<=x+_GAP and right[0]>=2*u-x-_GAP,'横线反折或未托住整个倒角文字')
    valid=[]
    for elbow,outer in (shelf,shelf[::-1]):
        sign=1 if outer[0]>elbow[0] else -1
        for end,far in ((a,b),(b,a)):
            span=_along(far,end,elbow)
            if span<=_GAP or sign*(elbow[0]-end[0])<=0:continue
            if abs(outer[0]-(u+sign*(u-x)))>=_GAP:continue
            found=[s for s in strokes if _same(s,(end,elbow))]
            if len(found)!=1:continue
            # A native witness must coincide with this same extension.
            if any(_along(far,end,p)<-_GAP or _along(far,end,p)>span+_GAP
                   for s in strokes for p in s):continue
            if any(min(dist(p,end)for p in s)>=_GAP or dist(*s)<_GAP for s in strokes):continue
            valid.append(dict(start=end,elbow=elbow,outer=outer,extension_mm=round(span,5)))
    require(len(valid)==1,'倒角斜引线未从实际斜边连续延长到文字下方')
    return valid[0]


def edge_record(record,display,matrix):
    from process_rough_stations import _project
    from process_chamfer_outline import outlined,projected
    if outlined(record):
        shape=projected(record,matrix)
        return extension(shape['a'],shape['b'],record,display)
    edge=record['targets'][0]
    require(matrix and len(matrix)>=13 and edge[0]=='edge' and edge[1][0]=='line',
            '核对倒角沿边引线需要实际视图和实体斜边')
    points=edge[1][1:3]
    a,b=[[_project(p,i,matrix) for i in (0,1)] for p in points]
    require(abs(dist(a,b)-matrix[12]*dist(*points))<_GAP,'倒角投影未显示真实长度')
    return extension(a,b,record,display)
