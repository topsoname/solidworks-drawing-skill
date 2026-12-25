"""Position diagram and radial disk cam, in degrees and millimetres.

Only the external working surface, a translating follower through the shaft
axis and a point or roller. The graph has its own zero at minimum lift.
No cutter compensation, offset follower or dynamic design approval.
"""
from heapq import heappush, heappop
from math import asin, atan2, hypot, cos, sin, pi, ceil, radians, degrees, sqrt, inf, ulp
from projection_intervals import number


def _portion(law, u):
    if law == 'dwell':
        return 0.
    if law == 'linear':
        return u
    if law == 'parabolic':
        return 2*u*u if u < .5 else 1.-2*(1.-u)**2
    if law == 'harmonic':
        return .5*(1.-cos(pi*u))
    if law == 'cycloidal':
        return u-sin(2*pi*u)/(2*pi)
    raise ValueError('未知运动规律')


def _bounds(x):
    return min(x), max(x)


class Diagram:
    def __init__(self, phases):
        if not isinstance(phases, list) or not 1 <= len(phases) <= 120:
            raise ValueError('须顺次给出完整一周的运动段')
        a = h = 0.
        self.parts = []
        for row in phases:
            if not isinstance(row, (tuple, list)) or len(row) != 3:
                raise ValueError('各段给出角跨度、有符号升程和运动规律')
            da, dh, law = row
            da, dh = number(da), number(dh)
            _portion(law, 0.)
            if da <= 0 or (law == 'dwell') != (dh == 0):
                raise ValueError('角跨度须为正，停歇段升程为零，升降段须有位移')
            self.parts.append((a, h, da, dh, law))
            h, a = number(h+dh), number(a+da)
        self.end = a, h
        self.low, self.high = _bounds([v[1] for v in self.parts]+[h])

    def lift(self, travel):
        t = number(travel) % 360.
        for a, h, da, dh, law in self.parts:
            if t <= a+da:
                return number(h-self.low + dh*_portion(law, (t-a)/da))
        return -self.low

    def slope(self, travel):
        """Radial distance derivative per radian, not per degree."""
        t = number(travel) % 360.
        if any(abs((a-t+180.)%360.-180.) < 1.e-9 for a in self.jumps()):
            return None
        for a,_,da,dh,law in self.parts:
            if t <= a+da:
                u = (t-a)/da
                deriv = {'dwell':0., 'linear':1., 'parabolic':4*min(u,1-u),
                         'harmonic':pi*.5*sin(pi*u), 'cycloidal':1-cos(2*pi*u)}
                return number(deriv[law]*dh/radians(da))
        return 0.

    def jumps(self):
        # A velocity discontinuity is a design warning, not an answer to
        # whether the requested geometric construction was drawn correctly.
        rates = [dh/radians(da) if law == 'linear' else 0.
                 for a,h,da,dh,law in self.parts]
        return [r[0] for i,r in enumerate(self.parts) if abs(rates[i]-rates[i-1]) > 1.e-9]


class Radial:
    def __init__(self, diagram, geometry):
        if not isinstance(geometry, dict):
            raise ValueError('须明确对心从动件、起始方位和转向')
        required = {'rotation', 'roller_mm', 'start_deg'}
        if set(geometry) not in (required|{'base_mm'}, required|{'pitch_min_mm'}):
            raise ValueError('给出启动角、实际转向、滚子半径，以及最小理论半径或实际基圆半径之一')
        self.d = diagram
        self.r = number(geometry['roller_mm'])
        self.a0 = number(geometry['start_deg']) % 360.
        if geometry['rotation'] not in ('cw','ccw'):
            raise ValueError('给出实际旋转方向 cw 或 ccw')
        self.sign = 1 if geometry['rotation']=='cw' else -1
        self.p0 = (number(geometry['base_mm']) + self.r if 'base_mm' in geometry
                   else number(geometry['pitch_min_mm']))
        if (not self.sign or self.r < 0 or number(self.p0) <= self.r
                or not number(self.p0 + diagram.high - diagram.low) > 0):
            raise ValueError('转向应为 cw/ccw，基圆半径须大于零，滚子半径不能为负')

    def pitch(self, t):
        return self.p0 + self.d.lift(t)

    def surface(self, t, accuracy):
        """Bracket the first ray hit over all roller positions.

        For a fixed ray and a disk outside O, distance to the first hit
        increases both with centre radius and with absolute angular offset.
        On each monotone phase we can bound both independently. Split only
        the intervals whose lower bound could still improve the answer.
        """
        t = number(t) % 360.
        best = self.pitch(t) - self.r
        if self.r == 0 or self.d.high == self.d.low:
            return best, best
        # Limit the cone to angles which can intersect a disk in front of O.
        cone = degrees(asin(self.r/self.p0))
        todo = []
        def near(rho, delta):
            a = radians(delta)
            side = rho*sin(a)
            if abs(side) > self.r + 8*ulp(self.r):
                return inf
            return rho*cos(a)-sqrt(max(0., (self.r-side)*(self.r+side)))

        def push(a, b, ra, rb):
            # Each interval is already split at t and every motion boundary.
            gap = min(abs(t-a), abs(t-b))
            bound = near(min(ra,rb), gap)
            if bound < best:
                heappush(todo, (bound,a,b,ra,rb))

        for offset in (-360.,0.,360.):
            for start, _, span, _, _ in self.d.parts:
                a = max(t-cone,start+offset)
                b = min(t+cone,start+span+offset)
                if b <= a:
                    continue
                left, right = self.pitch(a), self.pitch(b)
                best = min(best,near(left,a-t),near(right,b-t))
                if a < t < b:
                    push(a,t,left,self.pitch(t))
                    push(t,b,self.pitch(t),right)
                else:
                    push(a,b,left,right)
        splits = 0
        while todo and best-todo[0][0] > accuracy:
            if splits >= 16384:
                break
            low, a, b, left, right = heappop(todo)
            m = (a+b)/2
            if m == a or m == b:
                heappush(todo, (low,a,b,left,right))
                break
            rho = self.pitch(m)
            best = min(best, near(rho,m-t))
            push(a,m,left,rho)
            push(m,b,rho,right)
            splits += 1
        return min(best,todo[0][0]) if todo else best, best

    def contact(self, t, accuracy):
        """Test a smooth pitch normal against the full inner envelope.

        Contact at this *time* generally differs from the profile point on
        the same polar ray. Report a conflict only if a closer disk can be
        demonstrated. Never approve an entire cam from isolated samples.
        """
        m = self.d.slope(t)
        if m is None:
            return {'state':'corner'}
        rho = self.pitch(t)
        scale = self.r/hypot(rho,m)
        x,y = rho*(1.-scale), m*scale
        angle = degrees(atan2(y,x))
        distance = hypot(x,y)
        bearing = radians(self.a0+self.sign*(t+angle))
        lo,hi = self.surface(t+angle,accuracy)
        state = ('blocked' if distance > hi+2*accuracy else
                 'uncertain' if hi-lo > accuracy or distance < lo-2*accuracy else 'consistent')
        return dict(state=state, radial_mm=distance, pressure_deg=degrees(atan2(abs(m),rho)),
                    xy_mm=[distance*cos(bearing),distance*sin(bearing)])

    def at(self, t, accuracy):
        # Angle of the ray in the fixed drawing after reversing the motion.
        angle = (self.a0 + self.sign*t) % 360.
        lo, hi = self.surface(t,accuracy)
        r = .5*(lo+hi)
        p = radians(angle)
        return dict(bearing_deg=angle, pitch_mm=self.pitch(t), ray_mm=r,
                    ray_bounds_mm=[lo,hi], xy_mm=[r*cos(p), r*sin(p)])


def evaluate(item):
    if set(item)-{'kind','id','phases','step_deg','geometry','compare','resolution_mm'}:
        raise ValueError('不能用对心运动图复核其他类型从动件')
    d = Diagram(item.get('phases'))
    step = number(item.get('step_deg',15.))
    eps = number(item.get('resolution_mm',.001))
    if not .5 <= step <= 360 or eps <= 0:
        raise ValueError('图解复算角步长取 0.5 至 360 度，读数分辨率须为正')
    errors = []
    out = {'issues':errors,'total_deg':d.end[0],'residual_mm':d.end[1]}
    if abs(d.end[0]-360.) > 1.e-9:
        errors.append('cycle_angle')
    if abs(d.end[1]) > 1.e-9:
        errors.append('cycle_lift')
    if errors:
        return out
    cam = Radial(d,item['geometry']) if 'geometry' in item else None
    checks = item.get('compare', [])
    if not isinstance(checks, list) or len(checks)>720:
        raise ValueError('按转角列出比对数据')
    keys = {'lift_mm'}
    if cam:
        keys |= {'bearing_deg','pitch_mm','ray_mm'}
    # Include junctions and half-travel points even at fractional angles.
    angles = {0.,360.}
    angles.update(i*step for i in range(1,ceil(360/step)) if i*step<360.)
    for a,h,da,dh,law in d.parts:
        angles.add(a)
        if law != 'dwell':
            angles.add(a+da/2)
    pending={}
    for ref in checks:
        if (not isinstance(ref,dict) or 'at_deg' not in ref or len(ref)<2
                or set(ref)-keys-{'at_deg'}):
            raise ValueError('用 at_deg 指定复算站位，几何半径只在给定凸轮后比较')
        t = number(ref['at_deg'])
        if t in pending or not 0 <= t <= 360:
            raise ValueError('在一周范围内逐个给出不同站位')
        pending[t] = ref
        angles.add(t)
    out.update(stroke_mm=d.high-d.low, velocity_jump_deg=d.jumps(), stations=[])
    if cam:
        out.update(base_mm=cam.p0-cam.r,pitch_min_mm=cam.p0)
    for t in sorted(angles):
        row = dict(at_deg=t,lift_mm=d.lift(t))
        if cam:
            accuracy = min(1.e-3,eps*.25)
            row.update(cam.at(t,accuracy))
            if cam.r:
                c = row['normal_contact'] = cam.contact(t,accuracy)
                if c['state'] in ('blocked','uncertain'):
                    errors.append(f"{t:g}:contact_{c['state']}")
            lo,hi = row['ray_bounds_mm']
            if hi-lo > accuracy:
                errors.append(f'{t:g}:envelope_uncertain')
        for k,v in pending.get(t,{}).items():
            if k=='at_deg':
                continue
            diff=abs(number(v)-row[k])
            if k=='bearing_deg':
                failed=abs((v-row[k]+180.)%360.-180.)>1.e-7
            elif k=='ray_mm':
                if max(abs(lo-v),abs(hi-v))<=eps:
                    continue
                if lo-eps <= v <= hi+eps:
                    errors.append(f'{t:g}:ray_borderline')
                    continue
                failed=True
            else:
                failed=diff>eps
            if failed:
                errors.append(f'{t:g}:conflict_{k}')
        out['stations'].append(row)
    return out
