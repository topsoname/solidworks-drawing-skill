"""Resolve a dimension that SW reassigned to a native centre mark.

Record a per-endpoint association. A global flag on the annotation does not
prove both ends. Reject any line drawn in the view sketch, duplicate live
marks, projected coincidences and wrong projection depths. Partial rims
are eligible only for arc dimensions with separate proof of the trim.
"""
from math import dist, tau
from turret_sw_centers import project


def support(rows,sketch,owner):
    dims=[r for r in rows if r.get('center_reference') and
          r.get('dimension',{}).get('type') in (2,11,12) and len(r.get('targets',()))==2 and
          any(t[:3]==['sketch',0,False] for t in r['targets'])]
    if not dims:return
    m=list(owner.ModelToViewTransform.ArrayData)
    meta=dict(mat=m,angle=owner.Angle,loc=[1000*x for x in owner.Position[:2]])
    def physical(q):
        return [1000*m[j+9]+m[12]*sum(a*b for a,b in zip(q,m[j:9:3])) for j in range(3)]
    live=[]
    for r in rows:
        if r.get('kind')!=13 or r.get('visible',1)==0:continue
        mark=r.get('native_center',{})
        rims=[z for z in r['targets'] if z[0]=='edge' and z[1][0]=='circle']
        projected=[(physical(t[1][1]),t) for t in rims]
        for p in mark.get('positions',()):
            if len(p)!=3:continue
            # Position is in the native view sketch frame in mm. Depth is
            # unscaled, whereas ModelToViewTransform scales all coordinates.
            u,v=project(meta,p)
            hits=[curve for q,curve in projected if dist(q[:2],(u,v))<.002
                  and abs(q[2]-p[2]*m[12])<.002]
            live.append((p,hits[0] if len(hits)==1 else None))
    for r in dims:
        out=[]
        arcs=[]
        for i,t in enumerate(r['targets']):
            if len(t)<5 or t[:3]!=['sketch',0,False] or t in sketch or dist(t[3],t[4])<.0001:continue
            mode=r['dimension'].get('axis')
            if mode not in ('h','v') or len(t[3])!=3 or len(t[4])!=3:continue
            a,b=project(meta,t[3]),project(meta,t[4])
            direction='hv'.index(mode)
            if (abs(a[direction]-b[direction])>.001 or abs(a[1-direction]-b[1-direction])<.02 or
                    abs(t[3][2]-t[4][2])>.0001):continue
            mid=[.5*(a+b) for a,b in zip(t[3],t[4])]
            hits=[g for p,g in live if len(mid)==3 and dist(p,mid)<.0001]
            if len(hits)==1 and hits[0] is not None:
                target=hits[0]
                curve=target[1]
                if abs(curve[4]-tau)<.00001:
                    out.append([i,curve])
                elif len(curve)==7 and 0.<curve[4]<=tau/2+.00001:
                    arcs.append([i,target])
        if out:r['center_support']=out
        if arcs:r['arc_support']=arcs
