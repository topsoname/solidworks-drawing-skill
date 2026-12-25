"""Separate an ideal inverse solution from an achievable independent work dimension."""
from math import ceil, floor
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def check(spec,continuous,shown):
    """Continuous target, inward-rounded drawing limits, and optional setup limits.

    Three different widths are involved. A single theoretical component value
    leaves no tolerance for an independently machined size. A single usable
    machine setting may still cover the complete spread of that process.
    """
    fields(spec,(),('minimum_width','error','step','origin','basis'))
    require(not ('error' in spec and 'minimum_width' in spec),'误差带和最小工序公差只需给一种')
    require('step' not in spec or 'error' in spec,'校核机床刻度需给出设定值到实际尺寸的误差')
    require('origin' not in spec or 'step' in spec,'刻度原点需要步距')
    result={}
    if 'basis' in spec:
        result['basis']=identifier(spec['basis'])
    required=None
    if 'minimum_width' in spec:
        required=number(spec['minimum_width'])
        require(required>0,'最小工序公差须为正值')
    if 'error' in spec:
        error=bounds(spec['error'])
        required=error[1]-error[0]
        require(required>0,'实际加工误差带须有正宽度')
        result['error']=pair(error)
    if 'step' in spec:
        step=number(spec['step'])
        require(step>0,'机床刻度步距须为正')
        origin=number(spec.get('origin',0))
        result.update(origin=fmt(origin),step=fmt(step))
    if required is not None:
        result['minimum_width']=fmt(required)

    def hold(code,reason):
        return dict(result,status='hold',code=code,reason=reason,usable=False)

    if continuous is None:
        return hold('no_interval','已知量的变动已超出要求')
    result['available_width']=fmt(continuous[1]-continuous[0])
    if shown is None:
        return hold('no_display_pair','指定标注精度下没有可用极限')
    a,b=shown
    width=b-a
    result.update(markable=pair(shown),markable_width=fmt(width))
    if required is not None:
        result['width_margin']=fmt(width-required)
    if not width:
        if continuous[0]==continuous[1]:
            return hold('single_value','只有一个理论值，独立加工该尺寸没有可用公差')
        return hold('display_collapsed','标注精度使上下限合为同一值')
    if required is None:
        return dict(result,status='width_only',usable=None)
    if width<required:
        return hold('spread_too_large','可用公差小于给定加工变动范围')
    if 'error' not in spec:
        return dict(result,status='width_sufficient',usable=True)
    lo,hi=a-error[0],b-error[1]
    result['settings']=pair((lo,hi))
    if 'step' in spec:
        lo=origin+step*ceil((lo-origin)/step)
        hi=origin+step*floor((hi-origin)/step)
        if lo>hi:
            return hold('no_setting','在可用设定区间内没有机床刻度')
        result['on_scale']=pair((lo,hi))
    realized=lo+error[0],hi+error[1]
    require(a<=realized[0]<=realized[1]<=b,'回代时超出了所求工序尺寸')
    return dict(result,status='settings_found',usable=True,realized=pair(realized))
