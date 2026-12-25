"""Read native angular arcs, keep true ray order and lay out adjoining sectors."""
from functools import lru_cache
from collections import defaultdict
from math import atan2, ceil, cos, dist, pi, sin, tau
from statistics import median

from sheet_layout import bounds, inside, overlap, crosses
from turret_clearance import _Index


def angle(c, p):
    return atan2(p[1]-c[1], p[0]-c[0])


def delta(a, b):
    return (a-b+pi) % tau - pi


def radial_order(a,b):
    """Compare arrow ends with their shoulders within one outward sector."""
    u,v=a[:2],a[2:]
    w,x=b[:2],b[2:]
    first=(v[0]-u[0],v[1]-u[1])
    second=(x[0]-w[0],x[1]-w[1])
    if sum(i*j for i,j in zip(first,second))<=0 or dist(v,x)>65.:
        return 0.
    if crosses(a,b):
        return 9.
    # In a narrow fan, keep the two ends in the same transverse order.
    dx,dy=first[0]+second[0],first[1]+second[1]
    def across(p,q):
        return dx*(q[1]-p[1])-dy*(q[0]-p[0])
    if across(u,w)*across(v,x)<-.01:
        return 2.5
    return 0.


def point(c, r, a):
    return (c[0]+r*cos(a), c[1]+r*sin(a))


def sector(arcs, value, xy, arrows=()):
    """Derive rays from the actual arc, or from both arrow tips on a broken arc."""
    found = []
    fragments = []
    width = sum(1000*abs(x[6]) for x in arrows if x and len(x)>6)

    def accept(a,b,c,r):
        for p,q in ((a,b),(b,a)):
            t=angle(c,p)
            if abs((angle(c,q)-t) % tau - value) <= .00015:
                score=abs(delta(angle(c,xy),t+value/2))
                found.append((score,dict(c=c,start=t,span=value,r=r,arrow=width)))

    for arc in arcs:
        if not arc or len(arc)<13:
            continue
        a,b,c=[tuple(1000*v for v in arc[j:j+2]) for j in (4,7,10)]
        r=dist(a,c)
        if r<.01 or abs(r-dist(c,b))>.01:
            continue
        fragments.append((a,b,c,r))
        if not arrows:
            accept(a,b,c,r)
    if arrows:
        if len(arrows)!=2 or not all(t and len(t)>=2 for t in arrows):return None
        # A complete arc can be an extension outside the arrows. Apply the
        # same endpoint rule to complete arcs and gaps around horizontal text.
        p,q=[tuple(1000*v for v in t[:2]) for t in arrows]
        if dist(p,q)<.003:return None
        for a,b,c,r in fragments:
            if min(dist(p,a),dist(p,b))>.003 or abs(dist(c,p)-r)>.003:continue
            for d,e,f,s in fragments:
                if (dist(c,f)<.003 and abs(s-r)<.003 and
                        min(dist(q,d),dist(q,e))<.003 and abs(dist(c,q)-r)<.003):
                    accept(p,q,c,r)
                    break
    if not found:return None
    first=found[0][1]
    if any(dist(z['c'],first['c'])>.003 or abs(z['r']-first['r'])>.003 for _,z in found):
        return None
    if not arrows and any(abs(delta(z['start'],first['start']))>.00015 for _,z in found):
        return None
    return min(found,key=lambda v:v[0])[1]


def native_sector(dd, value, xy, *, with_tips=False):
    if dd.GetArrowHeadCount!=2:return None
    heads=[dd.GetArrowHeadAtIndex2(j) for j in range(2)]
    result=sector([dd.GetArcAtIndex2(j) for j in range(dd.GetArcCount)],value,xy,heads)
    if result and with_tips:
        result['tips']=[tuple(1000*v for v in t[:2]) for t in heads]
    return result


def carried_by_edges(angular,targets,transform):
    """Test two attached straight model edges in the native view frame."""
    if not angular:return False
    from witness_dimensions import evaluate
    def flatten(pt):
        return tuple(1000*transform[9+i]+transform[12]*sum(pt[j]*transform[3*j+i]
                     for j in range(3)) for i in (0,1))
    rays={str(i):[flatten(p) for p in t[1][1:]] for i,t in enumerate(targets)}
    value=angular['span']
    check=evaluate(dict(kind='angle_witness',vertex=angular['c'],tips=angular['tips'],
                        rays=rays,minor=value<=pi,epsilon=.003))
    return not check['issues'] and abs(check['expected']*pi/180-value)<.00015


def chains(data, center_gap=.015, ray_gap=.0002):
    """data is keyed by (view, dimension). Nesting and equal angles are distinct."""
    groups = []
    for key,z in sorted(data.items()):
        for view,c,group in groups:
            if view == key[0] and dist(c,z['c']) <= center_gap:
                break
        else:
            group = []
            groups.append((key[0],z['c'],group))
        group.append(key)
    out = []
    for _,_,items in groups:
        # Prefer the longer unbroken run if one endpoint has two alternatives.
        def merit(run):
            return (len(run),-sum(abs(data[x]['r']-data[y]['r']) for x,y in zip(run,run[1:])))
        left = set(items)
        while left:
            # Unwrap one turn about each possible first ray. Acyclic ordering
            # avoids enumerating every combination of nested or repeated angles.
            @lru_cache(None)
            def extend(first, key):
                z=data[key]
                def offset(k):
                    d=(data[k]['start']-data[first]['start']) % tau
                    return 0. if d>tau-ray_gap else d
                here=offset(key)
                goal=here+z['span']
                next_keys=[k for k in sorted(left) if offset(k)>here and
                           abs(offset(k)-goal)<ray_gap and offset(k)+data[k]['span']<=tau+ray_gap]
                return max(([key]+extend(first,k) for k in next_keys),key=merit,default=[key])
            best=max((extend(k,k) for k in sorted(left)),key=merit)
            out.append(best)
            left.difference_update(best)
    return out


def arc_lines(c, r, start, span):
    count = max(1,ceil(abs(span)*max(10.,r/3.)))
    pts = [point(c,r,start+span*j/count) for j in range(count+1)]
    return [a+b for a,b in zip(pts,pts[1:])]


def strokes(z, row, r):
    c = z['c']
    lines = arc_lines(c,r,z['start'],z['span'])
    for line in row.get('line',()):
        a,b = line[:2],line[2:]
        if abs(dist(c,a)-z['r']) < abs(dist(c,b)-z['r']):
            a,b = b,a
        if abs(dist(c,b)-z['r'])>3. or abs(delta(angle(c,b),angle(c,a)))>.003:
            continue
        # Preserve the actual witness origin and the small overshoot beyond its arc.
        t = angle(c,b)
        end = point(c,r+min(2.,abs(dist(c,b)-z['r'])),t)
        lines.append(tuple(a)+end)
    return lines


def pose(z,row,r,offset=0.):
    """Keep horizontal text upright. Only arc-aligned glyphs rotate about the vertex."""
    t = z['start']+z['span']/2+offset
    pos = point(z['c'],r,t)
    u,v = row['p'][:2]
    da = 0. if row.get('fixed_angle_text') else delta(t,angle(z['c'],(u,v)))
    text=[]
    for s,x,y,h0,h,a in row.get('text',()):
        text.append([s,pos[0]+(x-u)*cos(da)-(y-v)*sin(da),
                     pos[1]+(y-v)*cos(da)+(x-u)*sin(da),h0,h,a+da])
    return pos,text


def _cost(idx,run,source,z,r,offset,limits,local):
    from turret_alignment import _ink, _touch
    p,chars = pose(z,source,r,offset)
    boxes = []
    for text in chars:
        ink = _ink(text,4,.22)
        if not ink:
            continue
        rect = bounds(text,4,pad=.24)
        if limits and (rect[0]<limits[0] or rect[1]<limits[1] or
                       rect[2]>limits[2] or rect[3]>limits[3]):
            return None
        if any(key not in run and overlap(rect,b) for key,b in idx.rects_near(rect)):
            return None
        if any(_touch(line,ink) for line in local):
            return None
        if any(_touch(l,ink) for _,_,l in idx.static.near(rect)):
            return None
        safe=bounds(text,4,pad=.03)
        if any(key not in run and (_touch(l,ink) or inside(l,safe))
               for key,_,l in idx.layout.near(rect)):
            return None
        boxes.append(rect)
    return abs(offset)*r,p,boxes


def rank(run, data, rows, idx, *, limits=None, step=1., extent=22., extra=()):
    """One lane for the run. Do not force a fit by crossing a number or arrow."""
    zlist = [data[x] for x in run]
    old = median(s['r'] for s in zlist)
    least = max((max(6.,s.get('arrow',0.)+.25)/s['span'] for s in zlist),default=5.)
    floor = max(least,min(s['r'] for s in zlist)-extent,4.)
    ceil_r = max(s['r'] for s in zlist)+extent
    candidates = {round(s['r'],3) for s in zlist if s['r']>=floor}
    candidates.update(step*j for j in range(ceil(floor/step),int(ceil_r/step)+1))
    results = []
    for r in sorted(candidates):
        whole = [l for k in run for l in strokes(data[k],rows[k],r)]
        witnesses = [l for l in whole if dist(l[:2],l[2:])>3.001]
        if any(idx.crosses_text(l,run) for l in whole):
            continue
        if any(abs(r-q)<5.5 for q in extra):
            continue
        used=[];proposals=[];shifts=0.
        for key,z in zip(run,zlist):
            height=max((t[4] for t in rows[key].get('text',())),default=3.5)
            bound=max(0.,z['span']/2-height*.84/r)
            for ratio in (0.,-.22,.22,-.46,.46,-.73,.73,-1.,1.):
                result=_cost(idx,run,rows[key],z,r,ratio*bound,limits,witnesses)
                if result is None:
                    continue
                score,p,boxes=result
                if any(overlap(b,e) for b in boxes for e in used):
                    continue
                shifts+=score
                used.extend(boxes)
                proposals.append(dict(view=key[0],name=key[1],xy=list(p),side=0,
                                      text=pose(z,rows[key],r,ratio*bound)[1],
                                      line=strokes(z,rows[key],r),sector=dict(z,r=r)))
                break
            else:
                break
        if len(proposals)!=len(run):
            continue
        touches,model=idx.score(whole,run)
        cost=touches*3.+model*2.5+abs(r-old)*.5+shifts*.7+r*.2
        results.append((round(cost,5),r,proposals))
    return sorted(results,key=lambda z:z[:2])


def plan(annotations, geometry, views, *, limits=None, exclusions=(), details=None):
    """Existing native references are immutable. Short isolated angles keep their leader."""
    rows={(k,a['n']):a for k,seq in annotations.items() for a in seq if a.get('sector')}
    data={k:a['sector'] for k,a in rows.items()}
    out=[];unresolved=[]
    if not rows:
        return out,unresolved
    from turret_clearance import project_moves
    def overlap_sector(a,b):
        return (dist(a['c'],b['c'])<.015 and
                abs(delta(a['start']+a['span']/2,b['start']+b['span']/2))
                < (a['span']+b['span'])/2-.0002)
    static=None
    layout=annotations
    placed={}
    for group in sorted(chains(data),key=len,reverse=True):
        if len(group)<2:
            continue
        idx=_Index(layout,geometry,views,exclusions,details,static)
        static=idx.static
        occupied=[u['r'] for k,u in placed.items() if k[0]==group[0][0]
                  and any(overlap_sector(data[x],u) for x in group)]
        result=rank(group,data,rows,idx,limits=limits,extra=occupied)
        if not result:
            # Keep the native leader on a narrow terminal segment. Removing
            # a single end from the lane must not move the other end with it.
            alternatives=[]
            if len(group)>2:
                for sub in (group[:-1],group[1:]):
                    available=rank(sub,data,rows,idx,limits=limits,extra=occupied)
                    if available:
                        alternatives.append(available[0])
            if not alternatives:
                unresolved.append(group)
                continue
            result=sorted(alternatives,key=lambda z:z[:2])
        changes=result[0][2]
        placed.update({(z['view'],z['name']):z['sector'] for z in changes})
        layout=project_moves(layout,changes)
        out.extend(z for z in changes if dist(rows[z['view'],z['name']]['p'][:2],z['xy'])>.01
                   or rows[z['view'],z['name']].get('side',0)!=z['side'])
    return out,unresolved


def pitch_angles(pattern, geometry, openings=()):
    """Locate real radial arrays. A uniform series needs one setting angle.
    Opposite points on a common diameter share one direction. Group separate
    drilling operations before evaluating spacing, never by diameter alone.
    """
    from math import degrees
    c=pattern['center']
    rays={i:angle(c,geometry[i][2:4]) % tau for i in pattern['members']}
    operations={m['edge']:repr(m['operation']) for m in openings
                if m.get('edge') in rays and m.get('operation') is not None}
    families=defaultdict(list)
    for i in rays:
        families[operations.get(i)].append(i)
    def uniform(ids):
        a=sorted(rays[i] for i in ids)
        return len(a)>=3 and all(abs(y-x-tau/len(a))<.0001
                                 for x,y in zip(a,a[1:]+[a[0]+tau]))
    cohorts=[s for s in families.values() if uniform(s)]
    unused=set(rays).difference(*(set(q) for q in cohorts))
    if unused:
        cohorts.append(sorted(unused))
    result=[]
    def axis(a):
        return round(a/(pi/2))*(pi/2)
    def offset(a):
        return abs(delta(a,axis(a)))
    for ids in cohorts:
        if uniform(ids):
            def merit(i):
                x=degrees(offset(rays[i]))
                return (abs(x-round(x))>.0001,round(x,4),round(rays[i],6))
            ids=[min(ids,key=merit)]
        directions=[]
        for i in sorted(ids,key=lambda x:(round(abs(delta(rays[x],0.)),5),rays[x])):
            t=rays[i]
            if offset(t)<.0001:
                continue
            if any(abs(sin(t-rays[j]))<.00001 for j in directions):
                continue
            directions.append(i)
        legs=defaultdict(list)
        for i in directions:
            t=rays[i]
            q=round(t/(pi/2),5)
            left=int(q)
            right=left+1
            def rank_base(h):
                u=h*pi/2
                gap=abs(delta(t,u))
                real=any(abs(delta(rays[j],u))<.0001 for j in ids)
                return (round(gap,5),not real,h%2,h)
            b=min((left,right),key=rank_base)
            # If a sector has a single real cardinal endpoint, work back
            # from that opening so the adjacent angles read as one chain.
            inside=[j for j in directions if int(rays[j]/(pi/2))==left]
            ends=[h for h in (left,right) if any(abs(delta(rays[j],h*pi/2))<.0001 for j in ids)]
            if len(inside)>=2 and len(ends)==1 and len(inside)==len(directions):
                b=ends[0]
            a=(b%4)*pi/2
            d=delta(t,a)
            legs[b%4,1 if d>0 else -1].append((abs(d),i))
        for (h,sign),seq in sorted(legs.items()):
            last=None
            start=h*pi/2
            for gap,i in sorted(seq):
                stop=h*pi/2+gap*sign
                a,u=(start,stop) if sign>0 else (stop,start)
                if u-a>.0001:
                    result.append(dict(c=c,start=a,span=u-a,
                                       edges=(last,i) if sign>0 else (i,last)))
                start,last=stop,i
    return result
