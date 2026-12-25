"""Small exact minimax problems for heights in one stated measurement direction."""
from fractions import Fraction

from process_chain import fmt, require


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _inverse(columns):
    """Invert the three- or four-column basis with rational pivots."""
    size = len(columns)
    matrix = [list(row) + [Fraction(i == j) for j in range(size)]
              for i, row in enumerate(zip(*columns))]
    for j in range(size):
        pivot = next((i for i in range(j, size) if matrix[i][j]), None)
        require(pivot is not None, '测点不能确定支承方向')
        matrix[j], matrix[pivot] = matrix[pivot], matrix[j]
        matrix[j] = [x/matrix[j][j] for x in matrix[j]]
        for i in range(size):
            if i != j and matrix[i][j]:
                matrix[i] = [x-matrix[i][j]*y for x, y in zip(matrix[i], matrix[j])]
    return [row[size:] for row in matrix]


def _basis(points):
    # Weights on each side start at one on point zero and zero elsewhere.
    # Two distinct abscissae (or three non-collinear locations) are needed.
    basis = [0, 1, 2]
    if len(points[0]) == 3:
        x, y, _ = points[0]
        u, v, _ = points[1]
        k = next((i for i, (p, q, _) in enumerate(points)
                  if (u-x)*(q-y) != (v-y)*(p-x)), None)
        require(k is not None, '面测点共线，只能说明一条线')
        basis.append(2*k)
    return basis


def minimum(points):
    """Minimize max(z - a·x) - min(z - a·x) over slopes a.

    The dual places unit nonnegative weights on the upper and lower
    supports with the same projected centroid. This proves the width
    cannot be reduced by tilting the reference. Bland's pivot rule also
    handles ties and exactly coplanar samples.
    """
    require(len(points) >= 3 and len(points[0]) in (2, 3) and
            len(points) > len(points[0]) and all(len(p) == len(points[0]) for p in points),
            '一条线至少需三个测点，一个面至少需四个测点')
    points = [tuple(map(Fraction, point)) for point in points]
    require(len({p[:-1] for p in points}) == len(points), '测点位置重复，需先核对重复测量')
    basis = _basis(points)
    columns, costs = [], []
    for *xy, z in points:
        columns.extend([(Fraction(1), Fraction(0), *xy),
                        (Fraction(0), Fraction(1), *(-x for x in xy))])
        costs.extend([z, -z])
    while True:
        inverse = _inverse([columns[i] for i in basis])
        weights = [row[0]+row[1] for row in inverse]
        prices = [_dot([costs[i] for i in basis], c) for c in zip(*inverse)]
        enter = next((i for i, col in enumerate(columns)
                      if costs[i] > _dot(col, prices)), None)
        if enter is None:
            break
        rates = [_dot(row, columns[enter]) for row in inverse]
        _, _, leave = min((weights[j]/rate, basis[j], j)
                          for j, rate in enumerate(rates) if rate > 0)
        basis[leave] = enter
    slopes = prices[2:]
    projected = [p[-1]-_dot(slopes, p[:-1]) for p in points]
    low, high = min(projected), max(projected)
    width = high-low
    require(all(w >= 0 for w in weights) and width == _dot(weights, [costs[i] for i in basis]),
            '包容范围与支承点不一致')
    supports = [dict(index=i//2, side='upper' if i % 2 == 0 else 'lower', weight=fmt(w))
                for i, w in sorted(zip(basis, weights)) if w > 0]
    return width, dict(slopes=[fmt(x) for x in slopes], intercepts=[fmt(low), fmt(high)],
                       supports=supports, minimum_indices=[i for i, x in enumerate(projected) if x == low],
                       maximum_indices=[i for i, x in enumerate(projected) if x == high])


def referenced(points, indices, diagonal):
    """Two prescribed horizontal segments fix the orientation of a plane."""
    n = 4 if diagonal else 3
    require(isinstance(indices, list) and len(indices) == n and
            all(type(i) is int and 0 <= i < len(points) for i in indices) and len(set(indices)) == n,
            '请给出互不重复的测点序号，从 0 起算')
    a, b, c, d = (points[i] for i in (indices if diagonal else [*indices, indices[0]]))
    u, v, h = [x-y for x, y in zip(a, b)]
    r, s, k = [x-y for x, y in zip(c, d)]
    if diagonal:
        require(all(a[i]+b[i] == c[i]+d[i] for i in (0, 1)) and u*u+v*v == r*r+s*s,
                '两对测点须分别位于同一矩形的对角')
    det = u*s-v*r
    require(det, '选定的基准点共线')
    m, n = (h*s-v*k)/det, (u*k-h*r)/det
    ordinates = [z-m*x-n*y for x, y, z in points]
    low, high = min(ordinates), max(ordinates)
    return high-low, dict(indices=list(indices), slopes=[fmt(m), fmt(n)],
                          intercepts=[fmt(low), fmt(high)],
                          minimum_indices=[i for i, z in enumerate(ordinates) if z == low],
                          maximum_indices=[i for i, z in enumerate(ordinates) if z == high])
