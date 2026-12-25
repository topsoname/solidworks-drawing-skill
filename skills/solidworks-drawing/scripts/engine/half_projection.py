"""Check the material half shown in a perpendicular symmetric companion view.

Use only with the confirmed retained-side convention. View placement on the
sheet does not change which material is in front of a sectioning plane.
"""
from projection_frame import AXES
from projection_intervals import xy,number

_LABELS={v[2]:k for k,v in AXES.items()}
_FORMS={'exterior':1,'full_section':-1}


def _view(name):
    if not isinstance(name,str) or name not in AXES:
        raise ValueError('须给已确认的基本视图方向')
    return AXES[name]


def _box(value,eps):
    if not isinstance(value,(tuple,list)) or len(value)!=4:
        raise ValueError('请给未省略前投影的四个边界')
    p=list(map(number,value))
    if min(p[2]-p[0],p[3]-p[1])<=4*eps:raise ValueError('图形范围过小')
    return p


def evaluate(item):
    if set(item)-{'id','kind','parent','view','origin','resolution','y_down','symmetric',
                  'convention','form','ink','bounds','shown_side'}:
        raise ValueError('半视图核对仅用于直接对应的基本视图')
    e=_view(item['parent'])[2]
    a,b,n=_view(item['view'])
    if abs(e)==abs(n):raise ValueError('两视图须相互垂直')
    eps=number(item.get('resolution',1.e-5))
    down=item.get('y_down',False)
    if (type(down)!=bool or eps<=0 or
            'symmetric' in item and type(item['symmetric'])!=bool):
        raise ValueError('请核对方向、对称性及读数分辨率')
    form=item.get('form')
    if 'form' in item and (not isinstance(form,str) or form not in _FORMS):
        raise ValueError('母图只接受完整外观或过中心的单一全剖，半剖另查')
    if 'convention' in item and item['convention']!='retained':
        raise ValueError('请先查明适用的省略画法')
    i=int(abs(a)!=abs(e))
    index=(a,-b if down else b)[i]
    coord=xy(item['origin'])[i]
    result=dict(issues=[],cut_coordinate=coord,cut_axis='xy'[i])
    problems=result['issues']
    seen=set()
    if 'ink' in item:
        pts=item['ink']
        if not isinstance(pts,list) or not pts:raise ValueError('给出轮廓两侧的实测极值点')
        vals=[xy(p)[i]-coord for p in pts]
        for v in vals:
            if abs(v)>eps:seen.add(_LABELS[index if v>0 else -index])
        if len(seen)!=1:problems.append('check_drawn_half')
    if 'shown_side' in item:
        side=item['shown_side']
        k=_view(side)[2]
        if abs(k)!=abs(e):problems.append('check_symmetry_axis')
        else:seen.add(side)
    if len(seen)==1 and not problems:result['observed']=next(iter(seen))
    if len(seen)>1 and not problems:problems.append('half_evidence_conflict')
    if not item.get('symmetric'):problems.append('verify_symmetry')
    if not item.get('convention'):problems.append('verify_half_convention')
    bounds=_box(item['bounds'],eps) if 'bounds' in item else None
    if bounds is not None:
        if abs((bounds[i]+bounds[i+2])/2-coord)>eps:problems.append('off_centre_divider')
        for p in item.get('ink',[]):
            if any(x<bounds[j]-eps or x>bounds[j+2]+eps for j,x in enumerate(xy(p))):
                problems.append('outside_full_view')
                break
    if problems:return result
    if 'observed' in result:
        result['compatible_form']='exterior' if _LABELS[e]==result['observed'] else 'full_section'
    if form is None:
        if 'compatible_form' not in result:
            problems.append('need_parent_or_shown_half')
            return result
        form=result['compatible_form']
    direction=e*_FORMS[form]
    result['expected']=_LABELS[direction]
    if 'observed' in result and result['observed']!=result['expected']:
        problems.append('wrong_material_half')
    result['keep']='positive' if index==direction else 'negative'
    if bounds is not None:
        bounds[i if index==direction else i+2]=coord
        result['target_window']=bounds
    return result
