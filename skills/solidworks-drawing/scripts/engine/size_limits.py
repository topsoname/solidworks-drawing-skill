"""已批准单件尺寸的偏差与公差带，长度用 mm，角度用度。"""
from math import isfinite, pi
import re

# Use one ISO-style tolerance class per part dimension. A mating pair is
# checked separately; do not copy a drawing's H.../g... string to one field.
_CLASS=re.compile(r'(CD|EF|FG|JS|ZA|ZB|ZC|[ABCDEFGHJKMNPRSTUVXYZ])(01|0|[1-9]|1[0-8])',re.ASCII)


def fit_fields(code):
    if (not isinstance(code,str) or not code.isascii() or not _CLASS.fullmatch(code.upper())
            or not (code.isupper() or code.islower())):
        raise ValueError('单件必须指定一个已确认的公差带，保留孔大写、轴小写')
    return (code,'') if code.isupper() else ('',code)


def read_fit(tol):
    """Return both native fields. A numeric match alone cannot establish the fit."""
    def read(value):
        return str((value() if callable(value) else value) or '').strip()
    return read(tol.GetHoleFitValue),read(tol.GetShaftFitValue)


def specification(spec, dimension_type):
    fit=spec.get('fit')
    kind=spec.get('tol',8 if fit is not None else 0)
    if type(kind) is not int or kind not in (0,1,2,4,8):
        raise ValueError('未支持的尺寸公差类型')
    if 'reference' in spec and type(spec['reference'])!=bool:
        raise ValueError('参考尺寸标志应为布尔值')
    if spec.get('reference') and kind:
        raise ValueError('参考尺寸不可兼作理论正确尺寸或公差控制尺寸')
    if (kind==8)!=(fit is not None):
        raise ValueError('公差类型与配合代号不一致')
    pair=fit_fields(fit) if kind==8 else None
    if pair and dimension_type not in (2,6,11,12):
        raise ValueError('配合需指向线性尺寸或直径尺寸')
    if kind in (0,1):
        if spec.get('limits') is not None:
            raise ValueError('普通或理论正确尺寸不能携带上下偏差')
        return kind,0.,0.,None,1.
    if dimension_type==10:
        raise ValueError('倒角的角度和长度应分别指定偏差')
    limits=spec.get('limits')
    if not (isinstance(limits,(list,tuple)) and len(limits)==2 and
            all(type(v) in (int,float) and isfinite(v) for v in limits)):
        raise ValueError('按下偏差、上偏差给出有符号数值')
    lo,hi=limits
    if kind==4:
        if hi<=0 or lo not in (0,-hi):
            raise ValueError('对称公差应提供同幅值的负、正偏差')
        lo=-hi
    if lo>=hi:
        raise ValueError('下偏差须小于上偏差，不自动对调或取绝对值')
    if pair and ((fit.startswith('H') and lo!=0) or (fit.startswith('h') and hi!=0)):
        raise ValueError('基准孔的下偏差或基准轴的上偏差应为零')
    if pair and fit[:2] in ('JS','js') and abs(lo+hi)>1e-9:
        raise ValueError('JS/js 公差带应关于零线对称')
    factor=pi/180 if dimension_type==3 else .001
    return kind,float(lo),float(hi),pair,factor


def fit_interval(hole_limits,shaft_limits):
    """Signed clearance extrema, calculated from deviations for a common basic size."""
    from decimal import Decimal
    pairs=[]
    for limits in (hole_limits,shaft_limits):
        if len(limits)!=2:raise ValueError('每个公差带需要下、上两个偏差')
        lo,hi=map(lambda v:Decimal(str(v)),limits)
        if not lo.is_finite() or not hi.is_finite() or lo>=hi:raise ValueError('偏差无效')
        pairs.append((lo,hi))
    (ei,es),(si,ss)=pairs
    return ei-ss,es-si


def member_spec(spec,value,side):
    """Resolve both approved fit bands, then keep only the measured member.

    With explicit standard and classes, derive the signed limits. Otherwise
    use the approved limits in mm. Never infer a grade from geometry.
    """
    result=dict(spec)
    if 'standard' in result:
        from fit_standard import complete
        result=complete(result,value)
    if 'pair' not in result and 'fit' not in result:
        return result
    if side not in ('hole','shaft'):
        raise ValueError('配合尺寸须能判定为内尺寸或外尺寸')
    if 'pair' in result:
        pair=result.pop('pair')
        if (not isinstance(pair,dict) or set(pair)!={'nominal','hole','shaft'} or
                {'fit','limits','tol'}.intersection(result) or result.get('reference')):
            raise ValueError('成对配合需有公称尺寸和两侧公差，不能混用单侧或参考尺寸')
        size=pair['nominal']
        if (any(type(x) not in (int,float) or not isfinite(x) or x<=0 for x in (size,value))
                or abs(size-value)>.00021):
            raise ValueError('配合副的公称尺寸与实测尺寸不一致')
        for role in ('hole','shaft'):
            obj=pair[role]
            if not isinstance(obj,dict) or set(obj)!={'fit','limits'} or not obj['fit']:
                raise ValueError('配合双方都需要代号和带符号的上下偏差')
            member_spec(obj,value,role)
        result.update(pair[side])
    _,_,_,fields,_=specification(result,6)
    if not fields or not fields[0 if side=='hole' else 1]:
        raise ValueError('内尺寸须用孔公差带，外尺寸须用轴公差带')
    return result
