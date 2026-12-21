"""Linear statistical spread with explicit correlation and one-sided sigma multiples."""
from fractions import Fraction
from math import isqrt

from process_chain import fields, fmt, identifier, number, pair, require


def _positive_semidefinite(matrix):
    """Exact symmetric elimination. A zero diagonal permits only a zero residual row."""
    for i, row in enumerate(matrix):
        pivot = row[i]
        require(pivot >= 0, '相关矩阵非半正定')
        if not pivot:
            require(not any(row[i+1:]), '相关矩阵非半正定')
            continue
        for j in range(i+1, len(row)):
            if row[j]:
                for k in range(j, len(row)):
                    matrix[j][k] -= row[j]*row[k]/pivot


def _correlations(names, items):
    require(isinstance(items, list), '需逐对提供相关系数')
    index = {name: i for i, name in enumerate(names)}
    n = len(index)
    require(len(items) == n*(n-1)//2, '相关系数需覆盖每一对不同的组成环')
    matrix = [[Fraction(i == j) for j in range(n)] for i in range(n)]
    result = {}
    for row in items:
        require(isinstance(row, list) and len(row) == 3, '需给出 [量名, 量名, 相关系数]')
        x, y = identifier(row[0]), identifier(row[1])
        require(x in index and y in index and x != y, '相关量名不匹配或重复引用自身')
        i, j = sorted((index[x], index[y]))
        a, b = names[i], names[j]
        rho = number(row[2])
        require(-1 <= rho <= 1 and (a, b) not in result, '相关系数越界或重复')
        result[a, b] = matrix[i][j] = rho
    _positive_semidefinite(matrix)
    return result


def _root(value):
    """Return exact square roots or enclosing decimals with at least 12 places."""
    a, b = value.numerator, value.denominator
    p, q = isqrt(a), isqrt(b)
    if p*p == a and q*q == b:
        v = Fraction(p, q)
        return v, v
    scale = 10**max(12, 12+(len(str(b))-len(str(a)))//2)
    low = isqrt(a*scale**2//b)
    return Fraction(low, scale), Fraction(low+1, scale)


def estimate(coefficients, spec):
    """Do not infer a distribution, independence or any guaranteed manufacturing limit."""
    fields(spec, ('variables', 'half_width_sigma'), ('independent', 'correlations'))
    variables = spec['variables']
    require(isinstance(variables, dict) and set(variables) == set(coefficients),
            '统计量与合并后的组成环不匹配')
    multiple = number(spec['half_width_sigma'])
    require(multiple > 0, '需明确单侧标准差倍数')
    require(('independent' in spec) != ('correlations' in spec), '需明确独立或给出完整的相关系数')
    if 'independent' in spec:
        require(spec['independent'] is True, '独立假设未确认')
        rho = {}
    else:
        rho = _correlations(list(coefficients), spec['correlations'])
    mean, factors = Fraction(0), {}
    for key, k in coefficients.items():
        fields(variables[key], ('mean', 'sigma'))
        mean += k*number(variables[key]['mean'])
        sigma = number(variables[key]['sigma'])
        require(sigma >= 0, f'{key} 标准差不能为负')
        factors[key] = k*sigma
    variance = sum(v*v for v in factors.values())
    variance += sum(2*r*factors[a]*factors[b] for (a, b), r in rho.items())
    require(variance >= 0, '封闭环方差不能为负')
    lower, upper = _root(variance)
    return dict(mean=fmt(mean), variance=fmt(variance), sigma_bounds=pair((lower, upper)),
                half_width_sigma=fmt(multiple), full_width_sigma=fmt(2*multiple),
                relation='independent' if 'independent' in spec else 'correlations',
                interval=pair((mean-multiple*upper, mean+multiple*upper)),
                rounded_outward=lower != upper, guaranteed=False)
