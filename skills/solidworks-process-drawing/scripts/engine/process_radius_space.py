"""Choose readable radius shelves inside the actual native view. No model or drawing writes."""
from math import atan2, ceil, dist, floor, hypot, pi
from process_radius_groups import arc_landing


_CROSSING=8.


def _in_box(p,rect):
    return rect[0]<=p[0]<=rect[2] and rect[1]<=p[1]<=rect[3]


def _meet(a,b,c,d):
    def sign(p,q,t):
        return (q[0]-p[0])*(t[1]-p[1]) - (q[1]-p[1])*(t[0]-p[0])
    if any(max(a[i],b[i])<min(c[i],d[i]) or min(a[i],b[i])>max(c[i],d[i]) for i in (0,1)):
        return False
    return sign(a,b,c)*sign(a,b,d)<=0 and sign(c,d,a)*sign(c,d,b)<=0


def _crosses_box(a,b,box,pad):
    x,y,u,v=box
    x-=pad
    y-=pad
    u+=pad
    v+=pad
    return (_in_box(a,(x,y,u,v)) or _in_box(b,(x,y,u,v)) or
            _meet(a,b,(x,y),(u,y)) or _meet(a,b,(u,y),(u,v)) or
            _meet(a,b,(u,v),(x,v)) or _meet(a,b,(x,v),(x,y)))


def _conflict(a,b,h):
    r,s=a['box'],b['box']
    if all(r[i]<=s[i+2]+h*.4 and s[i]<=r[i+2]+h*.4 for i in (0,1)):
        return True
    u=a['tail'] if a.get('arrow_side',1) else a['tip']
    v=b['tail'] if b.get('arrow_side',1) else b['tip']
    if (_crosses_box(a['elbow'],u,s,.6) or _crosses_box(b['elbow'],v,r,.6)
            or _meet(a['elbow'],u,b['elbow'],v)):
        return True
    return min(dist(p,q) for p in (a['tip'],a['tail']) for q in (b['tip'],b['tail']))<h*.5



def _away(p,a,b):
    u,v=b[0]-a[0],b[1]-a[1]
    dx,dy=p[0]-a[0],p[1]-a[1]
    mag=u*u+v*v
    t=max(0.,min(1.,(u*dx+v*dy)/mag)) if mag else 0.
    return hypot(dx-t*u,dy-t*v)


def _intersections(tip,elbow,strokes,clearance):
    """Trace actual vector joints, including witness jogs missed by raster samples."""
    x0=min(tip[0],elbow[0])-clearance
    x1=max(tip[0],elbow[0])+clearance
    y0=min(tip[1],elbow[1])-clearance
    y1=max(tip[1],elbow[1])+clearance
    hits=[]
    length=dist(tip,elbow)
    if length<clearance:
        return None
    for a,b in strokes:
        if (max(a[0],b[0])<x0 or min(a[0],b[0])>x1 or
                max(a[1],b[1])<y0 or min(a[1],b[1])>y1):
            continue
        # A crossing near a vertex looks like a shared endpoint. A shallow
        # intersection can also read as a continuation of the original line.
        if min(_away(a,tip,elbow),_away(b,tip,elbow),_away(elbow,a,b))<clearance:
            return None
        if _meet(tip,elbow,a,b):
            cross=(tip[0]-elbow[0])*(a[1]-b[1])-(tip[1]-elbow[1])*(a[0]-b[0])
            width=dist(a,b)
            if not width or abs(cross)<.31*width*length:
                return None
            dx,dy=b[0]-a[0],b[1]-a[1]
            offset=length*((a[0]-tip[0])*dy-(a[1]-tip[1])*dx)/cross
            # Two dimensions may share the same extension line. Count that
            # visible crossing just once, but keep true stroke junctions clear.
            for prev,u,v in hits:
                if abs(prev-offset)<.015:
                    if abs(u*dy-v*dx)>.001*width:
                        return None
                    break
            else:
                hits.append((offset,dx/width,dy/width))
    return hits


def crossing_evidence(tip,elbow,strokes,*,clearance=.85):
    hits=_intersections(tip,elbow,strokes,clearance)
    return None if hits is None else len(hits)


def _crossing_cost(a,b,hits,route):
    """Rank known thin strokes by their actual angle, not a pixel count.

    When the raster reveals additional marks, keep its observed coverage.
    The route still has to pass all text, head and thickness checks.
    """
    if not hits or route[0]>len(hits):
        return route[1]
    dx,dy=b[0]-a[0],b[1]-a[1]
    length=hypot(dx,dy)
    return sum(max(0.,1-abs(dx*v-dy*u)/length) for _,u,v in hits)


def _overlap(tip,tail,halfwidth,segments):
    """Clip complete segments against the arrow, including enclosed short lines."""
    a,b=tip
    c,d=tail
    length=hypot(a-c,b-d)
    if length<=.1:
        return True
    ux,uy=(c-a)/length,(d-b)/length
    ex,ey=abs(uy)*halfwidth,abs(ux)*halfwidth
    xmin,ymin=min(a,c-ex),min(b,d-ey)
    xmax,ymax=max(a,c+ex),max(b,d+ey)
    slope=halfwidth/length
    for u,v in segments:
        if max(u[0],v[0])<xmin or min(u[0],v[0])>xmax or max(u[1],v[1])<ymin or min(u[1],v[1])>ymax:
            continue
        x0=(u[0]-a)*ux+(u[1]-b)*uy
        x1=(v[0]-a)*ux+(v[1]-b)*uy
        y0=(u[1]-b)*ux-(u[0]-a)*uy
        y1=(v[1]-b)*ux-(v[0]-a)*uy
        left,right=0.,1.
        for e,f in ((x0-.1,x1-.1),(length-x0,length-x1),
                    (slope*x0-y0,slope*x1-y1),(slope*x0+y0,slope*x1+y1)):
            if e<0 and f<0:
                break
            if e<0:
                left=max(left,e/(e-f))
            if f<0:
                right=min(right,e/(e-f))
            if left>right:
                break
        else:
            return True
    return False


def _room(tip,unit,direction,style,strokes):
    """Check the filled head at its real size, then the separate outside tail."""
    lead=style['arrow']
    sign=1 if direction else -1
    head=[x+sign*lead*d for x,d in zip(tip,unit)]
    if _overlap(tip,head,style['arrow_width']*.5+.05,strokes):
        return None
    if not direction:
        return head
    tail=[x+style['tail']*d for x,d in zip(tip,unit)]
    if style['tail']>lead and any(_meet(head,tail,a,b) for a,b in strokes):
        return None
    return tail


def _local(strokes,center,radius,style):
    reach=radius+max(style['tail'],style['arrow'])+style['arrow_width']
    x,y=center
    return [(a,b) for a,b in strokes if min(a[0],b[0])<=x+reach and max(a[0],b[0])>=x-reach
            and min(a[1],b[1])<=y+reach and max(a[1],b[1])>=y-reach]


def _points(ink,option,group,style,section,strokes,witness,*,step=1.,limit=5.5):
    cx,cy=option['center']
    qx,qy=option['quadrant']
    size=option['radius']
    lead=style['arrow']
    half=style['advance']*len(group['display'])/2.
    shelf=style['shelf']
    height=style['height']
    side=option['side']
    pad=height*.19
    nearby=_local(strokes,option['center'],size,style)
    travel=group['distances'][option['face']]
    best=min(group['distances'].values())
    # Cover the free quadrants of an actual circular arc. Only positions
    # measured relative to the source feature are searched.
    for i in range(1,ceil(limit*height/step)+1):
        x=round(2*(cx-qx*(i*step+half+shelf)))/2.
        ex=x+qx*(half+shelf)
        left=min(ex,x-half)
        right=max(ex,x+half)
        if left<=ink.bounds[0]+pad or right>=ink.bounds[2]-pad:
            continue
        for j in range(1,ceil(2*limit*height/step)+1):
            y=round(2*(cy-qy*j*step/2+style['advance']))/2.
            ey=y-style['advance']
            dx,dy=cx-ex,cy-ey
            length=hypot(dx,dy)
            if length<height or length>limit*height or length<size+.7:
                continue
            vx,vy=dx/length,dy/length
            if min(qx*vx,qy*vy)<.32 or length+size<lead+1.5:
                continue
            box=[left,ey,right,ey+height]
            if ink.count(box,pad):
                continue
            tip=[cx+vx*size,cy+vy*size]
            landing=arc_landing((cx,cy),size,(qx,qy),tip)
            if not landing['ok']:
                continue
            hits=_intersections(tip,(ex,ey),witness,height*.25)
            if hits is None or len(hits)>2:
                continue
            route=ink.travel(tip,(ex,ey))
            if not route or route[0]>2 or route[1]>.9:
                continue
            crowded=sum(ink.count(box,height*m)>0 for m in (.34,.49,.70))
            angular=abs(pi/4-atan2(abs(vy),abs(vx)))
            offset=abs(length-2.65*height)
            crossings=max(route[0],len(hits))
            crossing_cost=_crossing_cost(tip,(ex,ey),hits,route)
            score=(_CROSSING*crossings+crossing_cost+1.35*crowded+4.*angular+.44*offset
                   +.10*length+.08*max(0.,travel-best)+(.36 if side<0 else 0))
            for direction in (int(section),int(not section)):
                end=_room(tip,(vx,vy),direction,style,nearby)
                if end is None or not ink.inside([*end,*end],.08):
                    continue
                if direction:
                    # Section hatching is interrupted by the native symbol.
                    # Hard outlines are checked separately above.
                    extra=ink.travel(tip,end)
                    if extra is None or (not section and extra[0]):
                        continue
                elif route[0] and ink.travel(tip,end,arrow=lead+.001) is None:
                    continue
                # Honour the similar section/outline example as a tiebreak.
                penalty=0. if direction==int(section) else .45
                yield dict(face=option['face'],side=side,position=[x,y],elbow=[ex,ey],
                           arrow_side=direction,tip=tip,tail=end,box=box,
                           score=round(score+penalty,5),crossings=crossings,
                           min_arc_room=landing['clearance'],type='section' if section else 'silhouette')


def _rows(points):
    """Keep two alternatives per row and representative, then retain both sides."""
    points.sort(key=lambda p:(p['score'],p['position']))
    remaining={}
    for point in points:
        k=(point['side'],point['face'],point['position'][1],point['arrow_side'])
        if remaining.get(k,0)>=2:
            continue
        remaining[k]=remaining.get(k,0)+1
        yield point


def _partners(groups):
    """Map the two different ends of each complete repeated groove or collar."""
    rows={}
    pairs={}
    for i,g in enumerate(groups):
        structure=g.get('structure',())
        if len(structure)!=1:
            continue
        item,=structure
        kind=item['feature']
        if kind=='repeated_collar':
            run=item['collars']
            per=item['count_per_collar']
        elif kind=='repeated_groove':
            run=item['floors']
            per=item['count_per_floor']
        else:
            continue
        if per!=1 or len(run)<2 or len(g['faces'])!=len(run):
            continue
        key=kind,item['side'],tuple(run)
        rows.setdefault(key,[]).append(i)
    for owners in rows.values():
        if len(owners)!=2:
            continue
        a,b=owners
        # The recognizer lists the two sets in the same meridian order.
        # Pair by real station, never by face ID or screen proximity.
        for f,g in zip(groups[a]['faces'],groups[b]['faces']):
            pairs[b,g]=(a,f)
    return pairs


def _open_way(p,strokes,witness,h):
    """A single clean crossing of a witness, in open space beyond the arrow."""
    tip,elbow=p['tip'],p['elbow']
    if p['crossings']!=1 or crossing_evidence(tip,elbow,witness,clearance=h*.25)!=1:
        return False
    # Ignore the contact with the true radius, but not an intervening rim.
    skip=min(.25,dist(tip,elbow)/2)/dist(tip,elbow)
    start=[x+(y-x)*skip for x,y in zip(tip,elbow)]
    if any(_meet(start,elbow,u,v) for u,v in strokes):
        return False
    return not any(_meet(tip,elbow,u,v) and
                   _away(p['tail'],u,v)<h*.25 for u,v in witness)


def _pair_cost(p,q,face,clear):
    """A readable example of both ends is worth one plain witness crossing."""
    if p['side']!=q['side'] or q['face']!=face:
        # Same reading-distance rate as for a representative in its row.
        # A remote second arrow sends the reader back along the shaft.
        return _CROSSING+min(_CROSSING,.08*dist(p['tip'],q['tip']))
    hits=p['crossings']+q['crossings']
    if hits and (hits>1 or not clear[id(p if p['crossings'] else q)]):
        return _CROSSING
    return 0.


def distribute(fixture,scene,key,ink,*,step=1.,limit=5.5):
    """Jointly lay out all groups. Each label must be backed by a measured arc."""
    witness=[(s[:2],s[3:5]) for row in scene['annotations'][key] for s in row['dd']['segs']]
    outlines=[(g[2:4],g[4:6]) for g in scene['geometry'][key].values() if g[1]=='l']
    outlines.extend(fixture.get('contour',[]))
    strokes=witness+outlines
    metrics=fixture['metrics']
    h=metrics['height']
    groups=fixture['groups']
    options=fixture['options']
    cases=[]
    pending=[]
    for i,group in enumerate(groups):
        if group.get('requirement'):
            # A plain text shelf cannot demonstrate that an additional tolerance
            # or qualifier will be written natively and fit on the sheet.
            pending.append(dict(group=i,faces=group['faces'],reason='native_specification_required',
                                requirement=group['requirement']))
            cases.append([])
            continue
        rows=[]
        for face in group['faces']:
            for opt in options[face]:
                points=list(_points(ink,opt,group,metrics,fixture['section'],strokes,witness,
                                    step=step,limit=limit))
                ranked=list(_rows(points))
                for direction in (int(fixture['section']),int(not fixture['section'])):
                    rows.extend([p for p in ranked if p['arrow_side']==direction][:28])
        if not rows:
            pending.append(dict(group=i,faces=group['faces'],reason='no_clear_native_placement',
                                centers=[v['center'] for k in group['faces'] for v in options[k]]))
        cases.append(rows)
    if pending:
        return dict(complete=False,placements=[],checkpoints=pending)

    partners=_partners(groups)
    related={k for (k,f) in partners}|{k for k,f in partners.values()}
    clear={id(p):_open_way(p,outlines,witness,h) for k in related for p in cases[k] if p['crossings']==1}
    beam=[(0.,[])]
    for i,rows in enumerate(cases):
        next_states=[]
        for value,used in beam:
            for p in rows:
                if any(_conflict(p,q,h) for q in used):
                    continue
                alignment=0.
                for q in used:
                    if p['side']!=q['side']:
                        alignment+=.28
                        continue
                    offset=abs(p['position'][1]-q['position'][1])
                    if offset<.01:
                        alignment-=1.45
                    elif offset<.9*h:
                        alignment+=1.6
                partner=partners.get((i,p['face']))
                if partner:
                    j,f=partner
                    alignment+=_pair_cost(p,used[j],f,clear)
                next_states.append((value+p['score']+alignment,used+[p]))
        if not next_states:
            return dict(complete=False,placements=[],checkpoints=[
                dict(group=i,faces=groups[i]['faces'],reason='leader_collision')])
        next_states.sort(key=lambda q:q[0])
        beam=next_states[:40]
        if i in related and i+1<len(cases):
            # Leave a real representative of each member available until
            # the other end can be placed. Adjacent rows can differ in cost.
            kept={(path[-1]['face'],path[-1]['side']) for _,path in beam}
            for state in next_states[40:]:
                t=state[1][-1]
                location=t['face'],t['side']
                if location not in kept:
                    kept.add(location)
                    beam.append(state)
    score,points=beam[0]
    return dict(complete=True,placements=[dict(p,display=g['display'],members=g['faces'])
                 for p,g in zip(points,groups)],score=round(score,5),
                candidate_counts=list(map(len,cases)),checkpoints=[])
