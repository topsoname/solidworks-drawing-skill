"""First-angle base views. Coordinates on paper are millimetres, Y positive upwards."""
from math import dist, isfinite

BASE = 'RFLBUD'


def centered(row, below, above):
    """Place U and D on F's projector without moving an auxiliary or a section."""
    xf, yf = row['F']
    if not below < yf < above:
        raise ValueError('仰视须在主视上方，俯视须在下方')
    return dict(row, U=[xf, below], D=[xf, above])


def validate(matrices, centers, sheet, tol_mm=.02):
    """Test orientation and true projection alignment, allowing an off-centre origin.

    The named front view may itself be rotated. Transform columns give the
    model vectors seen towards paper right, paper up and the observer.
    View centres determine order only. Alignment is tested at a shared
    physical point and along the whole common model direction.
    """
    if len(sheet) < 5 or sheet[4] != 1 or not (sheet[2] > 0 and sheet[3] > 0):
        raise ValueError('基本视图要求第一角图纸及有效比例')
    scale = sheet[2] / sheet[3]
    if not isfinite(scale) or scale <= 0:
        raise ValueError('图纸比例无效')
    for k in BASE:
        a = matrices.get(k, ())
        p = centers.get(k, ())
        if (len(a) < 13 or len(p) < 2 or not all(map(isfinite, (*a[:13], *p[:2])))
                or a[12] <= 0 or abs(a[12] / scale - 1) > 1e-6):
            raise ValueError(f'基本视图 {k} 缺失、变换或比例不符')
    x, y, z = [matrices['F'][i:9:3] for i in range(3)]
    nx, ny, nz = [tuple(-q for q in v) for v in (x, y, z)]
    cross = [x[i-2]*y[i-1] - x[i-1]*y[i-2] for i in range(3)]
    if max(abs(dist(v, (0., 0., 0.)) - 1) for v in (x, y, z)) > 1e-6 or dist(cross, z) > 1e-6:
        raise ValueError('主视图坐标系无效')
    expected = dict(R=(nz, y, x), L=(z, y, nx), B=(nx, y, nz),
                    U=(x, nz, y), D=(x, z, ny))
    front = matrices['F']
    for k, axes in expected.items():
        a = matrices[k]
        if any(dist(a[j:9:3], axis) > 1e-6 for j, axis in enumerate(axes)):
            raise ValueError(f'基本视图 {k} 投影方向或旋转不符')
        i = 9 if k in 'UD' else 10
        if abs(a[i] - front[i]) * 1000 > tol_mm:
            raise ValueError(f'基本视图 {k} 未与主视图共用投影坐标')
    if (any(centers[a][0] >= centers[b][0] for a, b in zip('RFL', 'FLB'))
            or not centers['U'][1] < centers['F'][1] < centers['D'][1]):
        raise ValueError('基本视图排列与第一角投影不符')


def place(views, targets, center_m, sheet, vec, project):
    """Place a new set once after sheet scale settles, before attaching annotations."""
    for k, v in views.items():
        x, y = targets[k]
        px, py = project(v.ModelToViewTransform.ArrayData, center_m)[:2]
        if dist((px, py), (x, y)) > .001:
            ox, oy = v.Position[:2]
            v.Position = vec([ox + (x-px)/1000., oy + (y-py)/1000.])
    actual = {k: views[k].ModelToViewTransform.ArrayData for k in BASE}
    centers = {k: project(a, center_m)[:2] for k, a in actual.items()}
    validate(actual, centers, sheet)
    if any(dist(p, targets[k]) > .02 for k, p in centers.items()):
        raise ValueError('实际投影位置偏离图幅方案')
