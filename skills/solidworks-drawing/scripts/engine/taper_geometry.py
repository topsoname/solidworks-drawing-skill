"""Independent axial checks for a single slope and a right circular cone.

Use the distance along a datum or axis between two real stations. Never infer
a drawing tolerance, a taper series, a machining method or the intent of a
tip from the geometry. Input distances are millimetres, angles are degrees.
"""
from fractions import Fraction
from math import atan, degrees, hypot, isfinite, pi, radians, sqrt, tan
from unicodedata import normalize

CONE = 'GB/T 15754-2025'
SERIES = 'GB/T 157-2025'


def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def _number(v):
    _require(type(v) in (int, float) and isfinite(v) and v >= 0, '需要有限的非负实数')
    return float(v)


def _rate(value):
    if isinstance(value, str):
        s = normalize('NFKC', value.strip()).replace('∶', ':')
        parts = s.replace('/', ':').split(':')
        _require(len(parts) == 2 and len(s) <= 60 and all(
            x.strip().replace('.', '', 1).isdecimal() for x in parts), '请按正数之比提供斜度或锥度')
        n, d = map(Fraction, parts)
        _require(n > 0 and d > 0, '比值必须大于零')
        return float(n/d)
    f = _number(value)
    _require(f > 0, '比值必须大于零')
    return f


def _label(rate):
    # Do not turn a rounded measurement into the nearest preferred series.
    f = Fraction(rate).limit_denominator(10000)
    if f > 0 and abs(float(f)-rate) <= rate*1.e-10:
        return f'{f.numerator}:{f.denominator}'


def check(row):
    """Computable values remain separate from the original conflicting data.

    Cones use diameters (or explicitly declared radii) and the full angle.
    A slope uses two heights from the same flat datum and one flank angle.
    At most one ordinate may be unknown. The narrow end must be established
    independently when recovering a missing ordinate.
    """
    _require(isinstance(row, dict), '请提供一条结构数据')
    kind = row.get('kind')
    _require(kind in ('cone', 'slope'), '请区分单边斜度和圆锥锥度')
    names = set(row).intersection(('diameters','radii','heights'))
    _require(len(names) == 1 and ('heights' in names) == (kind == 'slope'),
             '单斜面要求两站同基面的高度，圆锥要求两站直径或半径')
    unit = names.pop()
    _require(not set(row).difference(('kind','id','length',unit,'ratio','angle_deg',
            'narrow_at','standard','angle_step_deg','size_step')), '有未能核对的输入字段')
    length = _number(row['length'])
    _require(length > 0, '轴向或基准方向距离须大于零')
    ends = row[unit]
    _require(isinstance(ends, (list,tuple)) and len(ends) == 2 and ends.count(None) <= 1,
             '须确定两个位置，至多缺一个端部尺寸')
    scale = 2 if unit == 'radii' else 1
    values = [None if x is None else _number(x)*scale for x in ends]
    _require(all(x is None or isfinite(x) for x in values), '端部数据超出范围')
    group = 'diameters' if kind == 'cone' else 'heights'
    a = 2 if kind == 'cone' else 1
    narrow = row.get('narrow_at')
    _require(narrow in (None,'start','end'), '小端应指明在起点还是终点')
    step = _number(row.get('size_step', 0.))*scale
    _require(isfinite(step), '分辨率超出范围')
    _require(not step or None not in values, '反求端部尺寸时需要确切的已知尺寸')
    err = _number(row.get('angle_step_deg', 0.))*.5
    angle = _number(row['angle_deg']) if 'angle_deg' in row else None
    _require(not err or angle is not None, '角度舍入步长需要对应的角度')
    ratio = _rate(row['ratio']) if 'ratio' in row else None
    issues = []
    ref = row.get('standard')
    if ref is not None and (a != 2 or ref not in (CONE,SERIES)):
        issues.append('请核实引用的制式与适用对象，仅按几何关系复算')
    intervals = []
    if angle is not None:
        _require(0 < angle-err <= angle+err < 90*a, '角度必须在该结构的有效范围内')
        intervals.append((a*tan(radians((angle-err)/a)), a*tan(radians((angle+err)/a))))
    if ratio is not None:
        intervals.append((ratio,ratio))
    def compatible(lo, hi):
        return lo <= hi + max(abs(lo),abs(hi))*1.e-10
    def mismatch():
        return intervals and not compatible(max(x for x,y in intervals), min(y for x,y in intervals))
    result = dict(kind=kind, length=length, issues=issues)
    # The computed ratio below can differ from the supplied inscription.
    # Keep the original numbers and units available to the local reviewer.
    if ratio is not None or angle is not None:
        result['given']={unit:list(ends), **{k:row[k] for k in
                ('length','ratio','angle_deg','narrow_at','angle_step_deg','size_step') if k in row}}
    labels_disagree = mismatch()
    if labels_disagree:
        issues.append('标注角度与比值不相容，请区分全锥角和半角' if a==2 else '倾角与斜度不相容')
    if None in values:
        _require(narrow and intervals, '反求一端必须有大小端方向及角度或比值')
        if issues:
            return result
        if ratio is None and err:
            issues.append('舍入角度无法确定唯一的端部尺寸')
            return result
        missing = values.index(None)
        dx = length * (ratio or intervals[0][0])
        values[missing] = values[1-missing] + (-dx if missing == int(narrow=='end') else dx)
        _require(isfinite(values[missing]) and values[missing] >= 0, '反求的端部尺寸为负或越界')
        result['derived'] = 'end' if missing == 1 else 'start'
    d = abs(values[0]-values[1])
    result[group] = values
    if d <= step:
        issues.append('两端没有可分辨的差值，无法确定斜向')
        return result
    rate = d/length
    _require(isfinite(rate) and rate>0, '计算比值超出范围')
    direction = 'start' if values[0] < values[1] else 'end'
    if narrow and narrow != direction:
        issues.append('符号方向与实测小端相反')
    # Both ordinates may have been rounded by half a display increment.
    intervals.append(((d-step)/length,(d+step)/length))
    if mismatch() and not labels_disagree:
        issues.append('两站直径、轴向距离和锥度或锥角不相容' if a == 2 else
                      '两站高度、水平距离和斜度或倾角不相容')
        if not step and not err and len(issues)==1:
            # Diagnose the conflicting constraint without selecting a new design.
            k=ratio if ratio is not None else intervals[0][0]
            delta=length*k*(1 if direction=='start' else -1)
            if isfinite(delta) and isfinite(d/k):
                checks={'unit':unit, 'length_from_ends':d/k, 'review_only':True}
                for name,v in (('end_from_start',values[0]+delta),
                               ('start_from_end',values[1]-delta)):
                    if isfinite(v) and v>=0:checks[name]=v/scale
                result['alternatives']=checks
    result.update(narrow_at=direction,rate=rate,ratio=_label(rate),
                  angle_deg=a*degrees(atan(rate/a)))
    if a == 2:
        result.update(half_angle_deg=result['angle_deg']/2,flank_rate=rate/2)
    return result


def review(rows):
    _require(isinstance(rows, (list,tuple)), '锥度复核需要逐项提供数据')
    reports = []
    seen=set()
    for i,row in enumerate(rows,1):
        report = check(row)
        name=row.get('id',i)
        _require((type(name) is int or isinstance(name,str) and name.strip()) and
                 name not in seen, '斜面或锥面需唯一的复算编号')
        seen.add(name)
        report['id'] = name
        reports.append(report)
    return reports


def profile(face):
    """Reconstruct a *candidate* complete right circular profile from the scan.

    The legacy scanner scales the entire SOLIDWORKS ConeParams array by 1000.
    The surface radius can be specified at any axial origin, even at an apex.
    The axis points towards the apex. Solve for both axial stations from
    support coordinates, then check all six supports and the exact lateral area.
    This is a hint only. A write must also identify the intended real boundaries.
    """
    code = face.get('code') or ()
    p = face.get('props') or ()
    if len(code)<3 or code[0]!=4003 or len(p)<8 or type(face.get('rev')) is not bool:
        return
    box, area = code[2], code[1]
    if not box or len(box)!=6 or not all(type(x) in (float,int) and isfinite(x)
            for x in (*box,*p[:8],area)) or area<=0 or p[6]<0:
        return
    norm = hypot(*p[3:6])
    half = abs(p[7])*.001
    if abs(norm-1000.)>.001 or not .00001 < half < .5*pi-.00001:
        return
    n = [x/norm for x in p[3:6]]
    k = tan(half)
    # For axis u, the low support is o_i - r0*h_i + t*(u_i+k*h_i)
    # and the high support uses the opposite signs. Select the strongest
    # equation for each bound. A steep tilted cone can conceal the small end.
    bound = [[],[]]
    rows = []
    for i in range(3):
        h = sqrt(max(0.,1.-n[i]**2))
        for side,sign in enumerate((-1,1)):
            origin = p[i]+sign*h*p[6]
            coeff = n[i]-sign*h*k
            value = box[i+3*side]
            rows.append((origin,coeff,value,side))
            if abs(coeff)>.02:
                bound[side^(coeff<0)].append((abs(coeff),(value-origin)/coeff))
    if not all(bound):
        return
    lo,hi = (max(b)[1] for b in bound)
    length = hi-lo
    outer,inner = (p[6]-t*k for t in (lo,hi))
    tol = .00036+max(abs(lo),abs(hi),p[6])*3.e-7*(1.+k*k)
    if not all(isfinite(x) for x in (lo,hi,length,outer,inner,tol)):
        return
    if length < 8*tol or inner < -tol or outer-inner < 2*tol:
        return
    for origin,coeff,value,side in rows:
        expect = (max if side else min)(origin+coeff*lo,origin+coeff*hi)
        if abs(expect-value)>tol:
            return
    inner = max(0.,inner)
    lateral = pi*(outer+inner)*hypot(length,outer-inner)
    if abs(area-lateral)>pi*tol*(outer+inner+2*hypot(length,outer-inner)):
        return
    def xyz(t):
        return [round(p[j]+t*n[j],6) for j in range(3)]
    return dict(axis_to_small=[round(x,9) for x in n],
                large_center=xyz(lo),small_center=xyz(hi),
                diameters=[round(2*outer,6),round(2*inner,6)],length=round(length,6),
                included_deg=round(degrees(2*half),7),rate=2*k,
                end='apex_or_unresolved' if inner<=tol else 'ring',
                side='inside' if face['rev'] else 'outside')


def suggestions(faces,key):
    """Keep drill tips out of the list of tapered seats. Do not prescribe a fit."""
    result = []
    for f in faces:
        rec = profile(f)
        if not rec or (f['rev'] and rec['end']!='ring'):
            continue
        result.append(dict(rec, key=key(f)))
    return result
