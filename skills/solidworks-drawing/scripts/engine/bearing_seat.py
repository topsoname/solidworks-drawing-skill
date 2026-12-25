"""Conditional checks for ordinary radial rolling bearings. Never a fit assignment.

A ring rotates *relative to the direction of load*. The housing bore is
paired with the mean diameter of the outer ring and the journal with the
mean bore of the inner ring. Both ring deviations extend below nominal.
"""
from bisect import bisect_left
from decimal import Decimal
from math import isfinite
from fit_standard import assess, pair_result, STANDARD as LIMITS
from size_limits import fit_fields

STANDARD='GB/T 275-2015'
RINGS='GB/T 307.1-2017'
_BALL=('deep_groove','self_aligning_ball','angular_contact')
_ROLLER=('cylindrical_roller','tapered_roller','spherical_roller')
_BEARINGS=_BALL+_ROLLER
_MOTION=('fixed','rotating','indeterminate')
_CLASS=('light','normal','heavy','impact')
_INNER=(18,30,50,80,120,180,250,315,400,500)
_OUTER=(18,30,50,80,120,150,180,250,315,400,500)
# Widths in micrometres for tΔdmp, tΔDmp. The limits are NOT H.../h...
_DEVIATIONS={
    'normal':((8,10,12,15,20,25,30,35,40,45),(8,9,11,13,15,18,25,30,35,40,45)),
    '6':((7,8,10,12,15,18,22,25,30,35),(7,8,9,11,13,15,18,20,25,28,33)),
    'tapered':((12,12,12,15,20,25,30,35,40,45),(12,12,14,16,18,20,25,30,35,40,45))
}
# GB/T 275 table 7. Journal/housing and the corresponding shoulder.
_BOUNDS=(6,10,18,30,50,80,120,180,250,315,400,500)
_FORM={
    ('shaft',False):((2.5,2.5,3,4,4,5,6,8,10,12,13,15),(5,6,8,10,12,15,15,20,20,25,25,25)),
    ('shaft',True):((1.5,1.5,2,2.5,2.5,3,4,5,7,8,9,10),(3,4,5,6,8,10,10,12,12,15,15,15)),
    ('housing',False):((4,4,5,6,7,8,10,12,14,16,18,20),(8,10,12,15,20,25,25,30,30,40,40,40)),
    ('housing',True):((2.5,2.5,3,4,4,5,6,8,10,12,13,15),(5,6,8,10,12,15,15,20,20,25,25,25))
}
# Table 8 uses *the selected diameter grade*, not the bearing class.
# Each row has Ra for diameters up to 80, over 80..500, and the end.
_RA={('5','ground'):(.4,.8,6.3),('5','turned'):(.8,1.6,3.2),
     ('6','ground'):(.8,1.6,6.3),('6','turned'):(1.6,3.2,6.3),
     ('7','ground'):(1.6,1.6,3.2),('7','turned'):(3.2,3.2,6.3)}


def _number(v):
    if type(v) not in (float,int) or not isfinite(v) or v<=0:raise ValueError('需要正数')
    return Decimal(str(v))


def _field(item,key,allowed):
    value=item.get(key)
    if key in item and (not isinstance(value,str) or value not in allowed):
        raise ValueError('核对 '+key+' 可用值 '+', '.join(allowed))
    return value


def _motion(row,ring,issues):
    explicit=_field(row,'relative_load',_MOTION)
    moving=_field(row,'moving_ring',('inner','outer'))
    frame=_field(row,'load_frame',('stationary','inner','outer','indeterminate'))
    measured=None
    if frame=='indeterminate':measured='indeterminate'
    elif frame==ring:measured='fixed'
    elif frame in ('inner','outer') and moving:measured='rotating'
    elif moving and frame=='stationary':measured='rotating' if moving==ring else 'fixed'
    if explicit and measured and measured!=explicit:
        issues.append('relative_load_conflict')
        return None
    if explicit or measured:return explicit or measured
    issues.append('confirm_relative_load')


def _load(row,out):
    value=_field(row,'load_class',_CLASS)
    if 'Pr' in row or 'Cr' in row:
        if not {'Pr','Cr'}<=set(row):raise ValueError('请同时给 Pr 和 Cr，单位保持相同')
        p,c=_number(row['Pr']),_number(row['Cr'])
        result='light' if p<=c*Decimal('.06') else 'normal' if p<=c*Decimal('.12') else 'heavy'
        out.update(Pr_over_Cr=float(p/c),radial_class=result)
        if value and value not in ('impact',result):
            out['issues'].append('load_class_conflict')
            return None
        return value or result
    if value:return value
    out['issues'].append('confirm_load_class')


def _housing(motion,load,ball,axial,split):
    # Table 4. Different branches can share the same load class.
    if motion=='fixed':
        if load=='impact':return ['J7','JS7'] if axial=='possible' else []
        if axial=='easy':return ['H7'] if split else ['H7','G7']
    elif motion=='indeterminate':
        if axial=='possible' and load in ('light','normal'):return ['J7','JS7']
        if axial=='fixed' and not split:
            return {'light':[],'normal':['K7'],'heavy':['K7','M7'],'impact':['M7']}[load]
    elif motion=='rotating' and axial=='fixed' and not split:
        if load=='light':return ['J7' if ball else 'K7']
        if load=='normal':return ['M7' if ball else 'N7']
        if load=='heavy' and not ball:return ['N7','P7']
    return []


def _shaft(motion,load,family,n,axial,issues):
    if motion=='fixed':
        if axial=='possible':return []
        return ['f6','g6'] if axial=='easy' else ['h6','j6']
    if axial!='fixed' or load=='impact':return []
    group=0 if family in _BALL else 2 if family=='spherical_roller' else 1
    if load=='heavy':
        # Table 3 note c explicitly requires larger than normal clearance.
        issues.append('check_increased_internal_clearance')
        return []
    if load=='light':
        rows=(((18,'h5'),(100,'j6'),(200,'k6')),
              ((40,'j6'),(140,'k6'),(200,'m6')),
              ((40,'j6'),(100,'k6'),(200,'m6')))
    else:
        rows=(((18,'j5 js5'),(100,'k5'),(140,'m5'),(200,'m6'),(280,'n6')),
              ((40,'k5'),(100,'m5'),(140,'m6'),(200,'n6'),(400,'p6')),
              ((40,'k5'),(65,'m5'),(100,'m6'),(140,'n6'),(280,'p6'),(500,'r6')))
    for high,codes in rows[group]:
        if n>high:continue
        result=codes.split()
        if codes in ('k5','m5') and family in ('angular_contact','tapered_roller'):
            result.append(codes[0]+'6')
        return result
    return []



def _properties(n,seat,grade,family):
    inner=seat=='shaft'
    precision=grade!='normal'
    j=bisect_left(_BOUNDS,n)
    shape,runout=_FORM[seat,precision]
    special=family=='tapered_roller'
    widths=_DEVIATIONS['tapered' if special else grade][0 if inner else 1]
    step=bisect_left(_INNER if inner else _OUTER,n)
    return dict(cylindricity_mm=shape[j]/1000,shoulder_axial_runout_mm=runout[j]/1000,
                runout_reference='journal_axis' if inner else 'housing_seat_axis',
                ring_limits_mm=[-widths[step]/1000,0.],
                ring_table=(12 if special else 4 if precision else 2)+(not inner))


def _calc(n,seat,code,ring,process,tapered):
    side='shaft' if seat=='shaft' else 'hole'
    spec=assess(n,code)[side]
    pair=(ring,spec['limits']) if seat=='shaft' else (spec['limits'],ring)
    info=dict(code=code,limits_mm=spec['limits'],**pair_result(*pair))
    rough=_RA.get((code.lstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'),process))
    # Annex A is informative. GB/T 1800.2 table 7 controls the symmetric
    # deviation. In the overlapping rows the earlier annex differs by 0.5 µm.
    legacy=None
    if code=='JS7' and n>(30 if tapered else 18) and (n<=50 or 80<n<=120 or n>315):
        legacy=int(spec['limits'][1]*1000)/1000
    elif tapered and code=='JS6' and 30<n<=50:legacy=.0085
    if legacy is not None:
        info.update(limit_source=LIMITS,informative_annex_limits_mm=[-legacy,legacy])
    if rough:
        info.update(seat_ra_um=rough[n>80],end_ra_um=rough[2])
    return info


def evaluate(item):
    """Match tabulated rows only with known applicability. Unknown != indeterminate."""
    if set(item)-{'id','kind','scope','seat','nominal','family','grade','moving_ring',
                  'load_frame','relative_load','load_class','Pr','Cr','axial','structure',
                  'process','shown','internal_clearance'}:
        raise ValueError('请核对轴承配合的工况、尺寸及工艺条件')
    seat=_field(item,'seat',('housing','shaft'))
    if not seat:raise ValueError('明确是座孔还是轴颈')
    n=item['nominal']
    if not 1<_number(n)<=500:raise ValueError('本计算只覆盖大于 1 至 500 mm 的配合直径')
    ring='outer' if seat=='housing' else 'inner'
    issues=[]
    out=dict(standard=STANDARD,ring_standard=RINGS,nominal=n,seat=seat,ring=ring,
             candidate_only=True,issues=issues,candidates=[],units='mm')
    scope=_field(item,'scope',('general','special'))
    if scope!='general':
        issues.append('special_application' if scope else 'check_standard_scope')
        return out
    family=_field(item,'family',_BEARINGS)
    grade=_field(item,'grade',('normal','0','6','6X'))
    if grade=='0':grade='normal'
    if not family:issues.append('confirm_family')
    if not grade:issues.append('confirm_bearing_grade')
    if family and ((grade=='6X' and family!='tapered_roller') or
                   (grade=='6' and family=='tapered_roller')):
        issues.append('check_tapered_grade')
        return out
    group=_field(item,'internal_clearance',('N','other'))
    if group!='N':issues.append('confirm_normal_clearance' if not group else 'nonstandard_clearance')
    process=_field(item,'process',('ground','turned'))
    motion=_motion(item,ring,issues)
    load=_load(item,out)
    axial=_field(item,'axial',('easy','possible','fixed'))
    structure=_field(item,'structure',('solid','split') if seat=='housing' else ('solid','thick_walled'))
    if not axial:issues.append('confirm_axial_mobility')
    if not structure:issues.append('confirm_seat_construction')
    out.update(relative_load=motion,load_class=load,family=family,grade=grade)
    shown=item.get('shown',{})
    if not isinstance(shown,dict) or set(shown)-{'fit','cylindricity_mm','shoulder_axial_runout_mm',
                                               'seat_ra_um','end_ra_um','runout_reference'}:
        raise ValueError('按实际标注提供配合代号、圆柱度、端面轴向圆跳动和粗糙度')
    code=shown.get('fit')
    if 'fit' in shown:
        hole,_=fit_fields(code)
        if bool(hole)!=(seat=='housing'):
            issues.append('wrong_member_case')
            code=None
    if not family or not grade or group!='N':return out
    out.update(_properties(n,seat,grade,family))
    def resolve(c):
        return _calc(n,seat,c,out['ring_limits_mm'],process,family=='tapered_roller')
    if motion and load and axial and structure:
        choices=(_housing(motion,load,family in _BALL,axial,structure=='split')
                 if seat=='housing' else _shaft(motion,load,family,n,axial,issues))
        if not choices:issues.append('no_direct_fit_row')
        elif len(choices)>1 and not code:issues.append('confirm_alternative')
        out['candidates']=[resolve(c) for c in choices]
        if choices and code and code not in choices:issues.append('fit_outside_row')
    if not process:issues.append('confirm_finish_process')
    if code:
        try:out['comparison']=resolve(code)
        except ValueError:issues.append('check_specific_fit')
        if process and 'seat_ra_um' not in out.get('comparison',{}):
            issues.append('check_roughness_column')
    for key,v in shown.items():
        if key=='fit':continue
        if key=='runout_reference':
            if v!=out[key]:issues.append('verify_runout_axis')
            continue
        value=_number(v)
        rows=([out] if key in out else [out['comparison']] if 'comparison' in out
              else out['candidates'] if 'fit' not in shown else [])
        values={r[key] for r in rows if key in r}
        if len(values)!=1:issues.append('confirm:'+key)
        elif value!=Decimal(str(next(iter(values)))):issues.append('check:'+key)
    return out
