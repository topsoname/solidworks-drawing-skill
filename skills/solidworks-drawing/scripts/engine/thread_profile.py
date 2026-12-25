"""Independent profile arithmetic. Distances in mm, included angles in degrees.

Geometry only. Values at the basic or design profile are neither limit sizes
nor a choice of tap drill. Course sketches may use a fictitious, enlarged pitch.
"""
from math import isfinite, radians, sin, sqrt, tan
from metric_pitch import SERIES, screen
from unicodedata import normalize

PROFILE = 'GB/T 192-2025'
DIMENSIONS = 'GB/T 196-2025'


def _edition(s):
    if not s:
        return ''
    return ''.join(normalize('NFKC', s).upper().split()).replace('—','-').replace('–','-').replace('GBT','GB/T')


def _positive(n):
    if type(n) not in (int, float) or not isfinite(n) or n <= 0:
        raise ValueError('尺寸和螺距须为有限正数')
    return float(n)


def _metric(p, member, design, d):
    H = p*sqrt(3)/2
    out = dict(P=p, angle_deg=60., H=H, major_truncation=H/8, major_flat=p/8)
    external = member == 'shaft'
    if design and external:
        # The full root radius applies to the completely rounded option only.
        out.update(h3=17*H/24, minor_truncation=H/6, R_full=H/6)
    else:
        out.update(H1=5*H/8, minor_truncation=H/4, minor_flat=p/4)
    if d is not None:
        out['d' if external else 'D'] = d
        out['d2' if external else 'D2'] = d-3*H/4
        if design and external:
            out['d3'] = d-2*out['h3']
        else:
            out['d1' if external else 'D1'] = d-2*out['H1']
    return out


def _whitworth(p):
    beta = radians(27.5)
    H = p/(2*tan(beta))
    r = (H/6)*sin(beta)/(1-sin(beta))
    return dict(P=p, angle_deg=55., H=H, height=2*H/3, R=r,
                major_truncation=H/6, minor_truncation=H/6)


SAW_GB='GB/T 13576.1-2008'
SAW_INCH='ASME B1.9-1973 (R2025)'


def _buttress(item,out,p):
    """Check the named form only. An asymmetric icon cannot assign a standard."""
    if any(k in item for k in ('size','series_standard','member')):
        raise ValueError('锯齿形练习只核对两侧牙型角和已明确的螺距')
    ref=_edition(item.get('standard'))
    if ref==_edition(SAW_GB):
        a,b=3.,30.
        out['standard']=SAW_GB
        if 'tpi' in item:raise ValueError('国标锯齿形螺纹请直接指定毫米螺距')
    elif ref in (_edition(SAW_INCH),_edition('ASME B1.9-1973')):
        a,b=7.,45.
        out['standard']=SAW_INCH
        if 'tpi' in item:
            converted=25.4/_positive(item['tpi'])
            if p is not None and abs(p-converted)>1.e-8:
                out['issues'].append('每英寸牙数与毫米螺距不一致')
                return
            p=converted
    else:
        out['issues'].append('请核实锯齿形螺纹牙型标准和版次，不由轮廓猜制式')
        return
    result=dict(small_flank_deg=a,large_flank_deg=b,angle_deg=a+b)
    if p is not None:
        result.update(P=p,sharp_height=p/(tan(radians(a))+tan(radians(b))))
        if out['standard']==SAW_INCH:result['basic_engagement']=.6*p
    return result


def check(item):
    if set(item)-{'kind','member','id','size','pitch','tpi','standard','series_standard','compare','display_step'}:
        raise ValueError('未知牙型复算字段')
    kind = item['kind']
    if kind not in ('design','basic','whitworth','buttress'):
        raise ValueError('请选择基本牙型、设计牙型、惠氏牙型或锯齿形牙型')
    if 'tpi' in item and kind!='buttress':raise ValueError('请直接提供毫米螺距')
    issues = []
    out = dict(kind=kind, issues=issues)
    ref = item.get('standard')
    p = _positive(item['pitch']) if 'pitch' in item else None
    if kind == 'buttress':
        values=_buttress(item,out,p)
        if values is None:return out
    elif kind == 'whitworth':
        if p is None or any(k in item for k in (
                'size','diameter','standard','series_standard','member')):
            raise ValueError('惠氏牙型只用已知毫米螺距复算几何')
        values = _whitworth(p)
    else:
        member = item.get('member')
        if member not in ('hole','shaft'):
            raise ValueError('须区分内螺纹和外螺纹')
        out['member'] = member
        if ref is not None and (_edition(ref) not in (_edition(PROFILE), _edition(DIMENSIONS))
                                or kind == 'basic' and _edition(ref) == _edition(DIMENSIONS)):
            issues.append('须核实普通螺纹的牙型和基本尺寸版次')
            return out
        if ref is None and 'size' in item:
            issues.append('请确认本件采用的牙型标准')
            return out
        if 'size' not in item and ('series_standard' in item or _edition(ref)==_edition(DIMENSIONS)):
            raise ValueError('按基本尺寸和螺距系列核对时需给出螺纹代号 size')
        d = None
        if 'size' in item:
            ref_series = item.get('series_standard')
            if ref_series is None and _edition(ref) == _edition(DIMENSIONS):
                ref_series = SERIES
            if ref_series is not None and _edition(ref_series) == _edition(SERIES):
                ref_series = SERIES
            parsed = screen(item['size'], member, ref_series)
            issues.extend(parsed['issues'])
            # A listed, purpose-specific pitch can be checked geometrically.
            # Preserve the application alert without accepting other conflicts.
            if issues and not (parsed.get('status')=='specific_use' and len(issues)==1):
                return out
            if p is not None and abs(parsed['pitch']-p) > 1.e-9:
                issues.append('螺距与螺纹代号不一致，核对导程、线数和螺距')
                return out
            d, p = parsed['diameter'], parsed['pitch']
            out['series_standard'] = ref_series
        if p is None:
            raise ValueError('缺少螺距')
        values = _metric(p, member, kind=='design', d)
        if ref:
            out['standard'] = PROFILE if _edition(ref)==_edition(PROFILE) else DIMENSIONS
        if d is not None and any(x<=0 for x in values.values()):
            issues.append('核实公称直径与螺距')
            return out
    if not all(isfinite(x) for x in values.values()):
        raise ValueError('超出计算范围')
    out['values'] = {k:round(v, 9) for k,v in values.items()}
    if 'size' in item and _edition(ref) == _edition(DIMENSIONS):
        out['diameters_mm'] = {k:round(v, 3) for k,v in values.items()
                               if k in ('d','D','D1','D2','d2','d3')}
    expected = item.get('compare', {})
    if not isinstance(expected, dict):
        raise ValueError('compare 需要按量名提供数值')
    step = _positive(item.get('display_step', .001))
    for key, value in expected.items():
        if key not in values:
            if key in ('d1','d3','D1'):
                issues.append('小径代号 '+key+' 与牙型或内外螺纹不符，区分 d1、d3 和 D1')
            elif key in ('pilot','tap_drill','bore'):
                issues.append('加工底孔应另查孔向导和成品孔，不能用牙型小径代替')
            else:
                issues.append('未定义的牙型尺寸 '+key)
            continue
        angle=key.endswith('_deg')
        actual=0. if angle and type(value) in (int,float) and value==0 else _positive(value)
        tolerance = 1.e-9 if angle or key in ('P','D','d') else step/2+1.e-9
        if abs(values[key]-actual) > tolerance:
            other = {'major_truncation':'major_flat','major_flat':'major_truncation',
                     'minor_truncation':'minor_flat','minor_flat':'minor_truncation'}.get(key)
            if other in values and abs(values[other]-actual)<=tolerance:
                issues.append(key+' 的值来自 '+other+'，区分轴向平宽和径向削平高度')
            else:
                issues.append(key+' 与牙型计算不符')
    return out


def review(items):
    if not isinstance(items, list):
        raise ValueError('profile_checks 应为列表')
    return [dict(id=item.get('id',i), **check(item)) for i,item in enumerate(items,1)]
