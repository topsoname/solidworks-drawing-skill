"""Exact signed worst-case chains for independent closed ranges in one direction (mm)."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import ceil, floor, isqrt


_PI_LO = Fraction(3141592653589793238462643383279, 10**30)
PI_INTERVAL = _PI_LO, _PI_LO + Fraction(1, 10**30)


def require(condition, why):
    if not condition:
        raise ValueError(why)


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), '需要对象')
    missing = set(required).difference(obj)
    extra = set(obj).difference(required, optional)
    require(not missing, f'缺项 {sorted(missing)}')
    require(not extra, f'未识别字段 {sorted(extra)}')


def identifier(value):
    require(isinstance(value, str) and value and value.strip() == value, '需要无首尾空格的非空标识')
    return value


def number(value):
    require(type(value) in (int, float, str, Decimal), '需要有限十进制数')
    try:
        raw = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('需要有限十进制数') from None
    require(raw.is_finite() and -18 <= raw.as_tuple().exponent <= 18
            and len(raw.as_tuple().digits) <= 36, '数值超出支持精度')
    return Fraction(raw)


def fmt(value):
    """Emit exact decimal text whenever possible. Never round a limit outward."""
    value = Fraction(value)
    d = value.denominator
    for factor in (2, 5):
        while d % factor == 0:
            d //= factor
    if d != 1:
        return str(value)
    integer, residue = divmod(abs(value.numerator), value.denominator)
    text = ('-' if value < 0 else '') + str(integer)
    if residue:
        text += '.'
    while residue:
        digit, residue = divmod(10 * residue, value.denominator)
        text += str(digit)
    return text


def bounds(values, positive=False):
    require(isinstance(values, (tuple, list)) and len(values) == 2, '需要上下限 [最小值, 最大值]')
    lo, hi = map(number, values)
    require(lo <= hi and (not positive or lo > 0), '上下限顺序或尺寸符号错误')
    return lo, hi


def pair(limits):
    return [fmt(x) for x in limits]


def sqrt_interval(value):
    """Return exact square roots or enclosing decimals with at least 12 places."""
    require(value >= 0, '负数不能求实平方根')
    a, b = value.numerator, value.denominator
    p, q = isqrt(a), isqrt(b)
    if p*p == a and q*q == b:
        v = Fraction(p, q)
        return v, v
    scale = 10**max(12, 12+(len(str(b))-len(str(a)))//2)
    low = isqrt(a*scale**2//b)
    return Fraction(low, scale), Fraction(low+1, scale)


def interval_add(a, b):
    return a[0]+b[0], a[1]+b[1]


def interval_sub(a, b):
    return a[0]-b[1], a[1]-b[0]


def interval_mul(a, b):
    values = [x*y for x in a for y in b]
    return min(values), max(values)


def difference(end, start, sign=1):
    """Subtract two signed station expressions, cancelling shared physical links."""
    terms = {k: sign*(end.get(k, 0)-start.get(k, 0)) for k in dict.fromkeys((*end, *start))}
    return {k: v for k, v in terms.items() if v}


def spread(coefficients, ranges):
    lo = hi = Fraction(0)
    for name, k in coefficients.items():
        x, y = ranges[name]
        lo += min(k*x, k*y)
        hi += max(k*x, k*y)
    return lo, hi


def links(data):
    require(isinstance(data['terms'], list) and data['terms'], '尺寸链为空')
    require(isinstance(data['ranges'], dict), '缺少已知环的上下限')
    coefficients = {}
    for item in data['terms']:
        require(isinstance(item, list) and len(item) == 2, '每项需要 [量名, 有符号系数]')
        name, k = identifier(item[0]), number(item[1])
        require(k != 0, '单项系数不能为零')
        # A shared measurement is one unknown, even if used on both sides of a step.
        coefficients[name] = coefficients.get(name, 0) + k
    ranges = {identifier(n): bounds(v) for n, v in data['ranges'].items()}
    return coefficients, ranges


def inverse(k, other, target):
    """Intervals for which all, or at least one, realization can meet the target."""
    require(k, '待求环合并后系数为零')
    lo, hi = other
    tlo, thi = target
    start, stop = tlo-lo, thi-hi
    guaranteed = sorted((start/k, stop/k)) if start <= stop else None
    possible = sorted(((tlo-hi)/k, (thi-lo)/k))
    return guaranteed, possible


def chain(data, *, evaluate=spread):
    """Evaluate the closing link or solve one component to guarantee the whole target."""
    fields(data, ('terms',), ('ranges', 'target', 'solve', 'increment', 'statistics', 'reported', 'definitions', 'machining'))
    require('ranges' in data or 'statistics' in data, '缺少组成环上下限或独立的统计输入')
    coefficients, ranges = links({'ranges': {}, **data})
    unknown = identifier(data['solve']) if 'solve' in data else None
    require(unknown is not None or 'machining' not in data, '加工公差检查须先指定反算的工序尺寸')
    result = {}
    if 'definitions' in data:
        from process_chain_expand import expand
        require(evaluate is spread, '已约束的关联尺寸须在原模型内处理')
        coefficients, result['expansion'] = expand(coefficients, data['definitions'], ranges, unknown)
    result['coefficients'] = {n: fmt(v) for n, v in coefficients.items()}
    if 'statistics' in data:
        from process_statistics import estimate
        require(unknown is None, '统计区间不能用于保证极限的反算')
        result['statistics'] = estimate(coefficients, data['statistics'], target=data.get('target'))
        if 'ranges' not in data:
            require(not {'target', 'increment', 'reported'}.intersection(data), '只有统计量不能核定极限')
            return dict(result, status='estimate_only', released=False)
    increment = None
    if 'increment' in data:
        increment = number(data['increment'])
        require(unknown is not None and increment > 0, '取整步距仅用于反算且须为正值')
    if unknown:
        require(unknown in coefficients and unknown not in ranges and 'target' in data,
                '反算要有目标区间和一个未给定的组成环')
        k = coefficients.pop(unknown)
        require(k, '待求环合并后系数为零')
    require(set(ranges) == set(coefficients), '已知量与组成环未逐一匹配')
    from process_chain_review import compare, margins
    span = evaluate(coefficients, ranges)
    lo, hi = span
    target = None
    if 'target' in data:
        target = bounds(data['target'])
        tlo, thi = target
        result['target'] = pair((tlo, thi))
        result['budget'] = fmt((thi - tlo) - (hi - lo))

    continuous = markable = None

    def finish():
        if continuous is not None:
            # Budget is a closing-link width. The solved dimension may enter
            # with a multiplier, and the drawing increment can shrink it again.
            result['component_width'] = fmt(continuous[1] - continuous[0])
            if markable is not None:
                result['display_width'] = fmt(markable[1] - markable[0])
            if markable is not None and markable[0] == markable[1] and 'machining' not in data:
                from process_work_band import check
                notice = check({}, continuous, markable)
                # A nominal setting can be a single value. No capability data
                # were supplied, so keep mathematical feasibility separate.
                result['width_notice'] = dict(code=notice['code'], reason=notice['reason'])
        if 'machining' in data:
            from process_work_band import check
            work = check(data['machining'], continuous, markable)
            result['machining'] = work
            if work['status'] == 'hold':
                result['status'] = 'hold'
        if 'reported' in data:
            return compare(data['reported'], result, span, target, k if unknown else None, increment,
                           coefficients=coefficients, ranges=ranges, independent=evaluate is spread)
        return result

    if unknown:
        permit, _ = inverse(k, span, target)
        continuous = permit
        result.update(solve=unknown, other_links=pair((lo, hi)), feasible=permit is not None)
        if permit is None:
            result['reason'] = '其余组成环的变动范围已超出目标宽度'
            return finish()
        result['permitted'] = pair(permit)
        if increment is not None:
            # Choose only values fully contained in the interval, including negative offsets.
            a, b = ceil(permit[0]/increment)*increment, floor(permit[1]/increment)*increment
            result.update(increment=fmt(increment), feasible=a <= b)
            if a > b:
                result['reason'] = '当前步距下没有满足极限要求的数值'
                return finish()
            permit = (a, b)
            result['on_grid'] = pair(permit)
        markable = permit
        # The solved variable is independent of the already closed terms.
        a, b = (k*x for x in permit)
        lo, hi = lo+min(a, b), hi+max(a, b)
    result['closed'] = pair((lo, hi))
    if target is not None:
        result.update(margins((lo, hi), target))
    return finish()
