"""Single regular cylinders. The size envelope is separate from a frame modifier."""
from decimal import Decimal
from math import isfinite


def _mm(v):
    if type(v) not in (float,int) or not isfinite(v) or v<=0:
        raise ValueError('需要正的直径毫米数')
    return Decimal(str(v))


def _limits(pair):
    if not isinstance(pair,(list,tuple)) or len(pair)!=2:
        raise ValueError('须提供直径下限和上限')
    x,y=map(_mm,pair)
    if x>y:raise ValueError('直径下限应不大于上限')
    return x,y


def evaluate(item):
    """Check stated extremes only, without claiming measurement coverage or uncertainty."""
    if set(item)-{'id','kind','member','size_range','local_range','maximum_inscribed',
                  'minimum_circumscribed','compare'}:
        raise ValueError('包容要求需单个完整尺寸要素的两点尺寸范围及相应全局尺寸')
    lo,hi=_limits(item['size_range'])
    if lo==hi:raise ValueError('包容要求缺少尺寸公差')
    if item['member'] not in ('shaft','hole'):raise ValueError('需要孔或轴')
    inside=item['member']=='hole'
    field='maximum_inscribed' if inside else 'minimum_circumscribed'
    if ('minimum_circumscribed' if inside else 'maximum_inscribed') in item:
        raise ValueError('轴核对最小外接圆柱，孔核对最大内接圆柱')
    m,l=(lo,hi) if inside else (hi,lo)
    issues=[]
    out=dict(member=item['member'],units='mm',issues=issues,
             inputs={k:item[k] for k in ('size_range','local_range',field) if k in item},
             global_measure=field,global_bound='lower' if inside else 'upper',
             local_extreme='largest' if inside else 'smallest')
    values=dict(max_material=m,min_material=l)
    if field in item or 'local_range' in item:
        if field in item:
            size=_mm(item[field])
            values['global_margin']=size-m if inside else m-size
            if values['global_margin']<0:issues.append('envelope_exceeded')
        else:issues.append('unknown_global_size')
        if 'local_range' in item:
            a,b=_limits(item['local_range'])
            values['local_margin']=l-b if inside else a-l
            if values['local_margin']<0:issues.append('least_material_limit_exceeded')
            if a<lo or b>hi:issues.append('outside_size_limits')
            if field in item and ((inside and size>a) or (not inside and size<b)):
                issues.append('global_local_conflict')
        else:issues.append('unknown_local_extreme')
    if 'compare' in item:
        cmp=item['compare']
        if not isinstance(cmp,dict) or not cmp or set(cmp)-{
                'max_material','min_material','local_margin','global_margin'}:
            raise ValueError('仅能比较最大、最小实体尺寸和两项余量')
        for k,v in cmp.items():
            if type(v) not in (float,int) or not isfinite(v):
                raise ValueError('直径和余量应为有限数值')
            if k not in values:
                out.setdefault('unresolved',[]).append(k)
            elif Decimal(str(v))!=values[k]:
                out.setdefault('mismatches',[]).append(k)
        if 'unresolved' in out:issues.append('undefined_comparison')
        if 'mismatches' in out:issues.append('reference_conflict')
    out['expected']={k:float(v) for k,v in values.items()}
    return out


SYMBOL='<ITOL-E>'


def plan(item):
    """Accept only traceable, individual cylindrical dimensions with approved limits."""
    from association_guard import require
    from bore_actions import Measurement
    from size_limits import specification
    spec=item['spec']
    require(isinstance(item,Measurement) and item['proof']['role'] in (
        'journal','section_diameter','diameter','through') and
        not item['proof'].get('series') and len((item.get('native_group') or {}).get('members',()))<=1,
        '包容要求须指向单个已核实的圆柱直径，请确认实际作用范围')
    require(type(spec.get('envelope')) is bool,'包容要求须用布尔值明确指定')
    typ,low,high,fit,_=specification(spec,6)
    require(typ in (2,4,8) and not spec.get('reference') and item['value']+low>0,
            '包容要求需已确认的直径极限尺寸或配合，不能用于参考尺寸')
    return dict(active=spec['envelope'],tol=typ,low=low,high=high,
                fit=list(fit) if fit else None)


def apply(di,request):
    """Do not clear any other suffix or infer approval to remove an old modifier."""
    from association_guard import require
    suffix=(di.GetText(2) or '').strip()
    want=SYMBOL if request['active'] else ''
    require(not suffix or suffix==want,'已有不同的尺寸修饰符，须先核实其作用')
    require(not di.GetOverride and not di.IsHoleCallout and di.Type2 in (2,6,11,12),
            '包容符号必须挂在真实直径上')
    if suffix!=want:
        di.SetText(2,want)
        require((di.GetText(2) or '').strip()==want,'原生包容符号写入失败')
        return True
    return False


def verify(row,request):
    """Check the native field and the actual display list after rebuild and reopen."""
    from association_guard import require
    dim=row['dimension']
    fields=dim['fields']
    tol=dim['tolerance']
    n=int(request['active'])
    texts=[x[0] for x in row.get('text',())]
    require(not dim.get('par') and not dim.get('hole') and dim['type'] in (2,6) and
            len(fields)>=4 and fields[1].strip()==SYMBOL*n and
            ''.join(fields).count(SYMBOL)==n and texts and ''.join(texts).count(SYMBOL)==n,
            '包容符号缺失、重复、错位或显示内容异常')
    require(tol['type']==request['tol'] and tol.get('follow') and
            abs(tol['high']*1000-request['high'])<.00001 and
            (tol['type']==4 or abs(tol['low']*1000-request['low'])<.00001) and
            tol.get('fit')==request['fit'],'包容要求对应的极限偏差、配合或字号发生变化')
