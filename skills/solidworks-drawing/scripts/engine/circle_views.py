"""Recover unsigned plane angles from orthographic images of *known* circles.

A projection normal to component i has minor diameter D*abs(n[i]).
Do not transfer a full axis length to a semiaxis, infer which face is
nearest, or use a scan's bounding rectangle as the axes of an ellipse.
"""
from math import acos,cos,degrees,radians,sqrt
from projection_intervals import number

_NAMES=('side','front','plan')
_EPS=1.e-8


def interval(value,limit=None):
    step=0.
    if isinstance(value,dict):
        if set(value)!={'value','step'}:raise ValueError('按量取值给出完整显示步长')
        step=number(value['step'])
        value=value['value']
    x=number(value)
    if x<0 or step<0 or limit is not None and x>limit:raise ValueError('直径、倾角或分辨率无效')
    a,b=max(0.,x-step/2),x+step/2
    return a,min(limit,b) if limit is not None else b


def _bounds(x,y):
    return [x] if abs(x-y)<1.e-9 else [x,y]


def _match(span,ref):
    return max(span[0],ref[0])<=min(span[-1],ref[-1])+_EPS


def evaluate(item):
    allowed={'kind','id','diameter','minor','major','compare','confirmed_circle'}
    if set(item)-allowed:raise ValueError('仅核对基本正投影、圆直径与完整长短轴')
    d=number(item['diameter'])
    src=item['minor']
    major=item.get('major',{})
    compare=item.get('compare',{})
    for data in [src,major,compare]:
        if not isinstance(data,dict) or set(data)-set(_NAMES):
            raise ValueError('主、俯、侧只能各给一个来自同一圆的正投影')
    if d<=0 or not src:raise ValueError('必须给出真实直径与至少一个投影短轴')
    out=dict(issues=[],diameter=d,normal_signs='undetermined')
    errors=out['issues']
    if item.get('confirmed_circle') is not True:
        errors.append('verify_true_circle')
        return out
    bands={}
    for k in _NAMES:
        if k in major and not _match([d],interval(major[k])):errors.append(k+':major_not_diameter')
        a,b=interval(src[k]) if k in src else (0,d)
        if a>d+_EPS:errors.append(k+':minor_exceeds_diameter')
        bands[k]=min(1.,a/d)**2,min(1.,b/d)**2
    if errors:return out
    minimum=sum(v[0] for v in bands.values())
    maximum=sum(v[1] for v in bands.values())
    if minimum>1+1.e-12 or maximum<1-1.e-12:
        errors.append('incompatible_projections')
        return out
    images=out['views']={}
    for k in _NAMES:
        others=[v for name,v in bands.items() if name!=k]
        lo=max(bands[k][0],1-sum(v[1] for v in others))
        hi=min(bands[k][1],1-sum(v[0] for v in others))
        if hi-lo<1.e-12:lo=hi=min(1.,max(0.,(hi+lo)*.5))
        a,b=sqrt(lo),sqrt(hi)
        amin,amax=degrees(acos(b)),degrees(acos(a))
        vals=images[k]=dict(minor=_bounds(d*a,d*b),
                            plane_deg=_bounds(amin,amax),axis_deg=_bounds(90-amax,90-amin),
                            normal_abs=_bounds(a,b),
                            depth=_bounds(d*sqrt(1-hi),d*sqrt(1-lo)))
        if k not in compare:continue
        ref=compare[k]
        if not isinstance(ref,dict) or not ref or set(ref)-{'plane_deg','axis_deg','minor','depth'}:
            raise ValueError('请区分圆面、轴线、短轴与前后深度差')
        for key,val in ref.items():
            isangle=key.endswith('_deg')
            ab=interval(val,90 if isangle else None)
            if not _match(vals[key],ab):
                msg=key+'_conflict'
                if isangle:
                    other='axis_deg' if key=='plane_deg' else 'plane_deg'
                    if _match(vals[other],ab):msg='plane_axis_swapped'
                    ang=ab if key=='plane_deg' else [90-ab[1],90-ab[0]]
                    vals['implied_minor']=_bounds(d*cos(radians(ang[1])),d*cos(radians(ang[0])))
                errors.append(k+':'+msg)
            elif ab[0]>vals[key][0]+_EPS or ab[1]<vals[key][-1]-_EPS:
                errors.append(k+':'+key+'_not_unique')
    return out
