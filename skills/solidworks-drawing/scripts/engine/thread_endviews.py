"""End-on external threads. Omit only the chamfer circle of a proven thread.

A root arc and a chamfer can have the same projected radius. Hiding the
wrong edge can erase the crest or a functional counterbore. Match the
actual cylinder, full conical ring and terminal plane, and retain the
longitudinal outline. No model edits or replacement drawing geometry.
"""
from collections import Counter
from math import atan2, degrees, dist, hypot, isfinite, pi, tau

from association_guard import require
from feature_views import _camera, _matches
from taper_geometry import profile
from turret_reproject import dot

EPS=.001


def visible_arc(a,call):
    """Read the native display, in sheet millimetres including view depth."""
    if a.GetType!=1 or a.IsDangling or a.Visible!=1:return
    d=call(a.GetDisplayData)
    if not d or call(d.GetArcCount)!=1 or call(d.GetLineCount):return
    r=d.GetArcAtIndex2(0)
    if (not r or len(r)!=17 or not all(map(isfinite,r)) or
            abs(abs(r[15])-1.)>.000001 or hypot(*r[13:15])>.000001):return
    p,q,c=([1000*x for x in r[i:i+3]]for i in (4,7,10))
    rad=dist(p,c)
    if (rad<.05 or abs(rad-dist(q,c))>EPS or
            max(abs(x[2]-c[2]) for x in (p,q))>EPS):return
    u,v=(atan2(y-c[1],x-c[0]) for x,y,_ in (p,q))
    sweep=degrees(((v-u)*(1 if r[16] else -1)*r[15])%tau)
    # Identification window, not a mandated arc angle. SW2021 may emit 300°.
    if not 240.-EPS<=sweep<=300.+EPS:return
    return dict(center=c,diameter=2*rad,sweep=round(sweep,4),start=p,end=q)


def _rim(g,m,c,d):
    return (len(g)==10 and g[1]=='c' and abs(g[5]-360.)<.0005 and
            abs(g[4]-d)<EPS and dist(g[9],c)<EPS and
            _matches(m,c,(g[2],g[3],g[6])) and
            all(len(p)==3 and abs(p[2]-g[6])<EPS and
                abs(dist(p[:2],g[2:4])-m[12]*d/2)<EPS for p in g[7:9]))


def candidate(meta,edges,adj,ff,owner,arc):
    """Check every condition in the same view. A matching radius alone has no weight."""
    m=_camera(meta)
    if (not m or not arc or meta.get('type') not in (4,7) or meta.get('broken_out')
            or owner not in ff):return
    land=ff[owner]
    p=land.get('props') or ()
    if (land['code'][0]!=4002 or land.get('rev') is not False or len(p)!=7
            or not all(map(isfinite,p)) or abs(hypot(*p[3:6])-1000.)>.001):return
    n=m[2:9:3]
    major=p[6]*2
    root=arc['diameter']/m[12]
    if not .60*major<root<major-EPS or abs(abs(dot(n,p[3:6]))-1000.)>.001:return
    options=[]
    for i,g in edges.items():
        near=adj.get(i,())
        if len(near)!=2 or owner not in near or len(set(near))!=2:continue
        j=next(t for t in near if t!=owner)
        cone=ff.get(j)
        if not cone or cone['code'][0]!=4003:continue
        shape=profile(cone)
        if (not shape or shape['end']!='ring' or shape['side']!='outside'
                or abs(shape['included_deg']-90)>.001 or
                dist(shape['axis_to_small'],n)>.000001):continue
        outer,small=shape['diameters']
        a,b=shape['large_center'],shape['small_center']
        if (abs(major-outer)>EPS or not _rim(g,m,a,major) or
                not _matches(m,a,arc['center']) or
                shape['length']>min(.16*major,major-root)+EPS):continue
        v=[a[t]-p[t] for t in range(3)]
        if hypot(*(x-y*dot(v,n) for x,y in zip(v,n)))>EPS:continue
        # The section must terminate at the small end, not continue into
        # a second journal. Require a complete terminal disk.
        for e,h in edges.items():
            pair=adj.get(e,())
            if e==i or len(pair)!=2 or j not in pair or len(set(pair))!=2:continue
            end=ff.get(next(t for t in pair if t!=j))
            if (not end or end['code'][0]!=4001 or not _rim(h,m,b,small)
                    or len(end.get('props') or ())!=3 or dist(end['props'],n)>.000001
                    or abs(end['code'][1]-pi*small**2/4)>.003):continue
            # No other visible edge, even at another plane, may impersonate
            # the two boundaries in this projection.
            if any(t not in (i,e) and other[1]=='c' and dist(other[2:4],g[2:4])<.002
                   and min(abs(other[4]-w) for w in (major,small))<.002
                   for t,other in edges.items()):continue
            options.append(dict(hide=e,keep=i,small=small,major=major,a=a,b=b,arc=arc,
                                owner_box=list(land['code'][2]),cone_box=list(cone['code'][2])))
    if len(options)==1:return options[0]


def _edge_matches(edge,c,diameter,call,box):
    curve=call(edge.GetCurve)
    if not curve or int(call(curve.Identity))!=3002:return False
    params=call(curve.CircleParams)
    cp=call(edge.GetCurveParams3)
    if (not params or not cp or abs(2000*params[-1]-diameter)>EPS or
            dist([x*1000 for x in params[:3]],c)>EPS or
            abs(abs(call(cp.UMaxValue)-call(cp.UMinValue))-tau)>.00001):return False
    from turret_scan import face_bounds
    return sum(int(call(call(f.GetSurface).Identity))==4003 and
               dist([1000*v for v in face_bounds(f)],box)<.002
               for f in call(edge.GetTwoAdjacentFaces2) or () if f is not None)==1


def verify(views,rows,call):
    from turret_scan import _Objects,face_bounds
    for k in sorted({r['k'] for r in rows}):
        v=views[k]
        hidden=list(v.HiddenEdges or ())
        comps=call(v.GetVisibleComponents)
        require(comps and len(comps)==1,'螺纹端视的零件数量改变')
        visible=list(v.GetVisibleEntities2(comps[0],1) or ())
        present=_Objects()
        for e in visible:present.put(e,True)
        threads=[a for a in v.GetAnnotations or () if a.GetType==1]
        for row in (r for r in rows if r['k']==k):
            require(row['view']==v.GetName2 and len(hidden)==row['hidden_count'] and
                    call(v.GetHiddenEdgeCount)==len(hidden),'螺纹端视或隐藏边数改变')
            def matches(t,b,d):
                return _edge_matches(t,row[b],row[d],call,row['cone_box'])
            disks=[e for e in hidden if matches(e,'b','small')]
            require(len(disks)==1 and not present.find(disks[0]),'倒角小圆没有独立省去')
            cone,=[f for f in call(disks[0].GetTwoAdjacentFaces2) or ()
                   if f is not None and int(call(call(f.GetSurface).Identity))==4003]
            major=[e for e in call(cone.GetEdges) or () if matches(e,'a','major')]
            # Test the two edges of the same cone first. Fall back to geometry
            # only if SW handed the model and the drawing different proxies.
            require(len(major)==1 and (present.find(major[0]) or
                    sum(matches(e,'a','major') for e in visible)==1 and
                    not any(matches(e,'b','small') for e in visible)),
                    '外螺纹大径轮廓丢失或倒角圆重现')
            ann=[a for a in threads if a.GetName==row['name']]
            require(len(ann)==1,'原生装饰螺纹缺失或重名')
            show=visible_arc(ann[0],call)
            require(show and all(dist(show[x],row['arc'][x])<.003 for x in ('center','start','end'))
                    and abs(show['sweep']-row['arc']['sweep'])<.001,'外螺纹端视牙底弧变化')
            faces=ann[0].GetAttachedEntities3 or ()
            require(len(faces)==1 and hasattr(faces[0],'GetSurface') and
                    int(call(call(faces[0].GetSurface).Identity))==4002 and
                    dist([1000*v for v in face_bounds(faces[0])],row['owner_box'])<.002,
                    '外螺纹的原生附着面已改变')


def apply(doc,views,scan,data,api):
    """Called only on the current unsaved part drawing, before dimension creation."""
    if not any(f['code'][0]==4003 and not f['rev'] for f in scan.faces):return []
    from turret_scan import scan_views
    from turret_sw_centers import select_edges
    call=api['call']
    ff={f['j']:f for f in scan.faces}
    done=[]
    for k,v in views.items():
        if data.views[k].get('type') not in (4,7) or not call(v.GetCThreadCount):continue
        marks=list(v.GetAnnotations or ())
        threads=[a for a in marks if a.GetType==1 and a.GetName]
        names=Counter(a.GetName for a in threads)
        candidates=[]
        for ann in threads:
            if names[ann.GetName]!=1:continue
            attached=ann.GetAttachedEntities3 or ()
            if len(attached)!=1 or not hasattr(attached[0],'GetSurface'):continue
            owner=scan.matchf(attached[0])
            if owner not in ff or ff[owner]['rev'] or ff[owner]['code'][0]!=4002:continue
            arc=visible_arc(ann,call)
            if not arc:continue
            row=candidate(data.views[k],data.G[k],data.A[k],ff,owner,arc)
            if not row:continue
            if any(_edge_matches(e,row['b'],row['small'],call,row['cone_box'])
                   for a in marks if a.GetType!=1 for e in (a.GetAttachedEntities3 or ())
                   if e is not None and hasattr(e,'GetCurveParams3')):continue
            candidates.append(dict(row,k=k,name=ann.GetName,view=v.GetName2))
        edges=Counter(t['hide'] for t in candidates)
        jobs=[row for row in candidates if edges[row['hide']]==1]
        if not jobs:continue
        require(not doc.GetPathName and not doc.IsOpenedReadOnly,'只能整理本轮未保存的工程图')
        n=call(v.GetHiddenEdgeCount)
        targets=[data.E[k][t['hide']] for t in jobs]
        select_edges(doc,v,targets)
        try:call(doc.HideEdge)
        finally:doc.ClearSelection2(True)
        for t in jobs:t['hidden_count']=n+len(targets)
        # SW renumbers the remaining visible edges. Re-read this view only.
        fresh=scan_views({k:v},scan,call,api['vector'])
        for key in ('E','A','G','views'):
            getattr(data,key)[k]=getattr(fresh,key)[k]
        done.extend(jobs)
    if done:verify(views,done,call)
    return done
