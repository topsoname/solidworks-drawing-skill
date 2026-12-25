"""Trace cylindrical depressions from actual finished edges in stage coordinates.

The registered product can contain drilled holes, keyways and thread reliefs.
Use circular neighbours on the turning axis. The caller has already checked
the two solid identities, observation stamp, registration and minimum distance.
"""
from collections import Counter,defaultdict
from math import dist,sqrt

from process_chain import require
from process_deferred_cone import _axis,_wall
from process_rough_contour import _radius
from process_surface_gap import _dot,_on,_vector,extreme_points,inverse_point,mapped

EPS=.00001


def _network(profile,obs):
    tr=obs['transform']
    k,origin,u=_axis(profile,tr)
    faces={f['j']:f for f in obs['finished']}
    walls={}
    edges=Counter()
    axial=defaultdict(set)

    def station(point,n):
        pt=inverse_point(_vector(point,3),tr)
        x,pt[k]=pt[k],0.
        if (dist(pt,origin)<EPS and
                min(dist(_vector(n,3),u),dist(n,[-v for v in u]))<1.e-8):
            return round(x,7)
        return None

    for i,f in faces.items():
        kind=f['code'][0]
        if kind not in (4001,4002,4003,4005):
            continue
        if kind!=4001:
            p=f['exact']
            if station(p[:3],[x/1000 for x in p[3:6]]) is None:
                continue
            if kind==4002 and f.get('rev') is False:
                a,b=sorted(round(inverse_point(q,tr)[k],7) for q in extreme_points(f))
                walls[i]=(a,b,round(p[6],7))
        elif abs(abs(_dot(u,f['props']))-1)>1.e-6:
            continue
        require(isinstance(f.get('rims'),list),
                '请重新采集成品实面的圆边与相邻面，不能从粗略包围盒推算环槽')
        for rim in f['rims']:
            x=station(rim['center'],rim['normal'])
            if x is None:
                continue
            radius,angle=_vector([rim['radius'],rim['sweep']],2)
            pair=rim.get('faces',[])
            require(len(pair)==2 and all(type(h) is int and h in faces for h in pair)
                    and pair.count(i)==1 and 0<angle<=360.000001 and radius>0,
                    f'成品面 {i} 的同轴圆边没有两侧实面或角度无效')
            j=pair[1] if i==pair[0] else pair[0]
            pt=origin[:]
            pt[k]=x
            pt[(k+1)%3]+=radius
            require(_on(f,mapped(pt,tr)),f'成品面 {i} 与其同轴圆边不一致')
            r=round(radius,7)
            edges[i,j,x,r,angle]+=1
            axial[i].add((x,r,j))
    for (i,j,x,r,angle),count in edges.items():
        if faces[j]['code'][0] in (4001,4002,4003,4005):
            require(edges[j,i,x,r,angle]==count,f'成品面 {i} 到 {j} 的圆边没有相互印证')
    return walls,axial,faces,u


def _rise(start,edge,links,faces,u,sign):
    """Walk radially out, including reliefs that fold back axially."""
    path=[]
    used={start}
    x,r,i=edge
    while i not in used:
        used.add(i)
        kind=faces[i]['code'][0]
        if kind not in (4001,4003,4005):
            break
        bigger=[q for q in links[i] if q[1]>r+EPS]
        if len(bigger)!=1:
            break
        end,high,nxt=bigger[0]
        if kind==4001:
            if abs(end-x)>EPS or abs(_dot(faces[i]['props'],u)+sign)>1.e-6:
                break
        path.append(dict(face=i,kind=kind,x=x,r=r,end=end,high=high,next=nxt))
        x,r,i=end,high,nxt
    return path


def _climb(flank,level,faces,k,tr):
    """Only to the smaller outside radius. The larger shoulder is not a groove."""
    rows=[]
    for s in flank:
        if s['high']>level+EPS and s['kind']!=4001:
            if s['kind']==4003:
                x=s['x']+(s['end']-s['x'])*(level-s['r'])/(s['high']-s['r'])
            else:
                p=faces[s['face']]['exact']
                c=inverse_point(p[:3],tr)[k]
                m,h=p[6:]
                require(abs(level-m)<=h+EPS,'恢复直径不在圆角截面内')
                off=sqrt(max(0.,h*h-(level-m)**2))
                low,high=sorted([s['x'],s['end']])
                solutions={round(q,7) for q in (c-off,c+off) if low-EPS<=q<=high+EPS}
                require(len(solutions)==1,'圆角与要求的外径未形成唯一交点')
                x,=solutions
            s=dict(s,end=round(x,7))
        rows.append(s)
        if s['high']>=level-EPS:
            break
    return rows


def _inventory(profile,obs,issues):
    walls,links,faces,u=_network(profile,obs)
    for i,(a,b,r) in sorted(walls.items(),key=lambda v:v[1]):
        flanks=[]
        for x,sign in ((a,-1),(b,1)):
            end=[e for e in links[i] if abs(e[0]-x)<EPS and abs(e[1]-r)<EPS]
            if len(end)!=1:
                issues.append(dict(kind='unresolved_outer_rim',product_face=i,station_mm=x))
                break
            flanks.append(_rise(i,end[0],links,faces,u,sign))
        if len(flanks)!=2 or not all(flanks):
            continue
        levels=[p[-1]['high'] for p in flanks]
        level=min(levels)
        left,right=(_climb(p,level,faces,profile['axis'],obs['transform']) for p in flanks)
        plane=[next((s['x'] for s in p if s['kind']==4001),None) for p in (left,right)]
        # At an unequal shoulder include the real root and the edge breaking
        # into the lower journal, not the length of the higher journal.
        xs=[s['x'] for s in left+right]+[s[-1]['end'] for s in (left,right)]
        ends=[min(xs),max(xs)]
        same=abs(levels[0]-levels[1])<EPS and all(
                p[-1]['next'] in walls for p in (left,right))
        item=dict(product_face=i,floor_mm=[a,b],floor_diameter_mm=round(2*r,7),
                  lip_mm=ends,restore_diameter_mm=round(2*level,7),
                  flank_faces=[[s['face'] for s in p] for p in (left,right)],
                  same_diameter=same)
        if None not in plane and plane[1]>plane[0]:
            item.update(shoulders_mm=plane,width_mm=round(plane[1]-plane[0],7))
        yield item


def _crossing(edge,limit):
    """One intersection with a measured generator or a tangent quadrant."""
    (a,r),(b,s)=(tuple(map(float,q)) for q in (edge.a,edge.b))
    if not edge.center:
        return a+(b-a)*(limit-r)/(s-r)
    x,m=map(float,edge.center)
    h=sqrt(max(0.,(b-a)**2-(limit-m)**2))
    return x+h if abs(x-a)<EPS else x-h


def _support(profile,lo,hi,diameter):
    """Minimum OD on the whole interval, including root arcs and both lips.

    Contour validation restricts each individual wall to a straight generator
    or one monotone quadrant. Hence both clipped endpoints suffice.
    """
    candidates=[]
    intervals=[]
    for q in profile['profile']:
        if q['side']!='outer':
            continue
        a,b=q['start'][0],q['stop'][0]
        x,y=max(a,lo),min(b,hi)
        if y-x<=EPS:
            continue
        edge=_wall(q)
        left,right=[(round(2*_radius(edge,s),7),s,q['face']) for s in (x,y)]
        candidates.extend((left,right))
        if min(left[0],right[0])>=diameter-EPS:
            continue
        if max(left[0],right[0])>diameter+EPS:
            h=_crossing(edge,diameter/2)
            if left[0]>right[0]:
                x=h
            else:
                y=h
        intervals.append([round(x,7),round(y,7)])
    require(candidates and profile['axial_limits'][0]<=lo+EPS and
            profile['axial_limits'][1]>=hi-EPS,'成品凹段超出粗车实体轴向范围')
    ranges=[]
    for a,b in sorted(intervals):
        if ranges and a-ranges[-1][1]<EPS:
            ranges[-1][1]=max(ranges[-1][1],b)
        else:
            ranges.append([a,b])
    return min(candidates),ranges


def retained(profile,obs,stock,diameters,issues):
    """Report route-supported necks separately from filled annular recesses."""
    outside=sorted((s for s in profile['segments'] if s['side']=='outer'),key=lambda s:s['ends'])
    results=[]
    for rec in _inventory(profile,obs,issues):
        results.append(rec)
        a,b=rec['floor_mm']
        lo,hi=rec['lip_mm']
        support=rec['restore_diameter_mm']
        # A real neck between two shoulders has its own confirmed
        # diameter and two shoulder stations. Do not infer it from L/D.
        controlled=[s for s,d in zip(outside,diameters) if
                    'diameter' in s and abs(s['diameter']-d)<EPS
                    and d+EPS>=rec['floor_diameter_mm']+2*stock
                    and d<support+2*stock-EPS and s['ends'][0]>=lo-EPS
                    and s['ends'][1]<=hi+EPS and
                    min(s['straight'][1],b)>max(s['straight'][0],a)+EPS]
        if rec['same_diameter']:
            # A symmetric shaft neck also has an explicit inward shift at
            # each shoulder. A partial premature cut does not satisfy it.
            l,r=rec.get('shoulders_mm',(None,None))
            controlled=[s for s in controlled if l is not None and
                        abs(s['diameter']-rec['floor_diameter_mm']-2*stock)<EPS and
                        abs(s['ends'][0]-l-stock)<EPS and abs(s['ends'][1]-r+stock)<EPS]
        if len(controlled)==1:
            s=controlled[0]
            rec.update(role='controlled_neck',face=s['wall_face'],stage_mm=s['ends'],
                       stage_diameter_mm=s['diameter'])
            continue
        (d,x,f),cuts=_support(profile,lo,hi,support+2*stock)
        gap=round((d-support)/2,7)
        kind='annular_groove' if rec['same_diameter'] else 'stepped_recess'
        rec.update(role=kind,face=f,station_mm=x,stage_min_diameter_mm=d,
                   restored_stock_mm=gap)
        if cuts:
            issues.append(dict(kind='premature_outer_cut',face=f,product_face=rec['product_face'],
                        interval_mm=[lo,hi],cuts_mm=cuts,station_mm=x,actual_diameter_mm=d,
                        minimum_diameter_mm=round(support+2*stock,7),short_by_mm=round(stock-gap,7)))
    return results
