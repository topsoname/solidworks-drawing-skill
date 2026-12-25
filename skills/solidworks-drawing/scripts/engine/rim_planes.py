"""Datum and face control sites on orthographic projections of turned ends.

Only the offset of the arrow is computed here. It always binds to the original
circle. A projected span is never substituted for a 3D straight edge.
"""
from math import dist, pi, tau, isfinite
from association_guard import require


def _loops(obj,axis):
    edges=getattr(obj,'GetEdges',None)
    if not edges or len(edges) not in (1,2):return
    loops=[]
    for e in edges:
        c=e.GetCurve
        cp=e.GetCurveParams3
        if not c or not cp or c.Identity!=3002 or abs(cp.UMaxValue-cp.UMinValue-tau)>.000001:
            return
        p=c.CircleParams
        if not p or len(p)!=7 or not all(map(isfinite,p)) or abs(p[3+axis])<.999999999 or p[6]<=0:
            return
        loops.append((p[-1]*1000,[v*1000 for v in p[:3]]))
    return sorted(loops)


def _bounds(f,axis,loops):
    if not loops:return
    R,center=loops[-1]
    r=loops[0][0] if len(loops)==2 else 0.
    if R-r<=.001 or dist(loops[0][1],center)>.0001:return
    _,area,b=f['code']
    if abs(area-pi*(R*R-r*r))>max(.001,area*1.e-7):return
    if any(abs(c+sign*(0 if j==axis else R)-b[off+j])>.0002
           for j,c in enumerate(center) for off,sign in ((0,-1),(3,1))):return
    return r,R,center


def _clear(ff,axis,sign,center,up):
    """Skip any strip hidden by a protruding shoulder or a second body."""
    back=0.
    for obj in ff.values():
        b=obj['code'][2]
        if sign*(b[axis+(3 if sign>0 else 0)]-center[axis])<=.0001:continue
        # Bound the projection of every point of this trimmed face.
        delta=sum(abs(a)*max(abs(b[i]-c),abs(b[3+i]-c))
                  for i,(a,c) in enumerate(zip(up,center)))
        back=max(back,delta)
    return back


def segments(data,scan,fid,view=None):
    from turning import _index
    ff={f['j']:f for f in scan.faces}
    f=ff[fid]
    if f['code'][0]!=4001 or f.get('shop_stock') or not hasattr(scan,'face_at'):return
    axis=max(range(3),key=lambda j:abs(f['props'][j]))
    normal=f['props'][axis]
    if abs(normal)<.999999999:return
    rings=_index(data,ff)[1].get(fid,())
    if not rings:return
    surface=scan.face_at(fid)
    if not surface:return
    size=_bounds(f,axis,_loops(surface,axis))
    if size is None:return
    r,R,center=size
    for info in rings:
        k=info['k']
        if (view is not None and k!=view) or abs(info['shape']['diameter']-2*R)>.0002:continue
        if dist(info['center'],center)>.0002 or abs(data.G[k][info['j']][5]-360.)>.0005:continue
        mat=data.views[k]['mat']
        i=info['dim']
        s=info['scale']
        n=[0,0]
        n[i]=round(normal*mat[3*axis+i])
        up=mat[1-i:9:3]
        if abs(n[i])!=1 or abs(up[axis])>1.e-7:continue
        inner=max(r,_clear(ff,axis,normal,center,up))
        if s*(R-inner)<4.:continue
        def local(a):
            v=info['cx']+a*s
            return [info['pos'],v] if i==0 else [v,info['pos']]
        for start,end in ((-R,-inner),(inner,R)):
            # The span is used for placement only, never sent to the model.
            a,b=local(start),local(end)
            edge=info['j']
            segment=[edge,'l',*a,*b,0,0,a,b]
            yield k,edge,segment,tuple(n),False


def reference(f,g,ends):
    return dict(normal=list(f['props']),bounds=list(f['code'][2]),area=f['code'][1],
                span=[list(ends[:2]),list(ends[2:])],center=list(g[9]))


def verify(row,target,entry):
    meta=entry['end_plane']
    normal=meta['normal']
    curve=target[1]
    require(curve[0]=='circle' and len(curve)==5 and abs(curve[4]-tau)<.00001 and
            abs(abs(sum(a*b for a,b in zip(curve[2],normal)))-1.)<.000001 and
            dist(curve[1],meta['center'])<.002,'端面标注失去完整的垂直圆边')
    require(len(target)>2 and sum(face[1]==4001 and abs(face[2]-meta['area'])<.002 and
            dist(face[3],meta['bounds'])<.003 and dist(face[4],normal)<.00001
            for face in target[2])==1,'投影圆边指向了其他端面')
    tip=entry['tip']
    a,b=meta['span']
    i=int(abs(a[0]-b[0])<.001)
    require(abs(tip[1-i]-a[1-i])<.03 and
            min(a[i],b[i])+1.5<=tip[i]<=max(a[i],b[i])-1.5,
            '在端面的空心区或交角附近落点')
    if entry['kind']==2:
        # SW 2021 emits datum triangles as a separate display primitive, without
        # a leader point. Recover their stations from the actual normal stroke.
        lanes=[(p,q) for p,q in row.get('lines',())
               if abs(p[i]-q[i])<.02 and abs(p[1-i]-q[1-i])>2 and
               min(dist(p,tip),dist(q,tip))<3. and abs(p[i]-tip[i])<.035]
        require(len(lanes)==1,'端面基准指示线的方向或落点改变')
