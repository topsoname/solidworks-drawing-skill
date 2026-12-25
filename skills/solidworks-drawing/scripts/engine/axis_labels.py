"""Clear both witnesses when a diameter or width carries horizontal SW 2021 frames.

Use paper space. Native text is horizontal even on many vertical controlled
dimensions. Actual frame edges are checked against their parent after saving.
"""
from math import dist
from association_guard import require
from control_space import frame_mm, allowance
from sheet_layout import inside,overlap


def _span(data,parent):
    i=int(parent['axis']=='v')
    k=parent['view']
    edges=[data.G[k][j] for j in parent['ids']]
    size=parent['value']*data.views[k]['scale']
    if len(edges)==1 and edges[0][1]=='c':
        mid=edges[0][2+i]
        return mid-size/2,mid+size/2
    if len(edges)==2 and all(g[1]=='l' and abs(g[2+i]-g[4+i])<.001 for g in edges):
        a,b=sorted(g[2+i] for g in edges)
        require(abs(b-a-size)<.002,'关联公差框的两条尺寸界线与实测跨度不符')
        return a,b


def _pack(bounds,control,parent):
    # SW uses a horizontal field with upper/lower deviations. A second row
    # extends the stack downwards. Prefer an inside position when it is clear.
    a,b=bounds
    i=int(parent['axis']=='v')
    x,y=parent['xy']
    w,h=frame_mm(control['frames'])
    prefix='' if control.get('feature')=='median' else 'Ø'
    hw,ht,_=allowance(parent['value'],parent.get('spec',{}),prefix,[])
    w=max(w,2*hw)
    up=max(3.5,ht/2)+.7
    down=up+h
    def spans(p):
        X,Y=p
        return X-w/2-.8,Y-down-.6,X+w/2+.8,Y+up+.6
    low=a+(down if i else w/2)+1.8
    high=b-(up if i else w/2)-1.8
    at=(x,y)[i]
    if low<=high:
        v=max(low,min(high,at))
        p=(x,v) if i else (v,y)
        yield p,spans(p)
    # An external vertical dimension has a native elbow. Its horizontal
    # attachment can face either side. Protect both sides while choosing.
    if i:
        targets=[a-up-4.,b+down+4.]
        for v in sorted(targets,key=lambda u:abs(u-at)):
            yield (x,v),(x-w-1.,v-down-.6,x+w+1.,v+up+.6)
    else:
        # On an outside horizontal dimension SW aligns the frame to the
        # inner end of the number. Only that part extends toward the arrow.
        for v in sorted((a-hw-4.,b+hw+4.),key=lambda u:abs(u-at)):
            l,r=(v-w-1.,v+hw+1.) if v<a else (v-hw-1.,v+w+1.)
            yield (v,y),(l,y-down-.6,r,y+up+.6)


def reserve(data,items,limits,blocked,locked):
    """Plan before any CAD write. Explicit placements and radius leaders stay put."""
    from bore_actions import Measurement
    from geometric_frames import slot_width
    sizes={p.get('id'):p for p in items if p.get('kind')=='size' and p.get('id')}
    taken=list(blocked)
    for c in items:
        if c.get('kind')!='gtol' or not c.get('dimension'):continue
        name=c['dimension']
        parent=sizes.get(name)
        if (not isinstance(parent,Measurement) or parent.get('axis') not in ('v','h')
            or not (parent['proof']['role'] in ('journal','section_diameter')
                    or slot_width(parent['proof']))):continue
        bounds=_span(data,parent)
        if not bounds:continue
        if name in locked or 'xy' in c or parent.get('spec',{}).get('middle'):continue
        avoid=[q['xy']for q in items if 'xy' in q and q is not parent and q.get('dimension')!=name]
        other=[m['outline'] for k,m in data.views.items() if k!=parent['view'] and m.get('outline')]
        for p,box in _pack(bounds,c,parent):
            if not all(limits[j]<box[j] and box[j+2]<limits[j+2] for j in (0,1)):continue
            if any(overlap(box,b)for b in taken+other):continue
            if any(overlap(box,(x-8,y-5,x+8,y+5))for x,y in avoid):continue
            parent['xy']=list(p)
            parent.control_box=box
            taken.append(box)
            break
        else:
            require(False,'尺寸偏差与关联公差框没有能避开尺寸界线的空白')


def verify(row,parent):
    """Only drawn frame edges count. GetLeaderPoints can contain virtual tips."""
    if not row.get('lines') or not parent.get('lines'):return
    if parent['dimension'].get('type') not in (2,11,12):return
    borders=[(a,b) for a,b in row['lines'] if dist(a,b)>1. and
             (abs(a[0]-b[0])<.001 or abs(a[1]-b[1])<.001)]
    if len(borders)<4:return
    x,y=zip(*(p for line in borders for p in line))
    box=min(x)+.18,min(y)+.18,max(x)-.18,max(y)-.18
    if box[2]-box[0]<5 or box[3]-box[1]<5:return
    require(not any(dist(a,b)>.05 and inside(tuple(a)+tuple(b),box)
                    for a,b in parent['lines']),'尺寸线或尺寸界线穿过自身关联的公差框')
