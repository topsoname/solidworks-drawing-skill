"""Internal through tapers cut from a complete pilot. Lengths in mm, angles in degrees."""
from fractions import Fraction
from math import atan, ceil, degrees, floor

from process_chain import bounds, fields, fmt, identifier, pair, require
from process_point import _cot_half


def enclose(interval):
    """Human-readable enclosure. Compare the original rationals, never rounded angles."""
    scale = 10**12
    return pair((Fraction(floor(interval[0]*scale), scale), Fraction(ceil(interval[1]*scale), scale)))


def slopes(large, small, length):
    require(large[0] > small[1] > 0 and length[0] > 0, '大小端直径可能倒置或锥长无效')
    return ((large[0]-small[1])/(2*length[1]), (large[1]-small[0])/(2*length[0]))


def angles(slope, specification):
    """Enforce the caller's convention using monotonicity and enclosed cotangents."""
    fields(specification, ('kind', 'limits_deg'))
    kind = specification['kind']
    require(kind in ('half', 'included'), '必须区分母线对轴线的半角和两母线的全锥角')
    lo, hi = bounds(specification['limits_deg'], True)
    factor = 2 if kind == 'half' else 1
    require(factor*hi < 180, '内锥角范围无效')
    a, b = slope
    require(a > 0 and a <= b, '锥度方向错误')
    # For a lower angle limit the smaller cotangent gives the stricter test.
    require(a*_cot_half(factor*lo)[0] >= 1 and b*_cot_half(factor*hi)[1] <= 1,
            '半角或全锥角超出约定范围，需复核角度定义及大小端')
    half = [degrees(atan(x)) for x in slope]
    return dict(kind=kind, limits_deg=pair((lo, hi)), radial_slope=enclose(slope),
                diameter_taper=enclose((2*a, 2*b)), approx_half_deg=half,
                approx_included_deg=[2*x for x in half])


def cut(state, step, planes, spans):
    from process_route import _allowance
    fields(step, ('method', 'feature', 'entry', 'exit', 'large_diameter', 'small_diameter',
                  'angle', 'max_offset'), ('allowance',))
    key = identifier(step['feature'])
    old = state.get(key, {})
    require(old.get('kind') == 'hole' and old.get('end') == 'through'
            and set(old) == {'kind', 'entry', 'xy', 'diameter', 'end'}
            and all(k == key or o['kind'] == 'plane' for k, o in state.items()),
            '锥镗需要已定位的单层直通底孔和完整平板')
    entry, exit_ = identifier(step['entry']), identifier(step['exit'])
    require(entry != exit_ and entry in spans and exit_ in spans
            and planes[entry][1] == planes[exit_][1] and old['entry'] in (entry, exit_),
            '锥孔大小端须对应已给间距的两个相对端面')
    large, small = (bounds(step[k], True) for k in ('large_diameter', 'small_diameter'))
    angle = angles(slopes(large, small, spans[entry]), step['angle'])
    limits = _allowance(old['diameter'], [fmt(small[0]), fmt(large[1])], step, True)
    state[key] = dict(kind='taper', entry=entry, exit=exit_, end='through', xy=old['xy'],
                      large_diameter=pair(large), small_diameter=pair(small),
                      length=pair(spans[entry]), angle=dict(kind=angle['kind'], limits_deg=angle['limits_deg']))
    return dict(**limits, angles=angle, position_verified=False)
