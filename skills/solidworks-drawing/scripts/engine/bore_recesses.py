"""Identify closed, straight-sided internal annular recesses in a solid.

Both shoulders must be real annuli, each bounded by a complete circle
of the recess and a smaller coaxial internal cylinder or cone. The
classification is geometric. It cannot prescribe threading or sealing.
"""
from math import dist,isfinite,pi,tau
from solid_bores import _area_is,_disk_envelope
from turret_mount_holes import _tube,_ends,_on_plane,_coaxial

EPS=.0015


def _candidate(i,ff,bores):
    f=ff[i]
    if f['code'][0]!=4002 or not f.get('rev') or not f.get('props') or f['props'][6]<=0:
        return
    ids=_ends(i,bores,ff)
    if len(set(ids))!=2 or any(ff[p]['code'][0]!=4001 for p in ids):return
    t=_tube(f)
    if not t['full']:return
    n=t['normal']
    r=f['props'][6]
    sides=[]
    for loc,sign in (('stop',1),('start',-1)):
        c=t[loc]
        planes=[j for j in ids if _on_plane(ff[j],c,n,sign) and
                _disk_envelope(ff[j],c,n,r) and 0<ff[j]['code'][1]<pi*r*r-.0015]
        if len(planes)!=1:return
        sides.append((planes[0],c))
    if sides[0][0]!=sides[1][0]:return t,sides


def _verify(i,ff,candidate,pairs):
    tube,ends=candidate
    dia=tube['diameter']
    n=tube['normal']
    sides=[]
    if len(pairs)!=2:return
    for (plane,c),rings in zip(ends,pairs):
        if not rings or len(rings)!=2:return
        if any(t['plane']!=plane or t['wall'] not in ff or
               not dist(c,t['center'])<=EPS or not isfinite(t['diameter']) for t in rings):return
        small,large=sorted(rings,key=lambda x:x['diameter'])
        j=small['wall']
        d=small['diameter']
        if (large['wall']!=i or abs(large['diameter']-dia)>EPS or j==i or
                not 0<d<dia-EPS or not _area_is(ff[plane],pi/4*(dia*dia-d*d))):return
        f=ff[j]
        if (f['code'][0] not in (4002,4003) or not f.get('rev') or
                not _coaxial(f,c,n)):return
        if f['code'][0]==4002 and abs(2*f['props'][6]-d)>EPS:return
        sides.append(dict(shoulder=plane,center=c,neighbor=j,opening_diameter=d,
                          radial_step_mm=round((dia-d)/2.,6)))
    if sides[0]['neighbor']==sides[1]['neighbor']:return
    # Canonical presentation, never imply which side is the operation start.
    if n[max(range(3),key=lambda k:abs(n[k]))]<0:
        n=[-x for x in n]
        sides.reverse()
    return dict(wall=i,axis=n,diameter=dia,width_mm=tube['length'],sides=sides)


def collect(faces,bores,read):
    """Read only the two likely shoulders, on the same scan as the hole walls."""
    ff={f['j']:f for f in faces}
    cache={}
    for key in bores:
        i=int(key)
        if i not in ff:continue
        ff[i].pop('recess_rims',None)
        candidate=_candidate(i,ff,bores)
        if not candidate:continue
        for j,_ in candidate[1]:
            if j not in cache:cache[j]=read(j)
        pairs=[cache[j] for j,_ in candidate[1]]
        if _verify(i,ff,candidate,pairs):
            ff[i]['recess_rims']=pairs


def native_rings(j,entity,adj,call,get,vector):
    edges=get(entity,'GetEdges',call)
    if not edges or len(edges)!=2:return
    rows=[]
    for edge in edges:
        pair=adj(edge)
        if len(pair)!=2 or pair.count(j)!=1:return
        neighbor=next(i for i in pair if i!=j)
        if neighbor<0:return
        curve=get(edge,'GetCurve',call)
        p=get(curve,'CircleParams',call)
        cp=get(edge,'GetCurveParams3',call) if p else None
        if not cp or not p or len(p)!=7:return
        lo,hi=get(cp,'UMinValue',call),get(cp,'UMaxValue',call)
        if lo is None or hi is None or not abs(abs(hi-lo)-tau)<.00003:return
        rows.append(dict(plane=j,wall=neighbor,center=vector(p[:3]),
                         diameter=round(p[6]*2000.,6)))
    return rows


def step_rings(j,edges):
    if not edges or len(edges)!=2:return
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    rows=[]
    for pair,e in edges:
        if len(pair)!=2 or pair.count(j)!=1:return
        curve=BRepAdaptor_Curve(e)
        if (curve.GetType()!=GeomAbs_Circle or
                abs(curve.LastParameter()-curve.FirstParameter()-tau)>1.e-7):return
        ring=curve.Circle()
        rows.append(dict(plane=j,wall=next(i for i in pair if i!=j),
                         center=list(ring.Location().Coord()),diameter=ring.Radius()*2.))
    return rows


def recognize(ff,bores):
    result=[]
    for i,f in ff.items():
        if 'recess_rims' not in f:continue
        evidence=_candidate(i,ff,bores)
        if not evidence:continue
        row=_verify(i,ff,evidence,f['recess_rims'])
        if row:result.append(row)
    return result


def nested(stages):
    """An internal enlargement cannot be cut as a straight entry counterbore."""
    return [b['face'] for a,b,c in zip(stages,stages[1:],stages[2:])
            if b['diameter']>max(a['diameter'],c['diameter'])+EPS]


def suggestions(rows,keys):
    for row in rows:
        yield dict(wall=keys[row['wall']],diameter=row['diameter'],
                   width_mm=row['width_mm'],axis=row['axis'],
                   sides=[dict(t,shoulder=keys[t['shoulder']],neighbor=keys[t['neighbor']])
                          for t in row['sides']])
