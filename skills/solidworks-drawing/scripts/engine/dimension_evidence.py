"""Independent checks for a nominated dimension. Linear inputs are in mm.

A source must identify the same feature, stations, direction and nominal
quantity. The reference answer is never used to choose a solution.
"""
import math
from decimal import Decimal
from chain_constraints import audit


def _num(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<=0:
        raise ValueError('须给出有限正数')
    return x


def _issue(row,issue):
    row['issues'].append(issue)
    return row


def _answer(row,item,value):
    row['expected']=_num(value)
    if 'compare' not in item:
        if 'display_step' in item:raise ValueError('未给比对值')
        return row
    target=_num(item['compare'])
    gap=Decimal(str(target))-Decimal(str(value))
    row.update(compare=target,delta_mm=float(gap))
    if not gap:return row
    # A written nominal must agree exactly. Display rounding is only applicable
    # to a derived dimension and only with a stated last digit.
    if row['kind']!='nominal':
        if 'display_step' in item:
            step=Decimal(str(_num(item['display_step'])))
            if Decimal(str(target))%step:raise ValueError('比对值与所称显示精度不一致')
            if abs(gap)<step/2:
                row['rounded_display']=True
                return row
            if abs(gap)==step/2:return _issue(row,'rounding_tie')
        elif abs(gap)<=Decimal(str(8*math.ulp(float(value)))):
            return row
    return _issue(row,'reference_conflict')


def _arc(row,item):
    keys=('chord','height','radius')
    absent=[k for k in keys if k not in item]
    if len(absent)!=1:raise ValueError('弦长、弓高、半径给出其中两项，第三项用 compare 比对')
    c,h,r=(_num(item[k]) if k in item else None for k in keys)
    side=item.get('branch')
    if side not in (None,'minor','major'):raise ValueError('圆弧范围不明')
    row.update(measure=absent[0],inputs={k:item[k] for k in keys if k in item})
    if side:row['branch']=side
    if h is None:
        a=c/2
        if a>r:return _issue(row,'chord_exceeds_diameter')
        dz=math.sqrt(r-a)*math.sqrt(r+a)
        low=a*(a/(r+dz))
        high=r+dz
        if dz and not side:
            row['alternatives']={'minor':_num(low),'major':_num(high)}
            return _issue(row,'arc_branch_unknown')
        return _answer(row,item,high if side=='major' else low)
    if c is None:
        if h>=2*r:return _issue(row,'invalid_arc_height')
        value=2*math.sqrt(h*(2*r-h))
    else:
        value=r=h/2+(c/2)*(c/(4*h))
    if side and ((side=='minor' and h>r) or (side=='major' and h<r)):
        return _issue(row,'arc_branch_conflict')
    return _answer(row,item,value)


def _pitch(row,item):
    n=item['count']
    steps=item.get('steps',1)
    if type(n)!=int or type(steps)!=int or not 1<=steps<n:raise ValueError('分度数或跨距有误')
    if ('chord' in item)==('diameter' in item):raise ValueError('须给弦长或分布圆直径之一')
    src,measure=('chord','diameter') if 'chord' in item else ('diameter','chord')
    x=_num(item[src])
    row.update(count=n,steps=steps,measure=measure,inputs={src:x})
    if item.get('uniform') is not True:return _issue(row,'unverified_spacing')
    if n==2 and item.get('verified_axis') is not True:return _issue(row,'unverified_two_hole_axis')
    factor=math.sin(math.pi*(min(steps,n-steps)/n))
    if not factor:raise ValueError('分度过小')
    return _answer(row,item,x/factor if src=='chord' else x*factor)


def _fit(row,item):
    from fit_standard import pair_result,assess
    if 'designation' in item:
        if 'hole' in item or 'shaft' in item:raise ValueError('配合复核应选代号或双方偏差')
        data=assess(item['nominal'],item['designation'])
        if 'relation' not in data:raise ValueError('缺少配合的另一方')
        row['bands']={k:data[k] for k in ('standard','nominal','over','through','hole','shaft','basis')}
    else:
        if 'nominal' in item:raise ValueError('手填偏差时只需给同一公称尺寸对应的两对偏差')
        data=pair_result(item['hole'],item['shaft'])
    fields=('relation','clearance','fit_tolerance')
    result={k:data[k] for k in fields}
    row.update(expected=result,units='mm')
    if 'compare' in item:
        cmp=item['compare']
        if not isinstance(cmp,dict) or not cmp or set(cmp)-set(fields):
            raise ValueError('需要核对配合性质、有符号间隙或配合公差')
        if cmp.get('relation','间隙') not in ('间隙','过渡','过盈'):
            raise ValueError('配合性质无效')
        if 'clearance' in cmp:
            rng=cmp['clearance']
            if not isinstance(rng,list) or len(rng)!=2 or any(
                    type(x) not in (float,int) or not math.isfinite(x) for x in rng):
                raise ValueError('有符号间隙须给出两个实数')
        if 'fit_tolerance' in cmp:
            x=cmp['fit_tolerance']
            if type(x) not in (float,int) or not math.isfinite(x):
                raise ValueError('配合公差无效')
        mistakes=[k for k in fields if k in cmp and cmp[k]!=result[k]]
        if mistakes:
            row.update(mismatches=mistakes)
            return _issue(row,'reference_conflict')
    return row


def check(item):
    name=item['id']
    kind=item['kind']
    if not isinstance(name,str) or not name.strip():raise ValueError('须指定被核对的量')
    row=dict(id=name.strip(),kind=kind,issues=[])
    if kind=='fit':
        if set(item)-{'id','kind','designation','nominal','hole','shaft','compare'}:
            raise ValueError('未识别的配合字段')
        return _fit(row,item)
    if kind=='envelope':
        from size_envelope import evaluate
        row.update(evaluate(item))
        return row
    if kind=='material':
        from material_limits import evaluate
        row.update(evaluate(item))
        return row
    if kind=='cam':
        from cam_diagram import evaluate
        row.update(evaluate(item))
        return row
    if kind=='linkage':
        from planar_motion import evaluate
        row.update(evaluate(item))
        return row
    if kind=='section_scope':
        from section_scope import evaluate
        row.update(evaluate(item))
        return row
    if kind=='axial_stack':
        from axial_stack import evaluate
        row.update(evaluate(item))
        return row
    if kind=='section_register':
        from section_register import evaluate
        row.update(evaluate(item))
        return row
    if kind=='hole_callout':
        from hole_evidence import evaluate
        row.update(evaluate(item))
        return row
    if kind=='angle_witness':
        from witness_dimensions import evaluate
        row.update(evaluate(item))
        return row
    if kind=='witness_chain':
        from witness_dimensions import evaluate
        row.update(evaluate(item))
        return row
    if kind=='parallel_key':
        from parallel_key import evaluate
        row.update(evaluate(item))
        return row
    if kind=='plate_register':
        from plate_register import evaluate
        row.update(evaluate(item))
        return row
    if kind=='clevis':
        from clevis_joint import evaluate
        row.update(evaluate(item))
        return row
    if kind=='terminal_seat':
        from terminal_seat import evaluate
        row.update(evaluate(item))
        return row
    if kind=='practice_scale':
        from exercise_scale import evaluate
        row.update(evaluate(item))
        return row
    if kind=='axonometric_stations':
        from axonometric_stations import evaluate
        row.update(evaluate(item))
        return row
    if kind=='opening_witness':
        from opening_witness import evaluate
        row.update(evaluate(item))
        return row
    if kind=='surface_net':
        from surface_net import evaluate
        row.update(evaluate(item))
        return row
    if kind=='circular_projection':
        from circle_views import evaluate
        row.update(evaluate(item))
        return row
    if kind=='flight':
        from flight_helix import evaluate
        row.update(evaluate(item))
        return row
    if kind=='tolerance_stack':
        from tolerance_stack import evaluate
        row.update(evaluate(item))
        return row
    if kind=='fit_choice':
        from fit_choice import evaluate
        row.update(evaluate(item))
        return row
    if kind=='spur_pair':
        from spur_pair import evaluate
        row.update(evaluate(item))
        return row
    if kind=='taper_seat':
        from taper_seat import evaluate
        row.update(evaluate(item))
        return row
    if kind=='v_seat':
        from v_seat import evaluate
        row.update(evaluate(item))
        return row
    if kind=='fixture_constraints':
        from fixture_constraints import evaluate
        row.update(evaluate(item))
        return row
    if kind=='locating_error':
        from locating_error import evaluate
        row.update(evaluate(item))
        return row
    if kind=='fit_inverse':
        from fit_inverse import evaluate
        row.update(evaluate(item))
        return row
    if kind=='fastener_entry':
        from fastener_entry import evaluate
        row.update(evaluate(item))
        return row
    if kind=='rack_pinion':
        from rack_pinion import evaluate
        row.update(evaluate(item))
        return row
    if kind=='inclined_edges':
        from inclined_edges import evaluate
        row.update(evaluate(item))
        return row
    if kind=='rivet_study':
        from rivet_study import evaluate
        row.update(evaluate(item))
        return row
    if kind=='sleeve_study':
        from sleeve_study import evaluate
        row.update(evaluate(item))
        return row
    if kind=='slotted_lever':
        from slotted_lever import evaluate
        row.update(evaluate(item))
        return row
    if kind=='taper_pin':
        from taper_pin import evaluate
        row.update(evaluate(item))
        return row
    if kind=='slot_fastener':
        from slot_fastener import evaluate
        row.update(evaluate(item))
        return row
    if kind=='half_projection':
        from half_projection import evaluate
        row.update(evaluate(item))
        return row
    if kind=='aligned_projection':
        from aligned_projection import evaluate
        row.update(evaluate(item))
        return row
    if kind=='thread_sources':
        from metric_pitch import match_sources
        row.update(match_sources(item))
        return row
    if kind=='fit_grade':
        from fit_grade import evaluate
        row.update(evaluate(item))
        return row
    if kind=='bearing_seat':
        from bearing_seat import evaluate
        row.update(evaluate(item))
        return row
    if kind=='wedge_key':
        from wedge_key import evaluate
        row.update(evaluate(item))
        return row
    if kind=='opening_views':
        from opening_views import evaluate
        row.update(evaluate(item))
        return row
    if kind=='bearing_section':
        from bearing_section import evaluate
        row.update(evaluate(item))
        return row
    if kind=='auxiliary_transfer':
        from auxiliary_transfer import evaluate
        row.update(evaluate(item))
        return row
    if kind=='projection_pair':
        from projection_pair import evaluate
        row.update(evaluate(item))
        return row
    if kind=='keyway_standard':
        from keyway_standard import evaluate
        row.update(evaluate(item))
        return row
    if kind=='drawing_scale':
        from drawing_scale import evaluate
        row.update(evaluate(item))
        return row
    if kind=='spring_section':
        from spring_section import evaluate
        row.update(evaluate(item))
        return row
    if kind=='projection_distance':
        from projection_distance import evaluate
        row.update(evaluate(item))
        return row
    if kind=='plane_projection':
        from plane_projection import evaluate
        row.update(evaluate(item))
        return row
    if kind=='projected_path':
        from projected_path import evaluate
        row.update(evaluate(item))
        return row
    if kind=='fold_axis':
        from projection_fold import evaluate
        row.update(evaluate(item))
        return row
    if kind=='mixed_views':
        from projection_mixed import evaluate
        row.update(evaluate(item))
        return row
    if kind=='pipe_route':
        from pipe_routes import evaluate
        row.update(evaluate(item))
        return row
    if kind=='thread_locus':
        from thread_locus import evaluate
        row.update(evaluate(item))
        return row
    if kind=='projectors':
        from folded_projection import evaluate
        row.update(evaluate(item))
        return row
    if kind=='projection':
        from projection_method import evaluate
        row.update(evaluate(item))
        return row
    if kind=='coverage':
        from dimension_coverage import solve
        row.update(solve(item))
        return row
    allowed={'id','kind','compare'}
    fields={'nominal':{'sources'},'arc':{'chord','height','radius','branch','display_step'},
            'pitch':{'count','steps','diameter','chord','uniform','verified_axis','display_step'},
            'chain':{'links'}}
    if kind not in fields or set(item)-allowed-fields[kind]:raise ValueError('未知的复算方法或字段')
    if 'compare' in item:_num(item['compare'])
    if 'display_step' in item:
        if 'compare' not in item:raise ValueError('未给比对值')
        row['display_step']=_num(item['display_step'])
    if kind=='nominal':
        vals=item['sources']
        if not isinstance(vals,dict) or not vals or not all(isinstance(k,str) and k.strip() for k in vals):
            raise ValueError('须标明同一公称尺寸的原始依据')
        row['sources']={k:_num(v) for k,v in vals.items()}
        if len(set(vals.values()))!=1:return _issue(row,'source_conflict')
        return _answer(row,item,next(iter(vals.values())))
    if kind=='arc':return _arc(row,item)
    if kind=='pitch':return _pitch(row,item)
    if 'compare' in item:raise ValueError('在尺寸链中将比对值作为参考项')
    links=item['links']
    if not isinstance(links,list) or not links:raise ValueError('缺少尺寸链')
    for leg in links:
        if type(leg.get('reference',False))!=bool:raise ValueError('须指明参考尺寸')
    row['results']=audit(links)
    resolved={r['key'] for r in row['results'] if r['status']!='model_mismatch'}
    for leg in links:
        if leg.get('reference') and leg['key'] not in resolved:
            row['results'].append(dict(key=leg['key'],status='unconnected_reference'))
    row['issues']=list(dict.fromkeys(r['status'] for r in row['results'] if r['status']!='reference'))
    return row


def review(items):
    rows=[check(x) for x in items]
    if len({x['id'] for x in rows})!=len(rows):raise ValueError('复算对象的编号重复')
    return rows
