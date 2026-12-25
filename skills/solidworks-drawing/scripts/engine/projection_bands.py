"""Explain line-only contact in an exercise without making it a CAD solid.

One view partitions a silhouette. The other views supply a common depth
station. Test parallel constant sections on either side. This is a
restricted family. A projection-compatible zero-thickness junction is
neither an admissible solid nor evidence for a missing design feature.
"""
from collections import defaultdict
from math import dist,fsum
from projection_frame import AXES,dot
from projection_intervals import _trace_line
from projection_panels import _point,_model_space
from projection_rays import _convex
from projection_shadow import _normal,_picture
from view_envelope import _area,_near,outline,discrepancy


def _levels(rows,v,eps):
    # Only accept an independently registered intermediate station in
    # both transverse views. Never infer it from answer contour proportions.
    depth=AXES[v][2]
    grids=[]
    for name,r in rows.items():
        if name==v:continue
        other=AXES[name]
        if abs(other[2])==abs(depth):return
        j=int(abs(other[1])==abs(depth))
        scale=1 if other[j]==depth else -1
        values=[]
        for lines in r['lines'].values():
            for p,q in lines:
                if min(abs(a-b) for a,b in zip(p,q))>eps:return
                if abs(p[j]-q[j])<=eps:values.append(p[j]*scale)
        ds=[]
        for x in sorted(values):
            if not ds or x-ds[-1]>eps:ds.append(x)
        if len(ds)!=3 or min(ds[1]-ds[0],ds[2]-ds[1])<=4*eps:return
        grids.append(ds)
    if len(grids)!=2 or len({abs(AXES[k][2]) for k in rows})!=3:return
    if any(abs(a-b)>eps for a,b in zip(*grids)):return
    return [(a+b)*.5 for a,b in zip(*grids)]


def _runs(n,joins):
    """Each cell is occupied in the far, near, or both depth bands."""
    adj=[[] for _ in range(n)]
    for (i,j),vis in joins:
        adj[i].append((j,vis))
        adj[j].append((i,vis))
    order=[]
    while len(order)<n:
        order.append(min((i for i in range(n) if i not in order),
                         key=lambda i:(-sum(j in order for j,_ in adj[i]),-len(adj[i]),i)))
    chosen=[0]*n
    def search(k):
        if k==n:
            if 3 in chosen:yield tuple(chosen)  # positive area shared across the station
            return
        i=order[k]
        for mask in (1,2,3):
            if any(chosen[j] and (chosen[j]==mask or bool((chosen[j]^mask)&2)!=vis)
                   for j,vis in adj[i]):continue
            chosen[i]=mask
            yield from search(k+1)
        chosen[i]=0
    yield from search(0)


def _surface(view,levels,cells,uses,masks):
    # Only exterior faces. Cancel full shared faces of neighbouring
    # prisms, including partial patches on the middle station.
    adjacent=defaultdict(list)
    triangles=[]
    def face(vertices):
        middle=tuple(fsum(xs)/len(vertices) for xs in zip(*vertices))
        for a,b in zip(vertices,vertices[1:]+vertices[:1]):
            adjacent[tuple(sorted((a,b)))].append(_normal(a,b,middle))
            triangles.append((a,b,middle))
    def point(p,k):return _point(view,p,levels[k])
    for cell,mask in zip(cells,masks):
        low,high=int(mask==2),2-int(mask==1)
        for k in (low,high):face([point(p,k) for p in cell])
    for (a,b),ids in uses.items():
        for j in (0,1):
            if sum(bool(masks[i]&(1<<j)) for i in ids)==1:
                face([point(a,j),point(b,j),point(b,j+1),point(a,j+1)])
    contacts=[]
    edges=[]
    for e,ns in adjacent.items():
        if len(ns)==4:contacts.append(e)
        elif len(ns)!=2:raise ValueError('剖面边界不闭合')
        elif abs(dot(*ns))>1.-1.e-10:continue
        edges.append(e)
    return triangles,edges,contacts


def inspect(rows,v,eps):
    """Check the paper construction after ordinary solid reconstruction failed."""
    if len(rows)!=3 or any('hidden' not in r['lines'] for r in rows.values()):return
    levels=_levels(rows,v,eps)
    if not levels:return
    ink=[dict(a=a,b=b,visible=k=='visible') for k,ls in rows[v]['lines'].items() for a,b in ls]
    if all(min(abs(x-y) for x,y in zip(t['a'],t['b']))<=eps for t in ink):return
    loops=outline([(t['a'],t['b']) for t in ink],eps,interior=True)
    if not 2<=len(loops)<=8 or not all(map(_convex,loops)):return
    if abs(fsum(_area(lp)for lp in loops)-_area(rows[v]['outline']))>eps**2:return
    uses=_model_space(loops,eps)
    joins=[]
    for (a,b),ids in uses.items():
        t=_trace_line(dict(a=a,b=b),ink,eps)
        if len(t)!=1 or t[0]['state'] not in ('visible','hidden'):return
        vis=t[0]['state']=='visible'
        if len(ids)==2:joins.append((ids,vis))
        elif len(ids)!=1 or not vis:return
    points={p for e in uses for p in e}
    cells=[]
    for loop in loops:
        cell=[]
        for a,b in zip(loop,loop[1:]+loop[:1]):
            cell.append(a)
            cell.extend(sorted((p for p in points if p!=a and p!=b and _near(p,a,b,eps)),
                               key=lambda p:dist(p,a)))
        cells.append(cell)
    out=dict(view=v,eye_axis=AXES[v][2],stations=levels,considered=0,
             state='no_matching_profile',family='two_constant_sections')
    closest=None
    for masks in _runs(len(loops),joins):
        out['considered']+=1
        if out['considered']>48:return
        tris,edges,contacts=_surface(v,levels,cells,uses,masks)
        errors={key:discrepancy(r['lines'],_picture(tris,edges,key),eps)
                for key,r in rows.items()}
        total=fsum(x['length'] for x in errors.values())
        if closest is None or total<closest:
            closest=total
            out['nearest_discrepancy_mm']=total
            out['disagreement']={k:err for k,err in errors.items() if err['length']}
        if total:continue
        details=dict(cells=[dict(loop=c,far=bool(m&1),near=bool(m&2))for c,m in zip(cells,masks)],
                     contact_edges=sorted(contacts))
        out.update(details,state='edge_contact' if contacts else 'projection_match_only')
        if not contacts:break
    return out
