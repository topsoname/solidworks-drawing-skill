"""One straight full section. Separate visibility from hatch exclusions.

Use a solid per registered occurrence, never a list of cut faces as the
source of the projection. Even a fully hidden rear component participates
in the combined hidden-line calculation. A local reveal is a separate task.
"""
from section_scope import classify, REGIONS
from projection_intervals import number
from projection_frame import AXES, _basis
from section_planes import _bounds, _interval

_E=1.e-6


def _check(name):
    if not isinstance(name,str) or not name or name!=name.strip():
        raise ValueError('每个装配实例使用独立名称')
    return name


def _split(item,spans):
    if (not isinstance(item,dict) or set(item)-{'kind','id','view','at','roles','projected','split_pairs','solid_ends'}
            or item.get('kind')!='section_members' or len(spans)<2):
        raise ValueError('在同一装配位置检查两个以上实例的直线全剖')
    name=_check(item.get('id'))
    view=item.get('view')
    if not isinstance(view,str) or view not in AXES:raise ValueError('按实际投影方向指定基本视图')
    at=number(item.get('at'))
    roles=item.get('roles',{})
    if not isinstance(roles,dict) or set(roles)-set(spans):
        raise ValueError('用途须对应本次装配实例')
    shown=item.get('projected')
    if 'projected' in item and (not isinstance(shown,list) or
            len(set(map(_check,shown)))!=len(shown) or set(shown)-set(spans)):
        raise ValueError('提供参与消隐的实例名，每项一次')
    eye=AXES[view][2]
    n=_basis(eye)
    p=tuple(abs(t)*at for t in n)
    pos=at if eye>0 else -at
    out=dict(id=name,kind='section_members',view=view,at=at,issues=[],rear=[],removed=[],
             sectioned=[],whole=[],local={},unresolved=[],projection=[],parts=[])
    for k,box in spans.items():
        _check(k)
        spec=roles.get(k,'unknown')
        spec=dict(role=spec) if isinstance(spec,str) else spec
        if (not isinstance(spec,dict) or set(spec)-{'role','point','direction','reveal'}
                or not isinstance(spec.get('role'),str) or spec.get('role') in REGIONS):
            raise ValueError('按完整实例指定用途，不可把局部区域当作整件')
        lo,hi=_interval(box,eye)
        if hi-lo<=2*_E:raise ValueError('实体厚度接近计算分辨率')
        record=dict(name=k,depth_mm=[lo-pos,hi-pos])
        if hi<=pos+_E:mode='rear'
        elif lo>=pos-_E:mode='removed'
        else:
            row=classify(dict(spec,name=k),p,n,.001)
            record.update(row)
            mode=dict(cut='sectioned',uncut='whole',local='whole',review='unresolved')[row['mode']]
            if row['mode']=='local':
                out['local'][k]=list(row['reveal'])
                out['issues'].append(k+':local_reveal')
            if mode=='unresolved':out['issues'].append(k+':'+row['reason'])
        record['selection']=mode
        out['parts'].append(record)
        out[mode].append(k)
        if mode!='removed':out['projection'].append(k)
    if not (out['sectioned'] or out['whole'] or out['unresolved']):
        out['issues'].append('plane_misses_all_instances')
    if shown is not None:
        a,b=set(out['projection']),set(shown)
        out['repair']=dict(add=sorted(a-b),remove=sorted(b-a))
        if a!=b:out['issues'].append('projection_members_changed')
    return out


def inspect_solids(item,bodies):
    """Return the complete projection list, plus any change against the old one."""
    from axial_verify import _geometry
    if not isinstance(bodies,dict):raise ValueError('须按装配实例列出实体')
    for m in bodies.values():_geometry(m)
    if isinstance(item,dict) and 'bearings' in item:
        from bearing_section import bind
        item=dict(item)
        item['roles'],_,groups=bind(item.pop('bearings'),item.get('roles',{}),bodies)
    else:groups={}
    report=_split(item,{k:_bounds(m) for k,m in bodies.items()})
    if groups:
        report['bearings']=groups
        for group in groups.values():
            group['section_styles']={k:v for k,v in group['target'].items() if k in report['sectioned']}
    if 'solid_ends' in item:
        from section_planes import sections
        jobs=item['solid_ends']
        if not isinstance(jobs,dict) or not jobs or set(jobs)-set(report['sectioned']):
            raise ValueError('只有穿过实料的已剖实例才能局部保留实心轴端')
        report['solid_ends']={}
        for k,reqs in jobs.items():
            if next(p['role'] for p in report['parts'] if p['name']==k) not in ('piece','housing'):
                raise ValueError('整体轴、紧固件或空心套不得套用一体轴端处理')
            view=item['view']
            parent='F' if view not in ('F','B') else 'R'
            spec=dict(kind='full',at=item['at'],parent=parent,id=k,solid_ends=reqs)
            row,=sections(bodies[k],view,[spec])
            report['solid_ends'][k]=row
            if row['status']!='planned':
                report['issues'].append(k+':solid_end_scope')
                report['unresolved'].append(k)
                report['sectioned'].remove(k)
                next(p for p in report['parts'] if p['name']==k)['selection']='unresolved'
    if 'split_pairs' in item:
        from split_bore import plan_reveals
        plan_reveals(item,bodies,report)
    if len(report['whole'])>=2:
        from shaft_crossing import attach
        attach(item,bodies,report)
    if report['whole'] and report['sectioned']:
        from rod_eye import attach as attach_eyes
        attach_eyes(item,bodies,report)
    return report


def prepare(item,bodies):
    """Ready the retained solids for ONE common HLR, leaving source solids untouched.

    A planned local reveal keeps its uncut base shape. The caller must
    finish the local break before considering the section complete.
    """
    from section_linework import _retain
    out=inspect_solids(item,bodies)
    if out['unresolved'] or 'plane_misses_all_instances' in out['issues']:return out,{}
    selected={}
    for k in out['projection']:
        m=bodies[k]
        selected[k]=_retain(m,out['view'],out['at'],_bounds(m)) if k in out['sectioned'] else m
    return out,selected
