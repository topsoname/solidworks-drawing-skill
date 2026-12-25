"""Check a fork and single eye along their nominated common pivot line.

Stations are signed model millimetres. The only displacements computed
are feasible intervals; nothing selects a fit or changes a mate.
"""
from math import hypot, isfinite
from projection_intervals import number
from plate_register import _frame, _id, EPS


def _pair(v):
    if not isinstance(v,(tuple,list)) or len(v)!=2:
        raise ValueError('须给出两侧的值')
    return [number(x) for x in v]


def _span(v):
    a,b=_pair(v)
    if a>=b:raise ValueError('区间须按销轴正向递增')
    return a,b


def _minima(item):
    m=_pair(item.get('side_min_mm',[0.,0.]))
    if min(m)<0:raise ValueError('两侧要求的最小净隙不可为负')
    return m


def evaluate(item,*,resolution=0.):
    if set(item)-{'id','kind','ears','eye','side_min_mm'}:
        raise ValueError('沿同一销轴给两耳区间和中间件区间')
    ears=item['ears']
    if not isinstance(ears,(list,tuple)) or len(ears)!=2:
        raise ValueError('需有两个耳孔')
    (_,l),(r,_)=sorted(_span(e) for e in ears)
    if r<=l:raise ValueError('两耳之间无有效开口')
    a,b=_span(item['eye'])
    m,n=_minima(item)
    dl=round(a-l,9)
    dr=round(r-b,9)
    lo=round(m-dl,9)
    hi=round(dr-n,9)
    if not all(map(isfinite,[dl,dr,lo,hi,r-l,b-a,hi-lo])):
        raise ValueError('无效的轴向尺寸')
    out=dict(issues=[],opening_mm=round(r-l,9),width_mm=round(b-a,9),
             gaps_mm=[dl,dr],total_gap_mm=round(dl+dr,9),side_min_mm=[m,n])
    if lo>hi+resolution:
        out['issues'].append('gap_insufficient' if b-a<=r-l+resolution else 'eye_too_wide')
        out['shortfall_mm']=round(lo-hi,9)
    elif lo>hi:
        out['issues'].append('near_limit')
    else:
        out['shift_limits_mm']=[lo,hi]
    for side,deficit in (('negative',lo),('positive',-hi)):
        if deficit>resolution:out['issues'].append('side_conflict:'+side)
        elif 0<deficit<=resolution:out['issues'].append('near_limit:'+side)
    return out


def _bores(faces,bores,frame,loc,n):
    """Accept only full through walls bounded by two actual flush faces."""
    from turret_mount_holes import _tube, _ends
    from section_scope import product, direction
    point,rotate=frame
    ff={f['j']:f for f in (faces.values() if isinstance(faces,dict) else faces)}
    if len(ff)!=len(faces):raise ValueError('实体面编号重复')
    out=[]
    for j,f in ff.items():
        if f['code'][0]!=4002 or not f['rev']:continue
        g=_tube(f)
        if abs(product(n,rotate(g['normal'])))<1-1.e-10:continue
        if hypot(*loc(point(f['props'][:3]))[:2])>EPS:continue
        ends=_ends(j,bores,ff)
        if not g['full'] or len(ends)!=2 or ends[0]==ends[1]:
            raise ValueError('销孔壁分段、相交或端面未核实')
        pts=sorted((loc(point(g['start'])),loc(point(g['stop']))),key=lambda p:p[2])
        if any(hypot(*p[:2])>EPS for p in pts):raise ValueError('孔轴线不符')
        planes=[]
        for i in ends:
            w=ff[i]
            if w['code'][0]!=4001:raise ValueError('非平端或有倒角，须按两侧实际面另算')
            normal=product(n,rotate(direction(w['props'])))
            if abs(normal)<1-1.e-10:raise ValueError('销孔端面倾斜')
            planes.append((normal,i))
        planes.sort()
        if not planes[0][0]<0<planes[1][0]:raise ValueError('核对通孔两端的材料侧')
        out.append(dict(wall=j,planes=[i for _,i in planes],span=[round(p[2],6) for p in pts],
                        diameter_mm=g['diameter']))
    return sorted(out,key=lambda x:x['span'])


def names(spec):
    if (not isinstance(spec,dict) or spec.get('kind')!='clevis' or
            set(spec)-{'id','kind','fork','eye','axis','origin','side_min_mm'}):
        raise ValueError('按装配体实例给叉件、单耳、实际销轴和轴上一点')
    _id(spec['id'])
    a,b=_id(spec['fork']),_id(spec['eye'])
    if a==b:raise ValueError('叉件和单耳必须是两个实例')
    return a,b


def read_joint(spec,models,frames=None):
    want=names(spec)
    loc,n=_frame(spec)
    if set(want)!=set(models):raise ValueError('须给两个对应模型')
    result=dict(id=spec['id'],kind='clevis',bores={},issues=[])
    for name,count in zip(want,(2,1)):
        model=models[name]
        frame=(lambda q:q,lambda q:q) if frames is None else frames[name]
        try:rows=_bores(model['faces'],model['bores'],frame,loc,n)
        except ValueError as e:
            result['issues'].append(name+':'+str(e))
            continue
        result['bores'][name]=rows
        if len(rows)!=count:result['issues'].append(name+':confirm_through_walls')
    minima=_minima(spec)
    if result['issues']:return result
    ears=[g['span'] for g in result['bores'][want[0]]]
    eye=result['bores'][want[1]][0]['span']
    result.update(evaluate(dict(ears=ears,eye=eye,side_min_mm=minima),resolution=EPS))
    return result


def occurrences(spec,components,call,vector):
    """Use resolved active occurrences without selecting or saving anything."""
    from plate_register import scan_occurrences
    from turret_scan import scan_model
    def scan(part):
        data=scan_model(part,call,vector)
        return dict(faces=data.faces,bores=data.bores)
    return read_joint(spec,*scan_occurrences(components,call,scan))


def inspect_solids(spec,solids):
    from step_preflight import solid_geometry
    from axial_verify import _common
    a,b=names(spec)
    if set(solids)!={a,b}:raise ValueError('须给两个对应实体')
    models={k:solid_geometry(*s) for k,s in solids.items()}
    out=read_joint(spec,models)
    v=_common(solids[a][0],solids[b][0])
    out['common_mm3']=round(v,9)
    if v>1.e-8:out['issues'].append('material_interference')
    return out
