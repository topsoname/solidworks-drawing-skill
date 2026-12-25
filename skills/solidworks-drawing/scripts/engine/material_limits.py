"""Cylindrical toleranced features with a diametrical zone, dimensions in mm.

The analytical allowance at a stated size assumes circular cross sections of
that same size everywhere. This is an exercise / design check, never a verdict
on a measured surface. No transfer from a datum, RPR or interaction of zones.
"""
import math
from decimal import Decimal


def _number(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<0:
        raise ValueError('须使用非负毫米数')
    return Decimal(str(x))


def _mm(x):
    result=float(x)
    if not math.isfinite(result) or (x and not result):
        raise ValueError('输入超出毫米计算范围')
    return result


def frame_values(frame):
    """Read one approved diameter-zone row. A datum is not a modifier."""
    import geometric_frames as gf
    from association_guard import AssociationError
    try:
        rows=gf.normalize(frame,'axis')
    except AssociationError as exc:
        raise ValueError(str(exc)) from exc
    if len(rows)!=1:raise ValueError('被测轴线公差逐行处理')
    code,n,refs=rows[0]
    value,modifier=gf.material_field(n)
    if not value.startswith('D') or '/' in value or ' ' in value:
        raise ValueError('只核算单一圆柱公差带，不能把宽度、局部或公共公差当直径')
    condition={'<MOD-MMC>':'MMR','<MOD-LMC>':'LMR','':'independent'}[modifier]
    return dict(condition=condition,tolerance=float(value[1:]))


def evaluate(item):
    """Calculate each control separately. Do not accept a casual caliper reading."""
    if 'frame' in item:
        if 'condition' in item or 'tolerance' in item:
            raise ValueError('给出公差行时由其解析数值和实体条件，不能再次指定')
        row=item['frame']
        data=evaluate(dict({k:v for k,v in item.items() if k!='frame'},**frame_values(row)))
        data['inputs']['frame']=row
        return data
    keys={'id','kind','member','size_range','condition','tolerance',
          'uniform_diameter','zone_error','compare'}
    if set(item)-keys:
        raise ValueError('不支持的实体条件。测量片段、基准位移与可逆要求应另行核实')
    mode=item.get('condition')
    side=item['member']
    if mode not in (None,'MMR','LMR','independent') or side not in ('hole','shaft'):
        raise ValueError('须指定孔或轴及被测要素采用的要求')
    rng=item['size_range']
    if not isinstance(rng,(list,tuple)) or len(rng)!=2:
        raise ValueError('按升序给出直径的下、上极限尺寸')
    lo,hi=map(_number,rng)
    if not 0<lo<hi:
        raise ValueError('需要两个递增的正直径，不能用偏差代替极限尺寸')
    t=None if item.get('tolerance') is None else _number(item['tolerance'])
    use=mode in ('MMR','LMR')
    if t==0 and mode=='independent':raise ValueError('独立要求的公差值须为正')
    mm,lm=(lo,hi) if side=='hole' else (hi,lo)
    values=dict(max_material=mm,min_material=lm)
    issues=[]
    out=dict(member=side,condition=mode,units='mm',issues=issues,
             inputs={k:item[k] for k in ('size_range','tolerance','uniform_diameter',
                                         'zone_error','compare') if k in item})
    if mode is None:issues.append('material_condition_unknown')
    if t is None:issues.append('missing_tolerance')
    if mode is not None:
        width=hi-lo if use else Decimal(0)
        values['max_bonus']=width
        if t is not None:values['max_allowance']=t+width
    if use:
        control=mm if mode=='MMR' else lm
        values.update(specified_at=control,max_at=lm if mode=='MMR' else mm)
        if t is not None:
            virtual=control+(-t if control==lo else t)
            if virtual<=0:raise ValueError('实效直径必须为正')
            values['virtual_size']=virtual
    d=None
    if 'uniform_diameter' in item:
        d=_number(item['uniform_diameter'])
        if d<=0:raise ValueError('假定的均一直径应大于零')
        if not lo<=d<=hi:issues.append('outside_size_limits')
    if d is None and use and 'zone_error' in item:
        issues.append('uniform_diameter_unknown')
    if 'zone_error' in item:
        error=_number(item['zone_error'])
    if mode is not None and 'outside_size_limits' not in issues and (d is not None or not use):
        extra=abs(d-control) if use else Decimal(0)
        values['bonus']=extra
        if t is not None:
            values['allowance']=t+extra
            if 'zone_error' in item:
                values['margin']=t+extra-error
                if values['margin']<0:issues.append('exceeds_diametral_allowance')
    if 'compare' in item:
        claimed=item['compare']
        fields={'max_material','min_material','max_bonus','max_allowance','virtual_size',
                'bonus','allowance','margin','specified_at','max_at'}
        if not isinstance(claimed,dict) or not claimed or set(claimed)-fields:
            raise ValueError('实效尺寸或补偿量比对字段有误')
        wrong=[]
        missing=[]
        for key,x in claimed.items():
            if type(x) not in (int,float) or not math.isfinite(x):
                raise ValueError('对照结果须为数值')
            if key not in values:
                missing.append(key)
            elif Decimal(str(x))!=values[key]:
                wrong.append(key)
        if wrong:
            out['mismatches']=wrong
            issues.append('reference_conflict')
        if missing:
            out['unresolved']=missing
            issues.append('undefined_comparison')
    out['expected']={k:_mm(x) for k,x in values.items()}
    return out
