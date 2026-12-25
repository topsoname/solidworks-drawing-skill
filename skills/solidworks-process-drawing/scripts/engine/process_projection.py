"""First-angle views for setups aligned with the three part axes."""
from math import atan2, isfinite

if __package__:
    from .process_chain import fields, require
else:
    from process_chain import fields, require


DIRECTIONS = {'+Z': 'F', '-Z': 'B', '+X': 'R', '-X': 'L', '+Y': 'U', '-Y': 'D'}


def _negative(axis):
    return ('-' if axis[0] == '+' else '+') + axis[1]


def vector(axis):
    return tuple((1 if axis[0] == '+' else -1) if d == axis[1] else 0 for d in 'XYZ')


def frames(setup=None):
    """Each basis gives model directions for paper right, paper up and viewer."""
    if setup is None:
        setup = dict(front='+Z', up='+Y')
    fields(setup, ('front', 'up'))
    front, up = setup['front'], setup['up']
    require(all(isinstance(v, str) and v in DIRECTIONS for v in (front, up))
            and front[1] != up[1], '主视方向与图上方必须对应两条正交的模型轴向')
    u, f = vector(up), vector(front)
    right = next(v for v in DIRECTIONS if vector(v) == (
        u[1]*f[2]-u[2]*f[1], u[2]*f[0]-u[0]*f[2], u[0]*f[1]-u[1]*f[0]))
    left, down, back = map(_negative, (right, up, front))
    return dict(F=(right, up, front), R=(back, up, right), U=(right, back, up),
                B=(left, up, back), L=(front, up, left), D=(right, front, down))


def orientation(key, matrix, basis):
    require(len(matrix) == 16 and all(isfinite(n) for n in matrix) and matrix[12] > 0,
            '工序视图变换无效')
    for col, direction in enumerate(basis):
        expected = vector(direction)
        require(all(abs(matrix[3*i+col]-expected[i]) < 1e-7 for i in range(3)),
                f'{key} 的图面正向或视向与本序装夹不符')


def correction(matrix, basis):
    """Rotate the model's requested paper-right vector onto positive sheet X."""
    require(len(matrix) == 16 and all(isfinite(n) for n in matrix) and matrix[12] > 0,
            '工序视图变换无效')
    require(all(abs(matrix[3*i+2]-v) < 1e-7 for i, v in enumerate(vector(basis[2]))),
            '原生投影没有朝向指定装夹端面')
    right = vector(basis[0])
    x, y = (sum(matrix[3*i+j]*v for i, v in enumerate(right)) for j in (0, 1))
    require(abs(x*x+y*y-1) < 1e-7, '视图平面基向量无效')
    return atan2(-y, x)
