"""Read-only check of independent fixed/rotating STEP pairs.

The full angular range is tested by discharging intervals with a bound on
rigid point displacement. A nearby sample alone never clears its neighbors.
Clearance is nominal, using the kernel's distances and geometric tolerance.
"""
from itertools import product
from math import cos, pi, hypot, radians, sin
from projection_intervals import number


def _vec(p):
    if not isinstance(p,(list,tuple)) or len(p)!=3:raise ValueError('给出三维点或方向')
    return tuple(map(number,p))


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _box(s,origin,axis):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    bounds=Bnd_Box()
    BRepBndLib.AddOptimal_s(s,bounds,False,True)
    a=bounds.CornerMin().Coord()
    b=bounds.CornerMax().Coord()
    radial=[]
    depth=[]
    for p in product(*zip(a,b)):
        v=[x-y for x,y in zip(p,origin)]
        h=_dot(v,axis)
        radial.append(hypot(*(x-h*y for x,y in zip(v,axis))))
        depth.append(h)
    return min(depth),max(depth),max(radial)


def _place(body,axis,offset,angle):
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    if not offset and not angle:return body
    tr=gp_Trsf()
    if angle:tr.SetRotation(axis,radians(angle))
    if offset:
        along=gp_Vec(axis.Direction())
        tr.SetTranslationPart(gp_Vec(tr.TranslationPart())+along*offset)
    return BRepBuilderAPI_Transform(body,tr,False).Shape()


def _cover(s,axis):
    """Circumscribed disks enclosing every cross-section of a solid.

    Bounds on face supports in four frames provide 16 directions. At every
    axial station an outermost point belongs to a face; its radius cannot
    exceed the support along the nearest direction divided by cos(pi/16).
    """
    from OCP.gp import gp_Trsf,gp_Ax3,gp_Ax1,gp_Pnt,gp_Dir
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopAbs import TopAbs_FACE
    from step_preflight import index
    basis=gp_Trsf()
    basis.SetTransformation(gp_Ax3(axis.Location(),axis.Direction()))
    aligned=BRepBuilderAPI_Transform(s,basis,False).Shape()
    local=gp_Ax1(gp_Pnt(0,0,0),gp_Dir(0,0,1))
    faces=index(aligned,TopAbs_FACE)
    bands=[]
    for i in range(1,faces.Extent()+1):
        face=faces.FindKey(i)
        bound=0.
        for j in range(4):
            box=Bnd_Box()
            BRepBndLib.AddOptimal_s(_place(face,local,0,j*22.5),box,False,True)
            x,y,z=box.CornerMin().Coord()
            u,v,w=box.CornerMax().Coord()
            if not j:low,high=z,w
            bound=max(bound,abs(x),abs(y),abs(u),abs(v))
        bands.append((low,high,bound/cos(pi/16)))
    marks=sorted({x for row in bands for x in row[:2]})
    cover=[]
    for a,b in zip(marks,marks[1:]):
        r=max((r for lo,hi,r in bands if lo<b and hi>a),default=0.)
        if r==0:continue
        if cover and (b-a<.001 or cover[-1][1]-cover[-1][0]<.001 or abs(r-cover[-1][2])<.01):
            lo,hi,prev=cover.pop()
            cover.append((lo,b,max(r,prev)))
        else:cover.append((a,b,r))
    return cover


def _separated(cover,axis,shift,fixed,guard):
    from OCP.gp import gp_Ax2,gp_Vec
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    probe=BRepExtrema_DistShapeShape()
    probe.LoadS2(fixed)
    low=float('inf')
    for a,b,r in cover:
        start=axis.Location().Translated(gp_Vec(axis.Direction())*(a+shift))
        support=gp_Ax2(start,axis.Direction())
        if b-a<1.e-7 or r<1.e-7:return None
        tool=BRepPrimAPI_MakeCylinder(support,r,b-a).Shape()
        probe.LoadS1(tool)
        probe.Perform()
        if not probe.IsDone() or not probe.NbSolution():return None
        value=number(probe.Value())
        if value<=guard:return None
        low=min(low,value)
    return low if cover else None


def _common(m,f):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepCheck import BRepCheck_Analyzer
    op=BRepAlgoAPI_Common(m,f)
    if not op.IsDone():return None
    shared=op.Shape()
    if shared.IsNull() or not BRepCheck_Analyzer(shared).IsValid():return None
    prop=GProp_GProps()
    BRepGProp.VolumeProperties_s(shared,prop)
    return number(prop.Mass())


def _pair(spin,static,sweep,radius,clearance,count,tol):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    probe=BRepExtrema_DistShapeShape()
    probe.SetDeflection(min(1.e-7,tol/10))
    probe.LoadS2(static)
    rec=dict(status='review',samples=0)
    lower=[]
    # Near contact that cannot be confirmed as penetration stays unresolved.
    # Continue searching the other intervals for a definite clash.
    pending=[]
    def measure(t):
        body=spin(t)
        probe.LoadS1(body)
        probe.Perform()
        rec['samples']+=1
        if not probe.IsDone() or not probe.NbSolution():
            pending.append((t,'distance_failed'))
            return None
        gap=number(probe.Value())
        if gap<rec.get('sample_gap_mm',float('inf')):
            rec.update(sample_gap_mm=gap,sample_deg=t)
        if gap<=tol:
            vol=_common(body,static)
            if vol is not None and vol>1.e-8:
                rec.update(status='interference',at_deg=t,common_mm3=vol)
                return None
            pending.append((t,'touch_or_uncertain'))
            return None
        if gap<clearance-tol:
            rec.update(status='gap_short',at_deg=t)
            return None
        return gap
    a,b=sweep
    for t in ([a] if b-a==360 else [a,b]):
        measure(t)
        if rec['status']!='review':return rec
    ranges=[(a,b)]
    while ranges and rec['samples']<count:
        lo,hi=ranges.pop()
        mid=(lo+hi)/2
        value=measure(mid)
        if rec['status']!='review':return rec
        if value is None:continue
        # For all points in the solid the arc from mid to either end has
        # chord <= 2 R sin(width/4). Distance to a fixed set is 1-Lipschitz.
        margin=value-2*radius*sin(radians((hi-lo)/4))-tol
        if margin>clearance:
            lower.append(margin)
        elif hi-lo<1.e-7:pending.append((mid,'gap_near_limit'))
        else:ranges.extend([(mid,hi),(lo,mid)])
    if pending or ranges:
        rec['unresolved']=len(pending)+len(ranges)
        rec['first_open']=list(pending[0]) if pending else [list(ranges[-1]),'budget']
    else:rec.update(status='clear',lower_bound_mm=min(lower))
    return rec


def _names(rows):
    if not isinstance(rows,list) or not rows or not all(
            isinstance(x,str) and x and x==x.strip() for x in rows) or len(set(rows))!=len(rows):
        raise ValueError('指定各装配实例的不同名称')
    return set(rows)


def inspect_solids(spec,models):
    """Supplied rigid group and obstacles are in a common assembly frame."""
    from OCP.gp import gp_Ax1,gp_Dir,gp_Pnt
    expected={'id','kind','origin','axis','rotating','fixed'}
    optional={'travel_deg','min_gap_mm','max_samples','axial_trials_mm'}
    if (not isinstance(spec,dict) or not expected<=set(spec)<=expected|optional or
            spec['kind']!='rotary_clearance' or not isinstance(spec['id'],str) or not spec['id'].strip()):
        raise ValueError('请给出转轴、随动组和静止组')
    driven,fixed=map(_names,(spec['rotating'],spec['fixed']))
    if driven&fixed or driven|fixed!=set(models):
        raise ValueError('固定件、旋转件须分开列全')
    v=_vec(spec['axis'])
    if hypot(*v)<1.e-12:raise ValueError('转轴方向无效')
    direction=gp_Dir(*v)
    origin=_vec(spec['origin'])
    axis=gp_Ax1(gp_Pnt(*origin),direction)
    span=spec.get('travel_deg',[0,360])
    if not isinstance(span,list) or len(span)!=2:raise ValueError('沿右手方向给定起止角')
    a,b=map(number,span)
    if not 0<b-a<=360 or max(abs(a),abs(b))>1.e6:raise ValueError('角区间须大于零且不超过一周')
    gap=number(spec.get('min_gap_mm',0))
    budget=spec.get('max_samples',256)
    if gap<0 or type(budget)!=int or not 3<=budget<=8192:
        raise ValueError('最小净距或计算上限无效')
    trials=spec.get('axial_trials_mm',{'as_placed':{}})
    if not isinstance(trials,dict) or not trials:raise ValueError('列出候选位置')
    _names(list(trials))
    for row in trials.values():
        if not isinstance(row,dict) or set(row)-models.keys():raise ValueError('沿轴偏移量须对应所列实例')
        for x in row.values():number(x)
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.ShapeAnalysis import ShapeAnalysis_ShapeTolerance
    for s in models.values():
        if s.ShapeType()!=TopAbs_SOLID or not BRepCheck_Analyzer(s).IsValid():
            raise ValueError('每个实例限一个有效实体')
    tolerance=ShapeAnalysis_ShapeTolerance()
    tol=max(1.e-6,2*max(number(tolerance.Tolerance(s,1)) for s in models.values()))
    bounds={k:_box(m,origin,direction.Coord()) for k,m in models.items()}
    result=dict(id=spec['id'],kind=spec['kind'],travel_deg=[a,b],trials={},issues=[],
                min_gap_mm=gap,guard_mm=tol,clear_trials=[])
    cache={}
    covers={}
    for name,delta in trials.items():
        rows=[]
        for m,f in product(spec['rotating'],spec['fixed']):
            # Subtract a common axial translation so identical relative
            # positions are checked only once across alternative stacks.
            shift=delta.get(m,0.)-delta.get(f,0.)
            u,v,r=bounds[m]
            h,k,_=bounds[f]
            axial=max(h-v-shift,u+shift-k)
            key=m,f,shift
            if key not in cache:
                if axial>gap+tol:
                    row=dict(status='clear',lower_bound_mm=axial-tol,samples=0)
                else:
                    if m not in covers:covers[m]=_cover(models[m],axis)
                    bound=_separated(covers[m],axis,shift,models[f],gap+tol)
                    if bound is not None:
                        row=dict(status='clear',lower_bound_mm=bound-tol,samples=0,envelope=True)
                    else:
                        spin=lambda t:_place(models[m],axis,shift,t)
                        row=_pair(spin,models[f],(a,b),r,gap,budget,tol)
                cache[key]=row
            rows.append(dict(cache[key],rotating=m,fixed=f))
        flags={x['status'] for x in rows}
        state=('reject' if flags&{'gap_short','interference'} else
               'review' if 'review' in flags else 'clear')
        result['trials'][name]=dict(status=state,pairs=rows)
        if state=='clear':result['clear_trials'].append(name)
        elif state=='review':result['issues'].append('sweep_unresolved:'+name)
    if not result['clear_trials']:result['issues'].append('no_clear_sweep')
    elif len(result['clear_trials'])>1:result['issues'].append('sweep_placement_open')
    return result
