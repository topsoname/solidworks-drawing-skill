"""Trace drawing endpoints to real linear stations and angular ray carriers.

One parallel projection in a common coordinate system per call. Sheet
coordinates only attach the endpoints. Printed millimetres determine size.
"""
import math
from chain_constraints import resolve
from projection_intervals import number,xy


def _point(x):
    return complex(*xy(x))


def _two(x):
    if not isinstance(x,(list,tuple)) or len(x)!=2:
        raise ValueError('须给两个端点')
    return x


def _name(k):
    if not isinstance(k,str) or not k or k!=k.strip():raise ValueError('须提供唯一的要素名称')
    return k


def _pos(x):
    v=number(x)
    if v<=0:raise ValueError('须为正数')
    return v


def _unit(z):
    length=abs(z)
    if length==0 or not math.isfinite(length):raise ValueError('测量方向无效')
    return z/length


def tip(head):
    """Accept an explicit point, or a slender, filled triangle in any order."""
    if not isinstance(head,(list,tuple)) or len(head)==2:return _point(head)
    points=list(map(_point,head))
    if len(points)==4 and points[0]==points[-1]:points.pop()
    if len(points)!=3:raise ValueError('须给真实箭尖或实心三角箭头三顶点')
    apex,min_side=0,math.inf
    for i,q in enumerate(points):
        s=abs(points[i-1]-points[i-2])
        if s<min_side:apex,min_side=i,s
    if min_side<=0:raise ValueError('退化箭头')
    base=points[apex-1]-points[apex-2]
    local=(points[apex]-.5*(points[apex-1]+points[apex-2]))/base
    if abs(local.real)>.18 or not 1.25<=abs(local.imag)<=9:
        raise ValueError('不能唯一确认实心箭头的尖端')
    return points[apex]


def _ends(src):
    return tuple(map(tip,_two(src)))


def _bind(tips,match,out):
    choices=[sorted(match(p)) for p in tips]
    if any(len(names)!=1 for names in choices):
        if any(not names for names in choices):out['issues'].append('unsupported_tip')
        if any(len(names)>1 for names in choices):out['issues'].append('ambiguous_tip')
        return choices,None
    pair=[c[0] for c in choices]
    if pair[0]==pair[1]:
        out['issues'].append('same_target')
        return choices,None
    return choices,pair


def _confirm(src,pair,out):
    if 'targets' not in src:return
    declared=list(map(_name,_two(src['targets'])))
    if set(declared)!=set(pair):out['issues'].append('target_mismatch')


def _chain(item,eps):
    if set(item)-{'id','kind','direction','extension_direction','epsilon','stations','links','tips','targets','compare','half_view','tail','break_at'}:
        raise ValueError('尺寸界线复核字段无效')
    u=_unit(_point(item['direction'])).conjugate()
    # The arrowheads share the dimension direction, while their targets
    # lie on the extension lines. In an axonometric these need not be normal.
    axis=u
    if 'extension_direction' in item:
        normal=-1j*_unit(_point(item['extension_direction']))
        cos=(normal*u).real
        if abs(cos)<.1:raise ValueError('界线与尺寸线过于接近平行')
        axis=normal.conjugate()*(1 if cos>0 else -1)
    stations=item['stations']
    if not isinstance(stations,dict) or len(stations)<2:raise ValueError('缺少实际站位')
    projected={_name(k):(_point(pt)*axis).real for k,pt in stations.items()}
    links=item['links']
    if not isinstance(links,list) or not links:raise ValueError('缺少已知尺寸')
    out=dict(issues=[],attachments={},units='mm')
    frame=None
    if 'half_view' in item:
        from half_witness import register
        frame=register(item['half_view'],projected,eps,out['issues'])
    def attach(row,key):
        def names(p):
            at=(p*axis).real
            return [k for k,x in projected.items() if abs(x-at)<=eps]
        if 'tail' in row:
            from half_witness import opposite
            if not isinstance(row['tips'],(list,tuple)) or len(row['tips'])!=1:
                raise ValueError('半图单箭头尺寸须另给无箭头端点')
            t=tip(row['tips'][0])
            hits=sorted(names(t))
            record=dict(tips=[[t.real,t.imag]],matches=[hits])
            out['attachments'][key]=record
            pair=opposite(row,t,hits,axis,u,eps,frame,projected,record,out['issues'])
            if pair:
                _confirm(row,pair,out)
                return sorted(pair,key=projected.get)
            return
        if 'break_at' in row:raise ValueError('断裂界限须配合单箭头尾端')
        tips=_ends(row['tips'])
        if abs(((tips[1]-tips[0])*u).imag)>2*eps:
            out['issues'].append('off_axis_tips')
        choices,pair=_bind(tips,names,out)
        out['attachments'][key]=dict(tips=[[z.real,z.imag] for z in tips],matches=choices)
        if pair:
            _confirm(row,pair,out)
            if abs(projected[pair[1]]-projected[pair[0]])<=2*eps:
                out['issues'].append('indistinct_stations')
            return sorted(pair,key=projected.get)
    edges=[]
    for row in links:
        if set(row)-{'key','tips','value','limits','reference','targets','known','tail','break_at'}:
            raise ValueError('尺寸段字段无效')
        name=_name(row['key'])
        if name in out['attachments'] or name=='?':raise ValueError('已知尺寸编号重复或保留')
        value=row['value']
        _pos(value)
        if type(row.get('reference',False)) is not bool:raise ValueError('参考尺寸标记无效')
        if 'limits' in row:list(map(number,_two(row['limits'])))
        if 'known' in row:
            # A separately identified nominal, e.g. a radius to a true tangent.
            a,b=map(_name,_two(row['known']))
            if (set(row)&{'tips','targets','tail','break_at'} or a==b or a not in projected or b not in projected
                    or abs(projected[b]-projected[a])<=2*eps):
                raise ValueError('外部已核对的尺寸须有唯一的本站起止点')
            pair=sorted([a,b],key=projected.get)
            out['attachments'][name]=dict(known=pair)
        else:pair=attach(row,name)
        if pair:
            edges.append(dict(key=name,axis='u',start=pair[0],end=pair[1],value=value,
                              limits=row.get('limits'),reference=row.get('reference',False)))
    query=attach(item,'?')
    if out['issues']:return out
    out['stations']=query
    out.update(resolve(edges,'u',*query,order=projected))
    out['issues'].extend(x['status'] for x in out['checks'] if x['status']!='reference')
    if frame:
        from half_witness import reconcile
        reconcile(frame,edges,query,projected,out)
    if 'expected' not in out:
        if not set(out['issues'])&{'conflict','contradictory_order','symmetry_conflict'}:out['issues'].append('missing_control')
    elif out['expected']<=0:
        out['issues'].append('contradictory_order')
        del out['expected']
    elif 'compare' in item:
        out['compare']=_pos(item['compare'])
        if out['expected']!=out['compare']:out['issues'].append('reference_conflict')
    return out


def _rotation(a,b):
    z=b*a.conjugate()
    return math.atan2(z.imag,z.real)%math.tau


def _sector(item,eps):
    if set(item)-{'id','kind','epsilon','vertex','rays','tips','targets','through','minor','compare'}:
        raise ValueError('角度复核字段无效')
    tips=_ends(item['tips'])
    out=dict(issues=[],units='deg',tips=[[z.real,z.imag] for z in tips])
    rays=item['rays']
    if not isinstance(rays,dict) or len(rays)<2:raise ValueError('至少给出两条实际射线所在直线')
    lines={}
    for name,pts in rays.items():
        a,b=map(_point,_two(pts))
        if abs(a-b)<=4*eps:continue
        lines[_name(name)]=(a,_unit(b-a),abs(a-b))
    if 'vertex' in item:vertex=_point(item['vertex'])
    else:
        # The arrow tails may extend beyond the dimension arc. Intersect
        # the two supports through the tips, independent of label position.
        candidates=[]
        def on(p):
            return [(k,a,u) for k,(a,u,_) in lines.items() if abs(((p-a)*u.conjugate()).imag)<=eps]
        for k,a,u in on(tips[0]):
            for j,b,v in on(tips[1]):
                det=(u*v.conjugate()).imag
                if k==j or abs(det)<1.e-6:continue
                c=a+u*((b-a)*v.conjugate()).imag/det
                r,s=[abs(z-c) for z in tips]
                if abs(r-s)<=2*eps and min(r,s)>4*eps:candidates.append((k,j,c))
        if len(candidates)!=1:
            out['issues'].append('ambiguous_vertex' if candidates else 'unsupported_vertex')
            out['carrier_pairs']=[[a,b] for a,b,_ in candidates]
            return out
        vertex=candidates[0][2]
    out['vertex']=[vertex.real,vertex.imag]
    r,s=[abs(z-vertex) for z in tips]
    if min(r,s)<=4*eps or abs(tips[1]-tips[0])<=2*eps:
        out['issues'].append('indistinct_endpoints')
        return out
    if abs(r-s)>2*eps:
        out['issues'].append('different_radii')
        return out
    def match(p):
        for name,(a,u,_) in lines.items():
            if max(abs(((z-a)*u.conjugate()).imag) for z in (vertex,p))<=eps:yield name
    out['matches'],pair=_bind(tips,match,out)
    if not pair:return out
    _confirm(item,pair,out)
    bearings=[]
    tolerance=0.
    for name,p in zip(pair,tips):
        _,u,length=lines[name]
        bearings.append(u if ((p-vertex)*u.conjugate()).real>0 else -u)
        tolerance+=math.asin(2*eps/length)
    span=_rotation(*bearings)
    minor=item.get('minor')
    if 'minor' in item and (type(minor)!=bool or 'through' in item):
        raise ValueError('只能给弧内点或明确选择优劣弧之一')
    if min(span,math.tau-span)<=tolerance:
        out['issues'].append('indistinct_rays')
        return out
    if 'through' in item:
        middle=_point(item['through'])-vertex
        if abs(abs(middle)-(r+s)*.5)>2*eps:
            out['issues'].append('off_arc')
            return out
        t=_rotation(bearings[0],_unit(middle))
        if min(t,math.tau-t,abs(t-span))<=tolerance+math.asin(2*eps/min(r,s)):
            out['issues'].append('ambiguous_sweep')
            return out
        if t>span:span=math.tau-span
    elif minor is None:
        out['issues'].append('unspecified_sweep')
        out['alternatives']=sorted([math.degrees(span),360-math.degrees(span)])
        return out
    else:
        span=(min if minor else max)(span,math.tau-span)
    expected=math.degrees(span)
    out['measured_deg']=expected
    out['resolution_deg']=math.degrees(tolerance)
    if out['issues']:return out
    out['expected']=expected
    if 'compare' in item:
        v=_pos(item['compare'])
        if v>=360:raise ValueError('角度须小于一周')
        out['compare']=v
        if not math.isclose(v,expected,abs_tol=1.e-9,rel_tol=1.e-12):
            out['issues'].append('reference_conflict' if abs(v-expected)>out['resolution_deg']
                                 else 'within_reading_resolution')
    return out


def evaluate(item):
    eps=number(item['epsilon'])
    if eps<0:raise ValueError('读图误差须为非负数')
    if item['kind']=='witness_chain':out=_chain(item,eps)
    elif item['kind']=='angle_witness':out=_sector(item,eps)
    else:raise ValueError('须指定角度或线性尺寸')
    out['issues']=list(dict.fromkeys(out['issues']))
    return out
