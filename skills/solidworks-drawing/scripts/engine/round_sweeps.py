"""Recover selected circular projection families from registered linework.

An end elevation gives a possible axis. The actual longitudinal strokes
determine *where* a step starts or stops. Intersecting circular views can
also be produced by unrelated shapes. Test the visible and hidden ink in
every supplied view before offering a candidate. Never infer machining
instructions, a thread, or an attachment from the result.
"""
from itertools import combinations, permutations
from math import dist, pi, tau

from projection_frame import AXES, _basis
from projection_intervals import number
from view_corrections import _decode, review
from view_envelope import _single


def _read(v,point,index):
    for sign,t in zip(AXES[v],point):
        if abs(sign)==index:return t if sign>0 else -t
    raise ValueError('该坐标没有投影')


def _tube(origin,axis,a,b,r):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
    pos=list(origin)
    pos[axis-1]=a
    normal=gp_Ax2(gp_Pnt(*pos),gp_Dir(*_basis(axis)))
    return BRepPrimAPI_MakeCylinder(normal,r,b-a).Shape()


def _boolean(name,a,b):
    from OCP import BRepAlgoAPI
    op=getattr(BRepAlgoAPI,'BRepAlgoAPI_'+name)(a,b)
    if not op.IsDone():raise ValueError('旋转实体交并未完成')
    # Unifying tangent apex seams can collapse one elliptical edge.
    # The raw common is the original trimmed cylinder, already closed.
    if name=='Common':return _single(op.Shape())
    raw=op.Shape()
    op.SimplifyResult()
    try:return _single(op.Shape())
    except ValueError:return _single(raw)


def _sections(view,lines,axis,origin,eps):
    radial=next(i for i in range(1,4) if i!=axis and i!=abs(AXES[view][2]))
    def point(p):
        return _read(view,p,axis),_read(view,p,radial)-origin[radial-1]
    edges=[sorted([point(t['a']),point(t['b'])])for t in lines]
    coords=sorted(set(x for pair in edges for x,r in pair))
    if len(coords)>33 or any(b-a<=2*eps for a,b in zip(coords,coords[1:])):return
    for a,b in zip(coords,coords[1:]):
        rim=[]
        for (x,p),(y,q) in edges:
            if x>a or y<b:continue
            r=p+(q-p)*(a-x)/(y-x)
            s=p+(q-p)*(b-x)/(y-x)
            if (r+s)/2>eps:rim.append((r,s))
        if not rim or len(rim)>2 or min(map(min,rim))<-eps:raise ValueError("半径列不完整")
        rim.sort(key=sum,reverse=True)
        if len(rim)==1:rim.append((0.,0.))
        if any(x<y-eps for x,y in zip(*rim)):raise ValueError("内外轮廓相交")
        outer,opening=[[0. if abs(t)<eps else t for t in row] for row in rim]
        yield dict(span=[a,b],outside=outer,inside=opening)


def _spin(axis,center,parts):
    """Revolve one section. No seams across a continuous taper at a bore step."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
    from OCP.gp import gp_Ax1,gp_Pnt,gp_Dir
    path=[]
    rim=[]
    core=[]
    def push(chain,pt):
        if chain and dist(chain[-1],pt)<1.e-10:return
        if len(chain)>=2:
            (x,y),(z,w)=chain[-2:]
            a,b=pt
            dx,dy=z-x,w-y
            u,v=a-z,b-w
            if (abs(dx*v-dy*u)<=1.e-10*(abs(dx)+abs(u)) and dx*u+dy*v>0):
                chain.pop()
        chain.append(pt)
    for row in parts:
        for p in zip(row['span'],row['outside']):push(rim,p)
        for p in zip(row['span'],row['inside']):push(core,p)
    for pt in rim+core[::-1]:push(path,pt)
    if dist(path[0],path[-1])<1.e-10:path.pop()
    w=BRepBuilderAPI_MakePolygon()
    for x,r in path:
        pos=list(center)
        pos[axis-1]=x
        pos[axis%3]+=r
        w.Add(gp_Pnt(*pos))
    w.Close()
    line=gp_Ax1(gp_Pnt(*center),gp_Dir(*_basis(axis)))
    face=BRepBuilderAPI_MakeFace(w.Wire()).Face()
    return _single(BRepPrimAPI_MakeRevol(face,line).Shape())


def _turn(face,profile,rows,eps):
    end=rows[face]
    if (not end or any('radius' not in t or t['sweep_rad']<tau-1.e-8
                        or dist(t['center'],end[0]['center'])>eps for t in end)
            or not any(t['visible'] for t in end)
            or any('a' not in t for t in rows[profile])):return
    axis=abs(AXES[face][2])
    if axis==abs(AXES[profile][2]):return
    c=[_read(face,end[0]['center'],i) if i!=axis else 0. for i in range(1,4)]
    parts=list(_sections(profile,rows[profile],axis,c,eps))
    if not parts:return
    for p,q in zip(parts,parts[1:]):
        if min(p['outside'][1],q['outside'][0])-max(p['inside'][1],q['inside'][0])<=eps:
            return
    model=_spin(axis,c,parts)
    volume=0.
    for section in parts:
        a,b=section['span']
        outer,hole=section['outside'],section['inside']
        def capacity(r,s):return pi*(b-a)*(r*r+r*s+s*s)/3
        volume+=capacity(*outer)-capacity(*hole)
    from study_union import volume as mass
    if abs(volume-mass(model))>max(1.e-6,volume*1.e-6):return
    return model,dict(type='turned',profile=profile,end=face,axis='XYZ'[axis-1],
                      axis_point=c,stations=parts)


def _enclosures(v,w,rows,eps):
    # v and w each reveal the true radius along their shared direction.
    i,j=abs(AXES[w][2]),abs(AXES[v][2])
    if i==j:return
    k=6-i-j
    left,right=([t for t in rows[name] if 'radius' in t] for name in (v,w))
    if (len(left)!=len(right) or len(left) not in (1,2) or
            any(not t['visible'] or t['sweep_rad']<tau-1.e-8 or
                abs(t['radius']-left[0]['radius'])>eps for t in left+right)):return
    r=left[0]['radius']
    common=[_read(name,t['center'],k) for name,items in ((v,left),(w,right)) for t in items]
    if max(common)-min(common)>eps:return
    center=[0.]*3
    center[k-1]=sum(common)/len(common)
    for name,items,axis in ((v,left,i),(w,right,j)):
        coords=[_read(name,t['center'],axis) for t in items]
        center[axis-1]=sum(coords)/len(coords)
        if len(items)==2 and abs(abs(coords[1]-coords[0])-2*r)>eps:return
    return center,r,i,j,k,len(left)


def _trimmed(c,r,i,j,k,side):
    # Sweep about j, with its ends cut by 45 degree planes through
    # stations of the other profile. The apex lies on the outer rim.
    from view_envelope import _extrude
    origin=c[:]
    origin[i-1]+=side*r
    add=2*r+1.
    blank=_tube(origin,j,c[j-1]-add,c[j-1]+add,r)
    v=next(name for name,s in AXES.items() if s[2]==k)
    def point(x,y):
        p=c[:]
        p[i-1]+=x
        p[j-1]+=y
        return tuple(p[abs(m)-1]*(1 if m>0 else -1)for m in AXES[v][:2])
    loop=[point(2*r*side,0),point(0,-2*r),point(0,2*r)]
    tool=_extrude(v,loop,[(t-add,t+add)for t in c])
    return _boolean('Common',blank,tool)


def _mitres(c,r,i,j,k):
    """Keep one validated Boolean, rotate it into the four orientations.

    In a transverse slice with half chord t, each swept wedge contributes
    area 4rt. Their common triangle has area 2t². The volume follows by
    integrating across the common diameter.
    """
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf,gp_Pnt
    from study_union import volume
    base=[0.,0.,0.]
    # Form the dimensionless solid first. At some radii a tangent
    # boolean can return just one operand, still marked as valid.
    first=_trimmed(base,1.,1,3,2,-1)
    second=_trimmed(base,1.,3,1,2,1)
    unit=_boolean('Fuse',first,second)
    ratio=4*pi-8/3
    if abs(volume(unit)-ratio)>1.e-6*ratio:return
    size=gp_Trsf()
    size.SetScale(gp_Pnt(),r)
    joined=_single(BRepBuilderAPI_Transform(unit,size,True).Shape())
    if abs(volume(joined)/r**3-ratio)>1.e-6*ratio:return
    parity=1 if (i,k,j) in ((1,2,3),(2,3,1),(3,1,2)) else -1
    for a in (-1,1):
        for b in (-1,1):
            axes=[list(_basis(n))for n in (-a*i,-parity*a*b*k,b*j)]
            transform=gp_Trsf()
            transform.SetValues(*(v for row in zip(*axes,c) for v in row))
            body=BRepBuilderAPI_Transform(joined,transform,True).Shape()
            yield body,dict(type='mitres',center=c,radius=r,spans=['XYZ'[i-1],'XYZ'[j-1]],
                            offsets=[a*r,b*r])


def _models(rows,eps):
    for v,w in permutations(rows,2):
        try:entry=_turn(v,w,rows,eps)
        except (RuntimeError,ValueError,OverflowError):continue
        if entry:
            yield entry
            # Other registered longitudinal views are checked afterwards.
            break
    for v,w in combinations(rows,2):
        data=_enclosures(v,w,rows,eps)
        if not data:continue
        c,r,i,j,k,total=data
        if total==1:
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
            from OCP.gp import gp_Pnt
            yield BRepPrimAPI_MakeSphere(gp_Pnt(*c),r).Shape(),dict(type='sphere',center=c,radius=r)
            def tube(axis):
                x=c[axis-1]
                return _tube(c,axis,x-2*r,x+2*r,r)
            try:
                yield _boolean('Common',tube(i),tube(j)),dict(type='common',center=c,radius=r)
            except (ValueError,RuntimeError):pass
        else:
            try:yield from _mitres(c,r,i,j,k)
            except (ValueError,RuntimeError,OverflowError):continue
        break


def recover(job):
    from step_sight import _encode_edges,_project
    from study_union import volume
    given=job['given']
    eps=number(job.get('epsilon',.001))
    if not 2<=len(given)<=3 or set(given)-AXES.keys() or eps<1.e-6:
        raise ValueError('给出已配准的两到三幅基本视图')
    if job.get('cross_sections'):raise ValueError('含圆弧的投影须另核截面')
    if any(not isinstance(q,dict) or set(q)!={'visible','hidden'} for q in given.values()):
        raise ValueError('回转轮廓试解须明确实线和虚线。没有虚线时填写空数组')
    rows={v:_decode(q,eps) for v,q in given.items()}
    if any(not 1<=len(edges)<=100 for edges in rows.values()):
        raise ValueError('单幅投影应有一至一百段图线')
    answers=[]
    for shape,form in _models(rows,eps):
        try:
            shape=_single(shape)
            body=_encode_edges(shape)
            checks={}
            for v,q in given.items():
                ink,other=_project(body,v,prepared=True)
                result=review(ink,q,epsilon=eps,other=other)
                if result['status']!='agrees':break
                checks[v]=result
            if len(checks)!=len(rows):continue
            answers.append(dict(shape=shape,body=body,round_form=form,volume_mm3=volume(shape),
                                discrepancy_mm=0.,checks=checks))
        except (RuntimeError,ValueError,OverflowError):continue
    state=('ambiguous' if len(answers)>1 else 'consistent_envelope' if answers else 'review')
    meta=dict(scope='circular_profiles',complete=False,state=state,hidden_omitted=[])
    if not answers:meta['reason']='尚未找到同时吻合全部实虚线的回转或斜切实体'
    return meta,answers
