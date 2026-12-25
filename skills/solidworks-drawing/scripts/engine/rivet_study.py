"""Textbook rivet geometry in mm for drawing studies only.

These are sketch proportions for a named course, not manufacturing sizes,
joint design, an allowance for forming, or estimates of joint strength.
"""
from math import hypot,isclose,sqrt,radians,tan
from projection_intervals import number


# Head width, projection above the material, recess below the material, all /d.
_HEADS={'snap':(1.6,.7,0.),'high_button':(2.,.7,0.),'pan':(1.76,.6,0.),
        'cone':(1.6,.7,0.),'round_sunk':(1.5,.2,.25),'flush':(1.5,0.,.25),
        'flat':(2.,.25,0.),'truss':(2.,.25,0.)}


def _length(x):
    if not 0<number(x)<1.e5:raise ValueError('检查练习图的正毫米尺寸')
    return number(x)


def head_profile(style,d,corner=None):
    if not isinstance(style,str) or style not in _HEADS:raise ValueError('未提供该头型的比例')
    w,h,c=[_length(d)*m for m in _HEADS[style]]
    out=dict(shape=style,width_mm=w,rise_mm=h,sink_mm=c)
    if style in ('snap','round_sunk','truss'):
        # Use the actual chord and sagitta, not a guessed semicircle.
        out['radius_mm']=((w/2)**2+h*h)/(2*h)
    if style=='high_button':
        # Two arcs meet at the crown. One arc of this radius cannot
        # simultaneously have the specified width and height.
        out['side_radius_mm']=1.7*d
    if style=='cone':out['top_width_mm']=d
    if style=='flat':out['edge_radius_mm']=h/2
    if style=='pan':
        if corner is None:raise ValueError('另给练习图盘头圆角，不能由直径唯一决定')
        r=_length(corner)
        R=3.5*d
        if r>=h:raise ValueError('盘头圆角大于头部可用高度')
        y=sqrt((R-r)**2-(w/2-r)**2)
        if h-R+y<=0:raise ValueError('盘头圆角与支承面相交')
        out.update(radius_mm=R,edge_radius_mm=r,tangent_x_mm=(w/2-r)*R/(R-r),
                   tangent_z_mm=h-R+y*R/(R-r),straight_mm=h-R+y)
    elif corner is not None:raise ValueError('额外圆角仅供盘头练习使用')
    return out


def evaluate(item):
    allowed={'id','kind','profile','diameter_mm','diameter_rule','thickness_mm','joint',
             'rows','pattern','head','edge_radius_mm','pitch_mm','margin_mm',
             'row_pitch_mm','strap_mm','compare','bevel_deg','through_column'}
    if set(item)-allowed:raise ValueError('不支持的铆接练习字段')
    if item.get('profile')!='lab_rivets':return dict(issues=['rivet_profile_unknown'])
    t=_length(item['thickness_mm'])
    if ('diameter_mm' in item)==('diameter_rule' in item):
        raise ValueError('给出示意铆杆直径或明确要求按板厚估算')
    if 'diameter_rule' in item:
        if item['diameter_rule']!='6sqrt_t':raise ValueError('只支持练习给出的直径公式')
        d=_length(6*sqrt(t))
    else:d=_length(item['diameter_mm'])
    head=head_profile(item['head'],d,item.get('edge_radius_mm'))
    w=head['width_mm']
    m=_length(item.get('margin_mm',1.5*d))
    p=_length(item.get('pitch_mm',3*d))
    n=item['rows']
    if type(n)!=int or n not in (1,2):raise ValueError('目前按单排或双排练习作图')
    pattern=item['pattern']
    if (n==1 and (pattern!='single' or 'row_pitch_mm' in item) or
            n==2 and pattern not in ('chain','zigzag')):
        raise ValueError('单排、双排并列和双排交错须分别指定')
    offset=p/2 if pattern=='zigzag' else 0.
    step=0. if n==1 else _length(item.get('row_pitch_mm',(.6 if offset else .8)*p))
    joint=item['joint']
    if joint not in ('lap','single_strap','double_strap'):
        raise ValueError('须区分搭接及单、双盖板对接')
    lap=joint=='lap'
    twin=joint=='double_strap'
    if lap and 'strap_mm' in item:raise ValueError('搭接不设置盖板')
    strap=0. if lap else _length(item.get('strap_mm',(.75 if twin else 1.125)*t))
    plates=[t,t] if lap else [strap,t]+([strap] if twin else [])
    if lap:
        x=[(-step/2+i*step,offset*i) for i in range(n)]
    else:
        x=sorted((sign*(m+i*step),offset*i) for i in range(n) for sign in (-1,1))
    width=(step+2*m)*(1 if lap else 2)
    issues=[]
    if min(plates[0],plates[-1])<=head['sink_mm']:issues.append('recess_consumes_outer_plate')
    if 2*m<=d:issues.append('rivet_breaks_edge')
    if 2*m<w:issues.append('head_extends_past_edge')
    nearest=min([p]+[hypot(a-b,u-v) for (a,u),(b,v) in zip(x,x[1:])])
    if nearest<=d:issues.append('rivet_overlap')
    if nearest<w:issues.append('head_overlap')
    angle=number(item.get('bevel_deg',0))
    if not 0<=angle<90:raise ValueError('板边斜角按偏离垂直线的角度输入')
    bevel=number(tan(radians(angle))*plates[0])
    if m-bevel<w/2:issues.append('head_over_bevel')
    pick=item.get('through_column')
    if 'through_column' in item and (type(pick)!=int or not 0<=pick<len(x)):
        raise ValueError('直剖须指定从左向右的铆钉列号，从 0 开始')
    if offset and step<=w and pick is None:issues.append('review_offset_cut_at_heads')
    cut_level=None if pick is None else x[pick][1]
    if cut_level is not None and offset and p<=w:issues.append('section_touches_other_row')
    cut=[q for q in x if cut_level is None or q[1]==cut_level]
    behind=[q for q in x if q not in cut]
    out=dict(issues=issues,study_only=True,diameter_mm=d,head=head,rows=n,
             joint=joint,pattern=pattern,pitch_mm=p,margin_mm=m,
             grip_mm=sum(plates),outer_span_mm=width,plates_mm=plates,
             axes_mm=x,nearest_mm=nearest,bevel_deg=angle,bevel_mm=bevel,
             section_centers_mm=cut,behind_centers_mm=behind)
    if not lap:out['strap_mm']=strap
    if n>1:out.update(row_pitch_mm=step,offset_mm=offset,diagonal_mm=hypot(step,offset))
    if 'compare' in item:
        observed=item['compare']
        fields={k:v for k,v in out.items() if k.endswith('_mm') and type(v) in (float,int)}
        fields.update((k,v) for k,v in head.items() if k.endswith('_mm'))
        if not isinstance(observed,dict) or not observed or set(observed)-set(fields):
            raise ValueError('只能比对本题中存在的实际尺寸')
        for key,v in observed.items():
            if isinstance(v,dict):
                if set(v)!={'value','step'}:raise ValueError('标明显示值和取整步长')
                value,eps=number(v['value']),_length(v['step'])/2
            else:value,eps=number(v),1.e-9
            if eps<abs(fields[key]-value) and not isclose(fields[key],value,rel_tol=1.e-12):
                issues.append('rivet_dimension:'+key)
    return out
