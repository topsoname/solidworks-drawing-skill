"""Check a fixture's infinitesimal positioning constraints in the order supplied.

Points and directions belong to the same part frame. A row means a maintained
normal contact, not a unilateral clamp or a friction cone. This does not prove
force closure, material compliance or datum conformity.
"""
from math import dist,hypot
from axial_stack import _name
from section_scope import direction,product,vector

EPS=1.e-10
WEAK=1.e-6


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def sub(a,b,k=1.):
    return tuple(x-k*y for x,y in zip(a,b))


def _scale(a,k):
    return tuple(x*k for x in a)


def _perp_pair(axis):
    i=min(range(3),key=lambda i:abs(axis[i]))
    u=direction(cross(axis,[float(i==j) for j in range(3)]))
    return (u,cross(axis,u))


def _points(group,role):
    """Return one row per effective constraint. No contact from clamp pressure."""
    if 'rotation' in group:
        if role!='required' or set(group)!={'id','rotation'}:
            raise ValueError('单独的转角要求只用于工序检验')
        return [(None,direction(group['rotation']))]
    keys={'id','points','axis','normal'}
    if role!='required':keys.add('role')
    if set(group)-keys:raise ValueError('检查约束的点、定位方向或轴线')
    points=group.get('points')
    if not isinstance(points,list) or not points:raise ValueError('给出真实接触点或待核实的工序基准点')
    p=list(map(vector,points))
    if role=='floating' and ('axis' in group or len(p)!=1):
        raise ValueError('浮动支承按已确认的等效单点处理，不能把两触点都算作固定约束')
    if 'axis' in group:
        axis=direction(group['axis'])
        if len(p)>2 or len(p)==2 and (dist(*p)<1.e-6 or hypot(*cross(sub(*p),axis))>1.e-6):
            raise ValueError('短销给轴上一点，长配合给轴上两个不同的接触站位')
        normals=_perp_pair(axis)
        if 'normal' in group:
            n=direction(group['normal'])
            if abs(product(n,axis))>1.e-8:raise ValueError('削边销只取实际约束方向，须与轴向垂直')
            normals=(n,)
    elif 'normal' in group:
        normals=(direction(group['normal']),)
    else:raise ValueError('给出接触法向或已确定的定心轴')
    return [(q,n) for q in p for n in normals]


def _groups(data,required):
    if not isinstance(data,list) or not data:raise ValueError('按装夹次序给定定位元件或明确工序要求')
    seen=set()
    for group in data:
        if not isinstance(group,dict):raise ValueError('各要素分开登记')
        key=_name(group['id'])
        if key in seen:raise ValueError('定位元件和工序要求在各自组内不得重名')
        seen.add(key)
        role='required' if required else group.get('role','locator')
        if not required and role not in ('locator','floating','clamp','auxiliary','inactive','unknown'):
            raise ValueError('明确支承作用。夹紧、辅助、未接触的面不参与定位')
        skip=role in ('clamp','auxiliary','inactive','unknown')
        contacts=[] if skip and not set(group)-{'id','role'} else _points(group,role)
        yield key,role,contacts,skip


def _reference(raw):
    pts=[p for _,_,rows,skip in raw if not skip for p,n in rows]
    if not pts:return (0.,0.,0.),1.
    origin=tuple((min(values)+max(values))/2 for values in zip(*pts))
    length=max(dist(p,origin) for p in pts)
    return vector(origin),length if length>1.e-8 else 1.


def _row(point,normal,origin,scale):
    if point is None:return (0.,0.,0.)+normal
    r=_scale(sub(point,origin),1/scale)
    # n . (u + omega x r) = n . u + (r x n) . omega.
    row=normal+cross(r,normal)
    return _scale(row,1./hypot(*row))


def _reject(row,basis):
    v=row
    for _ in range(2):
        for g in basis:v=sub(v,g,product(v,g))
    return v


def _stage(rows,basis):
    """Rank gain with local pivoting, preserving the user's stage order."""
    active=list(enumerate(rows))
    weak=False
    while active:
        candidates=[]
        for i,row in active:
            v=_reject(row,basis)
            candidates.append((hypot(*v),i,v))
        length,key,found=max(candidates)
        if length<EPS:break
        if length<WEAK:weak=True
        basis.append(_scale(found,1/length))
        active=[(i,row) for i,row in active if i!=key]
    return [i for i,r in active],weak


def _witness(v,scale):
    # Direction only. A unit change of these coordinates is not a proposed motion.
    v=_scale(v,1/hypot(*v))
    return dict(translation=v[:3],rotation_per_mm=_scale(v[3:],1/scale))


def _free_basis(fixed,scale):
    basis=list(fixed)
    _stage([tuple(float(i==j) for j in range(6)) for i in range(6)],basis)
    return [_witness(row,scale) for row in basis[len(fixed):]]


def evaluate(item):
    """Only test the required motions. Redundancy is an independent question."""
    if set(item)-{'id','kind','locators','mode','required'}:
        raise ValueError('按装夹次序给定位点，单独给定工序所需控制的方向')
    mode=item.get('mode','fixture')
    if mode not in ('fixture','datums'):raise ValueError('请选择检具或按先后顺序建立的基准')
    raw=list(_groups(item['locators'],False))
    origin,scale=_reference(raw)
    def row(q):return _row(*q,origin,scale)
    basis,stages,issues=[],[],[]
    ambiguous=weak=False
    for key,role,contacts,skip in raw:
        rank=len(basis)
        dependent=[]
        if role=='unknown':
            ambiguous=True
            issues.append('locator_role_unknown:'+key)
        if not skip:
            dependent,uncertain=_stage([row(q) for q in contacts],basis)
            if uncertain:
                weak=True
                issues.append('near_dependent:'+key)
            if dependent and mode=='fixture':issues.append('dependent_contact:'+key)
            if mode=='datums' and len(basis)==rank:issues.append('no_new_constraint:'+key)
        stages.append(dict(id=key,role=role,rank_gain=len(basis)-rank,rank=len(basis),
                           skipped=skip,dependent_rows=dependent))
    free=_free_basis(basis,scale)
    missed=[]
    required=item.get('required')
    if required is None:
        issues.append('requirements_unknown')
    elif required=='all':
        if free:missed.append(dict(id='all',witness=free[0]))
    else:
        for key,_,targets,_ in _groups(required,True):
            failed=[]
            for i,t in enumerate(targets):
                v=_reject(row(t),basis)
                length=hypot(*v)
                if length>=EPS:
                    if length<WEAK:
                        weak=True
                        issues.append('near_dependent_requirement:'+key)
                    failed.append((length,i,v))
            if failed:
                _,i,v=max(failed)
                missed.append(dict(id=key,indices=[j for _,j,_ in failed],
                                   witness_at=i,witness=_witness(v,scale)))
    met=None
    state='unassessed'
    if required is not None and not weak and not (ambiguous and missed):
        met=not missed
        state=('fully_located' if not free else 'sufficient_partial') if met else 'missing_constraint'
        if not met:issues.extend('uncontrolled_motion:'+x['id'] for x in missed)
    return dict(mode=mode,origin=origin,scale_mm=scale,stages=stages,rank=len(basis),
                free_count=len(free),free_motions=free,required_met=met,state=state,
                uncontrolled=missed,issues=list(dict.fromkeys(issues)))


def vee(contacts,axis,target):
    """Test the supported axis only, using two real stations on each trimmed land."""
    locators=[]
    for i,c in enumerate(contacts):
        a,b=c['spans_mm'][0]
        d,e=c['spans_mm'][-1]
        points=[sub(c['point'],axis,-s) for s in ((2*a+b)/3,(d+2*e)/3)]
        locators.append(dict(id='flank'+str(i+1),normal=c['normal'],points=points))
    ends=[c['spans_mm'][i][i] for c in contacts for i in (0,-1)]
    required=[dict(id='supported_axis',axis=axis,
                   points=[sub(target,axis,-s) for s in (min(ends),max(ends))])]
    return dict(locators=locators,required=required,**evaluate(dict(locators=locators,required=required)))
