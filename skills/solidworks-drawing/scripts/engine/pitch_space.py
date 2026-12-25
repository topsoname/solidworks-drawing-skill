"""Plan legible pitch setting angles before calling SOLIDWORKS.

All distances are projected millimetres. Stroke hints are for layout only.
The displayed arms and arcs are always made by the native centre-mark group.
"""
from math import cos, sin, dist, degrees, tau
from association_guard import require
from sheet_layout import inside, overlap, crosses
from turret_polar import arc_lines, point


def _room(rect,c,r):
    a,b,x,y=rect
    l,u=c
    near=max(0.,a-l,l-x)**2+max(0.,b-u,u-y)**2
    far=max(abs(l-a),abs(l-x))**2+max(abs(u-b),abs(u-y))**2
    return near>(r+.6)**2 or (r>10. and far<(r-.6)**2)


def _fits(rect,paper):
    return not paper or (paper[0]<rect[0] and paper[1]<rect[1] and
                         rect[2]<paper[2] and rect[3]<paper[3])


def _available(k,views,blocked):
    l,b,r,u=views[k]['outline']
    others=[a['outline'] for j,a in views.items() if j!=k and 'outline' in a]
    keep=[t for t in others if t[0]>r or t[1]>u or t[2]<l or t[3]<b]
    return list(blocked)+keep


def _witness_start(g,edge,c,t,scale,ref):
    # Estimate the native overrun. Prefer the arm on an actual hole to
    # extending a cardinal datum right through that hole.
    if edge is None:return ref
    return dist(g[edge][2:4],c)+g[edge][4]*scale*.5


def _axis_reference(edge,t,c,members,g):
    if edge is not None:return edge
    u,v=cos(t),sin(t)
    choices=[]
    for i in members:
        x,y=g[i][2]-c[0],g[i][3]-c[1]
        z=x*u+y*v
        if z>.01 and abs(x*v-y*u)<min(.001,z*.00001):
            choices.append((z,i))
    return max(choices)[1] if choices else None


def _box(c,r,angle,span):
    # Text follows the drawing font and approved angular format. Reserve a
    # little extra room for a horizontal degree sign and the broken arc.
    n=degrees(span)
    w=5.2 if abs(n-round(n))<.00005 else 10.5
    x,y=point(c,r,angle)
    return x-w,y-2.9,x+w,y+2.9


def _sector(spec,k,base,coaxial,geometry,scale,limits,guards,lines,circles,prior):
    c=spec['c']
    a=spec['start']
    span=spec['span']
    mid=a+span*.5
    angles=(a,a+span)
    members=[i for p in coaxial for i in p['members']]
    edges=tuple(_axis_reference(i,t,c,members,geometry) for i,t in zip(spec['edges'],angles))
    start=[_witness_start(geometry,i,c,t,scale,base) for i,t in zip(edges,angles)]
    preferred=max(19.,max(start)+7.,base+11.)
    # A dimension and its number must clear both the PCD and the nearby
    # coaxial rim. Keep inner space available when the rim is much larger.
    local=[r for p,r in circles if dist(p,c)<.003 and base-1.<=r<preferred+10.]
    aim=max([preferred]+[r+8. for r in local])
    choices=[]
    for r in dict.fromkeys([aim]+[aim+n*2. for n in range(1,21)]+
                           [aim-n*2. for n in range(1,11)]):
        if r<max(13.,max(start)+4.,base+6.):continue
        box=_box(c,r,mid,span)
        if (not _fits(box,limits) or any(overlap(box,t) for t in guards) or
                any(not _room(box,p,R) for p,R in circles) or any(inside(s,box) for s in lines)):
            continue
        rays=[point(c,u,t)+point(c,r+2,t) for u,t in zip(start,angles)]
        arc=arc_lines(c,r,a,span)
        strokes=arc+rays
        if any(inside(s,b) for s in strokes for b in guards):continue
        x,y=zip(*(p for s in strokes for p in (s[:2],s[2:])))
        if not _fits((min(x)-.5,min(y)-.5,max(x)+.5,max(y)+.5),limits):continue
        if any(abs(r-r0)<6. and any(min(a+span,a0+w0+shift)>max(a,a0+shift)+.0001
               for shift in (-tau,0.,tau)) for r0,a0,w0 in prior):continue
        if any(dist(p,c)<.003 and abs(r-R)<4. for p,R in circles):continue
        # Avoid placing an angle over a different set of drilled openings.
        if any(dist(p,c)>.003 and R<14. and any(inside(z,(p[0]-R,p[1]-R,p[0]+R,p[1]+R))
                    for z in arc) for p,R in circles):continue
        crossing=sum(crosses(s,t) for s in strokes for t in lines)
        cost=.6*abs(r-aim)+.4*(r-base)+2.*crossing
        choices.append((cost,r,box,strokes))
        if not crossing and abs(r-aim)<.001:break
    require(choices,str(k)+' 角向定位与轮廓或邻项冲突，需调整图幅或局部表达')
    _,radius,box,strokes=min(choices,key=lambda t:t[:2])
    spec.update(edges=edges,radius=float(radius))
    return box,strokes


def reserve(rows,data,limits,blocked):
    """Route concentric rings together and return text boxes to the leader planner."""
    reserved=[]
    for k in dict.fromkeys(p['k'] for p in rows if p.get('clocking')):
        from leader_space import _geometry
        geo=data.G[k]
        scale=data.views[k]['scale']
        guard=_available(k,data.views,blocked)
        lines,rings=_geometry(geo,scale)
        lines=lines.tolist()
        circles=[((x,y),r) for x,y,r,_ in rings]
        current=[p for p in rows if p['k']==k]
        circles.extend((p['center'],scale*p['diameter']/2) for p in current)
        done=[]
        for row in current:
            c=row['center']
            peers=[p['pattern'] for p in current if dist(c,p['center'])<.002 and
                   abs(p['members'][0]['z']-row['members'][0]['z'])<.002]
            base=max(p['diameter']*scale/2 for p in peers)
            for spec in row.get('clocking',()):
                box,strokes=_sector(spec,k,base,peers,geo,scale,limits,guard,lines,circles,
                                  [r[1:] for r in done if dist(c,r[0])<.002])
                row['pattern'].setdefault('layout_strokes',[]).extend(strokes)
                reserved.append(box)
                guard.append(box)
                lines.extend(strokes)
                done.append((c,spec['radius'],spec['start'],spec['span']))
    return reserved


def spots(marks,data):
    """Arrange the PCD and the shared callout jointly, using different arrow origins."""
    result=[]
    for row in marks:
        p=row['pattern']
        scale=data.views[row['k']]['scale']
        p.update(view=row['k'],value=p['diameter'],rows=['Ø'+f"{p['diameter']:g}"],
                 openings=[[*t['p'],t['d']*scale*.5] for t in row['members']])
        if row.get('connect',0)&4:
            strokes=p.setdefault('layout_strokes',[])
            for member in row['members']:
                line=[*p['center'],*member['p']]
                if line not in strokes:strokes.append(line)
        result.append(p)
    return result


def arrange_wizard(patterns,groups,data,openings,chains,limits,issues,blocked=()):
    """Share the same leader and setting-angle planner with physical Hole Wizard families."""
    from turret_engine import arrange
    from turret_polar import pitch_angles
    from turret_sw_centers import center_plan
    from association_guard import AssociationError
    rows=[]
    keep=list(blocked)
    for k in dict.fromkeys(p['view'] for p in patterns):
        current=[]
        for p in patterns:
            if p['view']!=k:continue
            if len(p['members'])==2 or p.get('arc'):
                x,y=p['xy']
                keep.append((x-7,y-4,x+7,y+4))
            else:current.append(p)
        if not current:continue
        plans=center_plan(k,data.G[k],[],current)
        for plan in plans:
            p=plan['pattern']
            plan['clocking']=pitch_angles(p,data.G[k],openings.get(k,()))
        fixed=[]
        for c in chains:
            x,y=c['xy']
            u,v=(6,3) if c['axis']=='h' else (3,6)
            fixed.append((x-u,y-v,x+u,y+v))
        try:
            keep.extend(reserve(plans,data,limits,keep+fixed))
        except AssociationError as error:
            issues.append(('角向定位',k,str(error)))
        for plan in plans:
            if all('radius' in z for z in plan['clocking']):
                plan['pattern']['clocking']=plan['clocking']
            rows.append(plan)
    labels=spots(rows,data)
    arrange([*groups,*labels],data.views,data.G,chains,limits,blocked_boxes=keep)
    for p in labels:
        if not p.get('xy'):
            issues.append(('分布圆缺少空白',p['view'],p['members'],p.get('layout_review')))
        p.pop('layout_strokes',None)
    patterns[:]=[p for p in patterns if p.get('xy')]
