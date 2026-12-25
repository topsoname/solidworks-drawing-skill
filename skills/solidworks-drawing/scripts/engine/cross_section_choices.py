"""Find alternative end profiles for a pair of fully inked projections.

A pair of rectilinear views does not force a union of rectangular cells.
Work in strips on their common model axis. The end profile within a strip
can include sloping flanks or undercuts. Reject by silhouette, line type,
then by the ordered material intervals on each side of a junction.
Validate independent solids by hidden-line removal in both given views.
"""
from itertools import product,permutations
from functools import lru_cache
from projection_frame import AXES
from orthogonal_cells import _stations
from view_envelope import _area,_extrude,_single,check,projection


def _lines(loop):
    return zip(loop,loop[1:]+loop[:1])


def _simple(loop):
    """Drop a straight intermediate point; it is not a longitudinal edge."""
    out=[]
    for i,p in enumerate(loop):
        a,b=loop[i-1],loop[(i+1)%len(loop)]
        if abs((p[0]-a[0])*(b[1]-p[1])-(p[1]-a[1])*(b[0]-p[0]))>1.e-10:
            out.append(p)
    if _area(out)<0:out.reverse()
    index=out.index(min(out))
    return tuple(out[index:]+out[:index])


def _caps(t,z):
    """Flat base with convex or concave piecewise linear upper boundary."""
    n,m=len(t),len(z)
    if n<2 or m<2:return
    bottom,*top=z
    ends=[(u,) for u in z]
    mid=[(u,) for u in top]+list(permutations(top,2))
    if n<=6 and m<=5 and (m*m)*(len(mid)**(n-2))<=14500:
        for seq in product(ends,*([mid]*(n-2)),ends):
            if any(not any(w in q for q in seq) for w in top):continue
            roof=[(u,h) for u,group in zip(t,seq) for h in group]
            if roof[0][1]!=bottom:roof.insert(0,(t[0],bottom))
            if roof[-1][1]!=bottom:roof.append((t[-1],bottom))
            if len(roof)>2:yield tuple(roof)
    # A projecting strip or an inset dovetail with two independent widths.
    if n==6 and m==3:
        for a,b in ((t[1],t[2]),(t[2],t[1])):
            for c,d in ((t[3],t[4]),(t[4],t[3])):
                for p,q in ((z[1],z[2]),(z[2],z[1])):
                    yield ((t[0],bottom),(t[0],p),(a,p),(b,q),
                           (c,q),(d,p),(t[-1],p),(t[-1],bottom))


def _profiles(t,z):
    for i,(a,b) in enumerate(((t,z),(z,t))):
        for c in (b,b[::-1]):
            for line in _caps(a,c):
                yield _simple(line if i==0 else tuple((v,u)for u,v in line))
    if len(t)==len(z)==3:
        yield _simple(((t[0],z[1]),(t[1],z[0]),(t[2],z[1]),(t[1],z[2])))


def _hits(loop,d,u,vertices=False):
    """Material interval endpoints, in order toward the viewer."""
    along=1-d
    depths=[]
    for a,b in _lines(loop):
        x,y=a[d],b[d]
        if min(x,y)<u<max(x,y):
            depths.append(a[along]+(b[along]-a[along])*(u-x)/(y-x))
        elif vertices and x==u:depths.append(a[along])
    return sorted(depths)


def _matches(loop,levels):
    for d,station in enumerate(levels):
        by={}
        for p in loop:
            x,y=p[d],p[1-d]
            by[x]=max(by.get(x,y),y)
        if len(by)!=len(station):return False
        for u,kind in station:
            if u not in by:return False
            seen=max(_hits(loop,d,u,True))<=by[u]+1.e-7
            if seen!=(kind=='visible'):return False
    return True


@lru_cache(maxsize=96)
def _options(a,b):
    if min(len(a),len(b))<2:return ()
    t=tuple(r[0]for r in a)
    z=tuple(r[0]for r in b)
    return tuple(sorted((p for p in set(_profiles(t,z)) if _matches(p,(a,b))),
                        key=lambda p:(len(p),-_area(p),p)))


def _compare(a,b,eps):
    if not a and not b:return None
    if not a or not b or abs(a[-1]-b[-1])>eps:return 'visible'
    if len(a)!=len(b) or any(abs(x-y)>eps for x,y in zip(a,b)):return 'hidden'
    return None


def _join(p,q,tests,eps):
    """Inside an open station interval the two boundaries are affine."""
    for d,m,t in tests:
        for u in m:
            if _compare(_hits(p,d,u),_hits(q,d,u),eps)!=t:return False
    return True


def _strips(rows,eps):
    if len(rows)!=2 or any('hidden' not in r['lines'] for r in rows.values()):return
    views=sorted(rows,key='FUBDLR'.index)
    a,b=(AXES[v][2] for v in views)
    if abs(a)==abs(b):return
    k=6-abs(a)-abs(b)
    grid,marks=_stations(rows,eps)
    common=grid[k-1]
    if len(common)>14:return
    scales=[]
    for v,u in [(views[1],a),(views[0],b)]:
        d=abs(u)-1
        s=1 if u>0 else -1
        coords=[x*s for x in grid[d]]
        scales.append((v,d,coords))
    profiles=[]
    seams=[]
    for i in range(len(common)):
        levels=[]
        tests=[]
        for j,(v,d,coords) in enumerate(scales):
            levels.append(tuple(sorted((x,marks[v,d,h,i]) for h,x in enumerate(coords)
                                       if (v,d,h,i) in marks)))
            for h,(x,y)in enumerate(zip(coords,coords[1:])):
                key=marks.get((v,k-1,i,h))
                tests.append((j,(x*.75+y*.25,x*.25+y*.75),key))
        seams.append(tests)
        if i==len(common)-1:break
        choices=_options(*levels)
        if not choices or len(choices)>135:return
        profiles.append(choices)
    cross={1:'L',2:'F',3:'U'}[k]
    def coords(p):
        t,z=p
        r={abs(a):t if a>0 else -t,abs(b):z if b>0 else -z}
        return tuple(r[abs(j)]*(1 if j>0 else -1) for j in AXES[cross][:2])
    return common,cross,profiles,seams,coords



def _order(path):
    """Prefer plain seats on a common base, then short descriptions."""
    flats=0
    oblique=0
    for shape in path:
        if not shape:continue
        bottom=min(v for u,v in shape)
        for a,b in _lines(shape):
            if a[1]==b[1]==bottom:flats+=1
            if a[0]!=b[0] and a[1]!=b[1]:oblique+=1
    return (len(set(path)),sum(map(len,path))+oblique*2-2*flats,
            -sum(map(_area,path)),path)


def _stable(path,eps):
    """A sub-resolution kink in a straight ramp cannot explain a long stroke."""
    from math import hypot
    for loop in path:
        for i,p in enumerate(loop):
            a,b=loop[i-1],loop[(i+1)%len(loop)]
            dx,dy=b[0]-a[0],b[1]-a[1]
            if abs(dx*(p[1]-a[1])-dy*(p[0]-a[0]))<eps*hypot(dx,dy):return False
    return True


def _align(path,eps):
    """Meet the same longer ramp with the short ramp's return face.

    One shared end is required. Move only the free end along its return,
    not the given observations. Ambiguous intersections are not snapped.
    """
    def tilted(p,q):
        return all(x!=y for x,y in zip(p,q))
    changes={}
    for i,loop in enumerate(path):
        for j,v in enumerate(loop):
            for n in (-1,1):
                a,b=loop[(j+n)%len(loop)],loop[(j-n)%len(loop)]
                if not tilted(a,v) or tilted(v,b):continue
                d=int(v[1]==b[1])
                k=1-d
                for adj in (i-1,i+1):
                    if not 0<=adj<len(path):continue
                    for p,q in _lines(path[adj]):
                        if q==a:p,q=q,p
                        if p!=a or not tilted(a,q):continue
                        r=(v[d]-a[d])/(q[d]-a[d])
                        if not 0<r<1:continue
                        w=a[k]+r*(q[k]-a[k])
                        if 1.e-7<abs(w-v[k])<=eps:
                            changes.setdefault((i,j),set()).add((d,w))
    if not changes or any(len(c)>1 for c in changes.values()):return
    out=list(map(list,path))
    for (i,j),match in changes.items():
        d,w=next(iter(match))
        out[i][j]=tuple(z if n==d else w for n,z in enumerate(out[i][j]))
    return tuple(map(tuple,out))


def _possible(choices,seams,epsilon,budget=7500):
    cost=0
    queue=[()]
    for i,items in enumerate(choices+[ ((),) ]):
        nextq=[]
        cache={}
        for path in queue:
            prev=path[-1] if path else ()
            if prev not in cache:
                cost+=len(items)
                if cost>budget:return []
                cache[prev]=[p for p in items if _join(prev,p,seams[i],epsilon)]
            for p in cache[prev]:
                nextq.append(path+(p,))
                if len(nextq)>budget:return []
        queue=sorted(nextq,key=_order)[:96]
        if not queue:break
    return [x[:-1] for x in queue]


def _solid(bands,view,box):
    from study_union import fused
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    body=None
    for low,high,loop in bands:
        part=_extrude(view,loop,box,limits=(low,high))
        if body is None:body=part
        else:
            body=fused(body,part,disjoint=True)
    fix=ShapeUpgrade_UnifySameDomain(body,True,True,True)
    fix.Build()
    return _single(fix.Shape())


def _signature(edges):
    return tuple(sorted((e['visible'],*sorted(tuple(round(x,6)for x in p)
                        for p in (e['a'],e['b']))) for e in edges))


def survey(rows,box,eps,*,already=(),limit=3,trials=16):
    """Bounded counterexamples. Failing to find one never proves uniqueness."""
    from step_sight import _encode_edges
    info=_strips(rows,eps)
    if not info:return []
    grid,cross,choices,seams,coords=info
    options=[(p,False) for p in _possible(choices,seams,1.e-6) if _stable(p,eps)]
    if not options:
        for lines in _possible(choices,seams,eps):
            match=_align(lines,eps)
            if match and _stable(match,eps):options.append((match,True))
    known={_signature(projection(r['body'],cross)) for r in already if not r['discrepancy_mm']}
    outputs=[]
    for lines,adjusted in options[:trials]:
        bands=[(x,y,list(map(coords,p)))for p,x,y in zip(lines,grid,grid[1:])]
        try:
            solid=_solid(bands,cross,box)
            clean=_encode_edges(solid)
            checks=check(clean,rows,eps)
            if any(r['length'] for r in checks.values()):continue
            signature=_signature(projection(clean,cross))
        except (RuntimeError,ValueError):continue
        if signature in known:continue
        known.add(signature)
        outputs.append(dict(from_views=list(rows),profile_view=cross,bands=bands,ramp_join=adjusted,shape=solid,
                            body=clean,checks=checks,discrepancy_mm=0.))
        if len(outputs)>=limit:break
    return outputs


def _long_rows(rows,box,v,k,kind,eps):
    axes=AXES[v][:2]
    j=0 if abs(axes[0])==k else 1
    start,stop=box[k-1]
    points=[]
    for p,q in rows[v]['lines'][kind]:
        x,y=sorted(a[j]*(1 if axes[j]>0 else -1) for a in (p,q))
        if (abs(x-start)<=eps and abs(y-stop)<=eps and
                abs(q[1-j]-p[1-j])<=eps):
            u=(p[1-j]+q[1-j])*.5
            points.append(u if axes[1-j]>0 else -u)
    return sorted(set(points))


def _runner_profiles(rows,box,eps):
    """Four full-length dashed lines can indicate two feet or one tapered foot."""
    v,w=rows
    a,b=AXES[v][2],AXES[w][2]
    if abs(a)==abs(b):return
    k=6-abs(a)-abs(b)
    cross={1:'L',2:'F',3:'U'}[k]
    for v,w in ((v,w),(w,v)):
        level=AXES[v][2]
        t=abs(AXES[w][2])
        tracks=_long_rows(rows,box,v,k,'hidden',eps)
        if len(tracks)!=4:continue
        ends=box[t-1]
        all_t=[ends[0],*tracks,ends[1]]
        if min(q-p for p,q in zip(all_t,all_t[1:]))<=2*eps:continue
        steps=_long_rows(rows,box,w,k,'visible',eps)
        far,near=box[abs(level)-1][::1 if level>0 else -1]
        if level<0:steps.reverse()
        if len(steps)<2 or abs(steps[0]-far)>eps:continue
        seat=steps[1]
        if min(abs(seat-near),abs(far-seat))<=2*eps:continue
        def points(poly):
            def pair(d,h):
                xyz={t:d,abs(level):h}
                return tuple(xyz[abs(j)]*(1 if j>0 else -1) for j in AXES[cross][:2])
            return [pair(d,h)for d,h in poly]
        p,r=ends
        pad=1.+(r-p)*.03
        high=near+(pad if level>0 else -pad)
        clip=points([(p-pad,seat),(r+pad,seat),(r+pad,high),(p-pad,high)])
        a,b,c,d=tracks
        for i,j,m,n in [(a,d,c,b),(b,c,d,a)]:
            side=points([(i,far),(j,far),(m,seat),(n,seat)])
            yield k,cross,clip,[side]
        twins=[points([(i,far),(j,far),(j,seat),(i,seat)])for i,j in [(a,b),(c,d)]]
        yield k,cross,clip,twins


def runner_choices(rows,box,eps,*,already,limit=2):
    """Keep the entire opposite side, including oblique or stepped crowns."""
    if len(rows)!=2 or any('hidden' not in r['lines'] for r in rows.values()):return []
    base=[r for r in already if not r['discrepancy_mm']]
    if not base:return []
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from study_union import fused
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from step_sight import _encode_edges
    clean=base[0]['shape']
    known=None
    out=[]
    for k,cross,clip,feet in _runner_profiles(rows,box,eps):
        if known is None:
            known={_signature(projection(r['body'],cross)) for r in base}
            bounds=Bnd_Box()
            BRepBndLib.AddOptimal_s(clean,bounds,False,False)
            lo,hi=(p.Coord(k) for p in (bounds.CornerMin(),bounds.CornerMax()))
        try:
            op=BRepAlgoAPI_Common(clean,_extrude(cross,clip,box))
            if not op.IsDone():continue
            part=op.Shape()
            for section in feet:
                tool=_extrude(cross,section,box,limits=(lo,hi))
                part=fused(part,tool)
            un=ShapeUpgrade_UnifySameDomain(part,True,True,True)
            un.Build()
            body=_single(un.Shape())
            encoded=_encode_edges(body)
            checks=check(encoded,rows,eps)
            if any(r['length'] for r in checks.values()):continue
            signature=_signature(projection(encoded,cross))
        except (RuntimeError,ValueError):continue
        if signature in known:continue
        known.add(signature)
        out.append(dict(from_views=list(rows),profile_view=cross,feet=feet,shape=body,
                        body=encoded,checks=checks,discrepancy_mm=0.))
        if len(out)>=limit:break
    return out


def extend(job,meta,models):
    """Search for counterexamples to an otherwise plausible rectilinear answer."""
    if len(job['given'])!=2 or meta.get('hidden_omitted'):return meta,models
    from view_envelope import prepare
    eps=job.get('epsilon',.001)
    rows,box=prepare(job['given'],eps)
    kept=[r for r in models if not r['discrepancy_mm']]
    cap=4-len(kept)
    extra=[]
    if meta['scope']=='observed_stations' and cap>0:
        extra=survey(rows,box,eps,already=kept,limit=cap)
    if len(extra)<cap:
        extra.extend(runner_choices(rows,box,eps,already=kept+extra,limit=cap-len(extra)))
    if not extra and not kept and meta['scope']=='observed_stations':
        from ledge_ramps import suggest
        extra=suggest(rows,box,eps)
        if extra:meta['evidence_required']='profile_curvature'
    meta['profile_search']='bounded'
    if extra:
        prefix={k:meta[k] for k in ('scope','state','complete','questioned_spans') if k in meta}
        if 'questioned_spans' in meta:del meta['questioned_spans']
        joined=kept+extra
        meta.update(scope='section_profiles',initial=prefix,complete=False,
                    state='ambiguous' if len(joined)>1 else 'consistent_envelope')
        if len(joined)==1 and 'curved_ramp' in joined[0]:meta['state']='review'
        return meta,joined
    return meta,models


def missing_views(job):
    axes={abs(AXES[v][2])for v in job['given']}
    return [v for v in job.get('output',['F','L','U']) if abs(AXES[v][2]) not in axes]
