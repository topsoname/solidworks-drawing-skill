"""Read-only profile projections of straight extrusions with circular transitions."""
from math import isclose

from process_blank_load import totals
from process_blank_profile import planar, profiles
from process_chain import require
from process_compare import AXES, EPS, _read
from process_projection import frames
from process_virtual_sharp import analyze


def _limits(basis, envelope):
    return [sorted(v*(1 if d[0] == '+' else -1) for v in envelope[d[1]]) for d in basis[:2]]


def _oriented(row, basis):
    axes = tuple(AXES.index(d[1]) for d in basis[:2])
    return [[v if d[0] == '+' else -v for v, d in zip(pt, basis)]
            for pt in planar(row, axes)]


def _same(a, b, tolerance):
    if isinstance(a, dict):
        return (isinstance(b, dict) and a.keys() == b.keys()
                and all(_same(a[k], b[k], tolerance) for k in a))
    if isinstance(a, list):
        return (isinstance(b, list) and len(a) == len(b)
                and all(_same(x, y, tolerance) for x, y in zip(a, b)))
    if type(a) in (float, int):
        return type(b) in (float, int) and abs(a-b) <= tolerance
    return a == b


def measure(targets, points, basis, envelope, areas, level, tolerance=EPS):
    # Reuse closed-loop integration only. No cutting station or load is inferred.
    rings = [dict(t, source='blank' if t['outer'] else 'prior') for t in targets]
    area = totals(rings, points, tolerance)['net_area']
    require(all(isclose(area, a, abs_tol=.0001, rel_tol=1e-6) for a in areas),
            '实边围成的净面积与端面不符')
    return analyze(targets, points, _limits(basis, envelope), level)


def resolve(report, info, setup, level):
    basis = list(frames(setup)['F'])
    normal = basis[2]
    env = info['envelope']
    lo, hi = env[normal[1]]
    front, back, _, _, areas = profiles(report, normal, env, {})
    targets = {k: [dict(t, role=name, mark=False) for name, t in sorted(table.items())]
               for k, table in (('F', front), ('B', back))}
    readings = []
    for rows in targets.values():
        points = {t['role']: _oriented(t, basis) for t in rows}
        readings.append(measure(rows, points, basis, env, areas, level))
    require(_same(*readings, EPS), '正背面构造点、孔心或来源不一致')
    result = dict(status='review_only', released=False, units='mm', basis=basis,
                  source={k: info[k] for k in ('config', 'model_digest', 'geometry_signature')},
                  level_direction=level, thickness_mm=round(hi-lo, 6), net_area_mm2=areas[0],
                  walls={t['role']: dict(front=t['panel_faces'], back=back[t['role']]['panel_faces'])
                         for t in targets['F']}, **readings[0])
    return result, targets, areas


def _info(report):
    info = _read(report)[0]
    require(not info['source_issues'], '轮廓来源有未解决的读回问题')
    return info


def project(report, setup, level=None):
    return resolve(report, _info(report), setup, level)[0]


def plan(report, setup, analysis, *, six=False):
    info = _info(report)
    require(resolve(report, info, setup, analysis['level_direction'])[0] == analysis,
            '轮廓投影计划与模型或方向不一致')
    keys = list(frames(setup)) if six else ['F', 'R', 'U', 'B']
    return dict(stage='PROFILE', profile='contour', status='review_only', released=False,
                fixture=dict(setup_view=dict(setup)), view_from={}, outgoing={}, groups=[],
                plate_profile='R', geometry=dict(after=info),
                contour_views=dict(views=keys, expected=analysis))
