"""Section-scope decisions for individual instances, never by part filename.

The reviewed list contains components reached by this section. Direction
and origin are in the assembly frame, lengths in mm. A washer used for
fastening and a spacer may share a model but have different conventions.
"""
from math import fsum, hypot
from projection_intervals import number


NORMAL={'piece','housing','bush','spacer','sleeve','hollow_shaft','pulley',
        'bearing_ring','bearing_accessory'}
FASTENERS={'bolt','stud','screw','nut','washer'}
LONG=FASTENERS | {'solid_shaft','pin','key','solid_rod','solid_handle'}
REGIONS={'rib','web','tooth'}
MODES={'uncut','cut','local'}


def vector(v):
    if not isinstance(v,(tuple,list)) or len(v)!=3:
        raise ValueError('需要装配系三维量')
    return tuple(map(number,v))


def direction(v):
    p=vector(v)
    n=number(hypot(*p))
    if n<1.e-12:raise ValueError('方向不能为零')
    return tuple(x/n for x in p)


def product(a,b):
    return number(fsum(x*y for x,y in zip(a,b)))


def distance(p,q,n):
    return abs(product(vector([x-y for x,y in zip(p,q)]),n))


def classify(part,origin,normal,tol):
    role=part.get('role','unknown')
    if not isinstance(role,str) or role not in NORMAL|LONG|REGIONS|{'unknown','ring','ball','rolling_element'}:
        raise ValueError('组件用途不在已支持范围内，未识别时给 unknown')
    if not set(part)<={'name','role','point','direction','reveal','shown'}:
        raise ValueError('多余的装配剖切参数')
    reveal=part.get('reveal',[])
    if (not isinstance(reveal,list) or any(not isinstance(f,str) or not f.strip() for f in reveal)
            or len(set(reveal))!=len(reveal)):
        raise ValueError('指定需要局部表达的内部特征，名称不可重复')
    if reveal and role not in LONG:
        raise ValueError('局部表达的例外仅用于实心件及紧固件纵剖')
    p=vector(part['point']) if 'point' in part else None
    d=direction(part['direction']) if 'direction' in part else None
    out=dict(name=part['name'],role=role)
    def result(mode,why):
        out.update(mode=mode,reason=why)
        if mode=='local':out['reveal']=reveal
        if 'shown' in part:
            if part['shown'] not in MODES:raise ValueError('须区分剖、不剖和局部剖')
            out['shown']=part['shown']
            out['action']=('review' if mode=='review' else
                           'keep' if mode==part['shown'] else 'use_'+mode)
        return out

    if role=='rolling_element':
        return result('uncut','bearing_rolling_element')
    if role in NORMAL:
        return result('cut','ordinary_material')
    if role in ('unknown','ring'):
        return result('review','confirm_function')
    if role in REGIONS:
        # For ribs or webs the supplied direction is the thickness normal;
        # for teeth it is the wheel axis. Plan the region, not a whole part.
        if d is None:return result('review','confirm_region_orientation')
        value=abs(product(d,normal))
        if role=='tooth':
            if p is None:return result('review','confirm_wheel_axis')
            if value<1.e-8 and distance(p,origin,normal)<=tol:
                return result('uncut','longitudinal_teeth')
            if value>1.-1.e-10:return result('cut','transverse')
        else:
            if value>1.-1.e-10:return result('uncut','longitudinal_rib')
            if value<1.e-8:return result('cut','transverse')
        return result('review','oblique_region')
    if role=='ball':
        if p is None:return result('review','confirm_center')
        if distance(p,origin,normal)<=tol:return result('uncut','ball_center')
        return result('review','eccentric_cut')
    if d is None:return result('review','confirm_axis')
    parallel=abs(product(normal,d))
    if parallel>1.-1.e-10:
        return result('cut','transverse')
    if parallel>1.e-8:return result('review','oblique_cut')
    if p is None:return result('review','confirm_axis')
    out['axis_offset_mm']=distance(p,origin,normal)
    if out['axis_offset_mm']>tol:
        return result('review','eccentric_cut')
    if reveal:return result('local','show_internal_feature')
    return result('uncut','longitudinal')


def evaluate(item):
    if set(item)-{'kind','id','normal','point','parts','resolution_mm'}:
        raise ValueError('未知装配剖切字段')
    normal=direction(item.get('normal'))
    origin=vector(item.get('point'))
    tol=number(item.get('resolution_mm',.001))
    parts=item.get('parts')
    if tol<=0 or not isinstance(parts,list) or not parts:
        raise ValueError('检查计算精度和剖面经过的组件清单')
    labels=set()
    rows=[]
    issues=[]
    for part in parts:
        name=part.get('name') if isinstance(part,dict) else None
        if not isinstance(name,str) or not name.strip() or name.strip()!=name or name in labels:
            raise ValueError('给各装配实例或局部区域指定唯一名称')
        labels.add(name)
        r=classify(part,origin,normal,tol)
        if r['mode']=='review':
            issues.append(name+':'+r['reason'])
        elif r.get('action','keep')!='keep':
            issues.append(name+':'+r['action'])
        rows.append(r)
    return dict(issues=issues,parts=rows,
                exclude=[p['name'] for p in rows if p['mode']=='uncut' and p['role'] not in REGIONS],
                local=[p['name'] for p in rows if p['mode']=='local'],
                regional=[p['name'] for p in rows if p['role'] in REGIONS])
