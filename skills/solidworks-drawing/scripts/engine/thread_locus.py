"""Exact ray test for the front projection of a single finite helical ridge.

For a given height and viewing depth the angle is known modulo one turn.
At fixed x the active angles span less than one turn. Clip them first, then
maximize remaining axial material on this interval. A signed viewing depth
prevents a back-facing crest from hiding a nearer root or flank silhouette.
All x positions are relative to the leading root at the start of the helix.
"""
from math import acos, atan, atan2, ceil, cos, degrees, floor, hypot, pi, radians, sin, sqrt, tau
from projection_intervals import number


class Ridge:
    def __init__(self,item):
        allowed={'kind','id','lead_mm','shaft_mm','outside_mm','base_mm','crest_mm','ends','end_spans_mm',
                 'turns','hand','start','origin_label','divisions','length_mm','compare','resolution_mm'}
        if set(item)-allowed:
            raise ValueError('仅处理单头、前侧直角、后侧直角或斜面的等径螺旋凸棱')
        d,D,L,b,c,n=(number(item[k]) for k in
                     ('shaft_mm','outside_mm','lead_mm','base_mm','crest_mm','turns'))
        m=item.get('divisions',12)
        if not (1.<=d<D<=1000. and D-d>=.1 and .1<=c<=b<L<=2000.
                and (b==c or b-c>=.01) and L-b>=.01
                and 1.<=n<=24. and abs(round(n*2)-n*2)<1.e-9 and n*L<=4000.
                and type(m)==int and 4<=m<=144 and m%2==0 and n*m<=1800):
            raise ValueError('核对大径、小径、牙顶宽、牙底宽、导程和整圈或半圈终止条件')
        if item['hand'] not in ('LH','RH') or item['start'] not in ('top','bottom'):
            raise ValueError('给出旋向和首端的上、下起始位置')
        if 'origin_label' in item:
            name=item['origin_label']
            if not isinstance(name,str) or len(name)!=1 or not 'A'<=name<='Z':
                raise ValueError('起点使用一个大写字母标识')
        self.r,self.R=d/2,D/2
        self.b,self.c=b,c
        self.L,self.p=L,L/tau
        self.steps=m
        self.turns=round(n*2)/2
        self.end=self.turns*tau
        self.length=self.turns*L+b
        ends=item.get('ends')
        if (not isinstance(ends,(tuple,list)) or len(ends)!=2
                or any(v not in ('radial','plane') for v in ends)):
            raise ValueError('先按端视和轴端条件分别确定两端是径向收尾还是平面切断')
        self.left_plane,self.right_plane=[e=='plane' for e in ends]
        self.first=-b/self.p if self.left_plane else 0.
        self.last=self.length/self.p if self.right_plane else self.end
        self.k=(b-c)/(self.R-self.r)
        self.start=1 if item['start']=='top' else -1
        self.side=self.start*(1 if item['hand']=='RH' else -1)
        self.corners={'root_in':(0.,self.r),'crest_in':(0.,self.R),
                      'crest_out':(c,self.R),'root_out':(b,self.r)}

    def point(self,t,u,rho):
        """Axial distance, height, viewing depth (nearest is positive)."""
        return self.p*t+u,self.start*rho*cos(t),self.side*rho*sin(t)

    def visible(self,x,z,d):
        r,R,p,k=self.r,self.R,self.p,self.k
        # Reject back-side points behind the core. A drop of 0.000001 mm
        # in depth also separates the edge itself from a nearer surface.
        h=z*self.start
        v=abs(h)
        core=sqrt(max(0.,r*r-h*h)) if v<=r+1.e-10 else -R
        if core>d+1.e-7:
            return False
        low_depth=max(core,d+1.e-6)
        high_depth=sqrt(max(0.,R*R-h*h))
        if low_depth>=high_depth:
            return True
        lo=max(self.first,(x-self.b)/p)
        hi=min(self.last,x/p)
        if lo>hi:
            return True
        if v<1.e-10:
            t=pi/2 if self.side>0 else pi*1.5
            t+=tau*ceil((lo-t)/tau-1.e-11)
            return not (t<=hi+1.e-11 and p*t+self.b-x>=k*(low_depth-r)-1.e-10)
        phase=0. if h>0 else pi
        def along(a):
            return phase+atan(self.side*a/h)
        a,b=sorted((along(low_depth),along(high_depth)))
        if k:
            # d*sqrt(d²+z²)=p*z/k, expressed in signed depth.
            q=p*h/k
            peak=phase+atan(sqrt(2.)*p/k/sqrt(h*h+hypot(h*h,2*q)))
        for j in range(ceil((lo-b)/tau-1.e-13),floor((hi-a)/tau+1.e-13)+1):
            u,w=max(a,lo-j*tau),min(b,hi-j*tau)
            if w<u-1.e-13:
                continue
            # p*t - k*z/cos(t) is concave on this branch.
            t=max(u,min(peak,w)) if k else w
            if p*(t+j*tau)+self.b-x-k*(h/cos(t)-r)>1.e-10:
                return False
        return True

    def station(self,t):
        row={'at_deg':degrees(t),'edges':{}}
        for label,(u,r) in self.corners.items():
            x,z,d=self.point(t,u,r)
            row['edges'][label]=dict(x_mm=x,height_mm=z,right_mm=-d,
                                     visible=self.visible(x,z,d))
        return row

    def at_intervals(self):
        """Useful radial stations, including a crest crossing either end plane."""
        return {label:(-u/self.p if self.left_plane else 0.,
                       (self.length-u)/self.p if self.right_plane else self.end)
                for label,(u,r) in self.corners.items()}

    def silhouette(self,j,rho):
        t=j*pi+atan(self.p/(self.k*rho))
        return self.point(t,self.b-self.k*(rho-self.r),rho)

    def radius_at(self,j,x):
        # Axial position strictly decreases with radius on this fold.
        lo,hi=self.r,self.R
        for _ in range(48):
            mid=(lo+hi)*.5
            if self.silhouette(j,mid)[0]>x:
                lo=mid
            else:
                hi=mid
        return (lo+hi)*.5

    def boundary(self,x):
        """Projected span on the actual left or right shaft end."""
        heights=[-self.r,self.r]
        if not (self.left_plane if x==0 else self.right_plane):
            if not x or not self.k:
                heights.append(self.start*self.R*(1 if not x else (-1)**round(2*self.turns)))
            return [min(heights),max(heights)]
        t=(x-self.c)/self.p
        v=x/self.p
        heights.extend(self.start*self.R*cos(a) for a in (t,v))
        for j in range(floor((x-self.b)/self.p/pi)-1,ceil(v/pi)+1):
            if t<=j*pi<=v:
                heights.append(self.start*self.R*(-1)**j)
            if self.k and self.silhouette(j,self.R)[0]<=x<=self.silhouette(j,self.r)[0]:
                heights.append(self.silhouette(j,self.radius_at(j,x))[1])
        return [min(heights),max(heights)]

    def paths(self):
        r,R,p,k=self.r,self.R,self.p,self.k
        pitch=pi/360
        # Include exact axial, quarter-turn and tip/core crossings.
        js=range(floor(self.first/pi),ceil(self.last/pi)+1)
        events=[pi*j/2 for j in range(floor(self.first*2/pi),ceil(self.last*2/pi)+1)]
        extras=[acos(r/R)]
        if k:
            extras.extend([atan(p/(k*q)) for q in (r,R)])
        for j in js:
            for w in extras:
                events.extend((j*pi+w,j*pi-w))
        intervals=self.at_intervals()
        for label,(u,rho) in self.corners.items():
            a,b=intervals[label]
            knots=[a,b]+[t for t in events if a<t<b]
            yield label,lambda t,u=u,rho=rho:self.point(t,u,rho),knots,pitch
        for j in js:
            def cap(u,j=j):
                return self.point(j*pi,u,R)
            a,b=max(0.,-j*p*pi),min(self.c,self.length-j*p*pi)
            if self.first<=j*pi<=self.last and b>a:
                yield 'crest_parallel',cap,[a,b],min(1.,self.L/180)
            if k and (j>=0 or self.left_plane) and (j*pi<self.end-1.e-10 or self.right_plane):
                def flank(rho,j=j):
                    return self.silhouette(j,rho)
                if flank(R)[0]>=self.length or flank(r)[0]<=0.:
                    continue
                lo=self.radius_at(j,self.length) if flank(r)[0]>self.length else r
                hi=self.radius_at(j,0.) if flank(R)[0]<0. else R
                if hi-lo>1.e-7:
                    yield 'flank_envelope',flank,[lo,hi],(R-r)/120.
        for t,plane in [(0.,self.left_plane),(self.end,self.right_plane)]:
            if not plane:
                yield 'start_or_end',lambda s,t=t:self.point(t,0.,s),[r,R],.2
                yield 'start_or_end',lambda s,t=t:self.point(t,self.b-k*(s-r),s),[r,R],.2
        edges={0.,self.length}
        for t in events:
            for u,_ in self.corners.values():
                if 0.<p*t+u<self.length:
                    edges.add(p*t+u)
        for z in (-r,r):
            yield 'core_parallel',lambda x,z=z:(x,z,0.),edges,min(.4,self.L/300)


def _pieces(f,knots,step,visible):
    """Use analytic visibility within event intervals. Refine each cut."""
    knots=sorted(set(knots))
    run=[]
    prev=None
    for l,h in zip(knots,knots[1:]):
        if h-l<1.e-10:
            continue
        n=ceil((h-l)/step)
        for i in range(n):
            a,b=l+(h-l)*i/n,l+(h-l)*(i+1)/n
            mid=(a+b)/2
            show=visible(*f(mid))
            if prev is not None and show!=last:
                u,v=prev,mid
                for _ in range(31):
                    t=(u+v)/2
                    if visible(*f(t))==last:
                        u=t
                    else:
                        v=t
                point=f((u+v)/2)[:2]
                if show:
                    run=[point]
                else:
                    yield run+[point]
                    run=[]
            elif show and not run:
                run=[f(a)[:2]]
            if show:
                run.append(f(mid)[:2])
            prev,last=mid,show
    if run:
        yield run+[f(knots[-1])[:2]]


def _resolve(item,eps):
    ends=item.get('ends',[None,None])
    observed=item.get('end_spans_mm',[None,None])
    if any(not isinstance(pair,(tuple,list)) or len(pair)!=2 for pair in (ends,observed)):
        raise ValueError('分别给轴左、右端形式和相对轴线的投影高度范围')
    if any(t not in ('radial','plane',None) for t in ends):
        raise ValueError('两端各选径向收尾、平面切断或保持未定')
    if all(ends) and not any(span is not None for span in observed):
        return list(ends),{},[]
    pred={}
    for mode in ('radial','plane'):
        r=Ridge(dict(item,ends=[mode,mode]))
        pred[mode]=[r.boundary(0.),r.boundary(r.length)]
    resolved=list(ends)
    issues=[]
    for i,side in enumerate(('left','right')):
        allowed=[ends[i]] if ends[i] else list(pred)
        span=observed[i]
        if span is not None:
            if not isinstance(span,(list,tuple)) or len(span)!=2 or number(span[0])>=number(span[1]):
                raise ValueError('轴端范围按投影最低、最高点分别填写')
            allowed=[m for m in allowed if all(abs(a-number(b))<=eps for a,b in zip(pred[m][i],span))]
        if len(allowed)==1:
            resolved[i]=allowed[0]
        else:
            issues.append(('identify_termination_' if allowed else 'end_span_conflict_')+side)
    return resolved,pred,issues


def evaluate(item):
    eps=number(item.get('resolution_mm',.001))
    if not 0<eps<=1.:
        raise ValueError('复核精度应为图上正数')
    ends,pred,issues=_resolve(item,eps)
    if issues:
        return dict(issues=issues,ends=ends,end_candidates_mm=pred)
    ridge=Ridge(dict(item,ends=ends))
    if 'length_mm' in item and abs(number(item['length_mm'])-ridge.length)>eps:
        issues.append('overall_length_includes_base_width')
    points=item.get('compare',[])
    if not isinstance(points,list) or len(points)>3600:
        raise ValueError('复核点列表有误')
    seen=set()
    for pt in points:
        if (not isinstance(pt,dict) or len(pt)<3 or not {'edge','at_deg'}<=set(pt)
                or set(pt)-{'edge','at_deg','x_mm','height_mm','right_mm','visible'}
                or not isinstance(pt['edge'],str) or pt['edge'] not in ridge.corners):
            raise ValueError('按同一转角的实际棱线核对起点、位置和可见性')
        a=number(pt['at_deg'])
        name=pt['edge']
        t0,t1=ridge.at_intervals()[name]
        if not degrees(t0)-1.e-9<=a<=degrees(t1)+1.e-9 or (name,a) in seen:
            raise ValueError('角度越界或重复核对同一角度的同一条棱')
        seen.add((name,a))
        truth=ridge.station(radians(a))['edges'][name]
        for key,val in pt.items():
            if key not in truth:
                continue
            if key=='visible':
                if type(val)!=bool:
                    raise ValueError('须指定可见性')
                fail=truth[key]!=val
            else:
                fail=abs(truth[key]-number(val))>eps
            if fail:
                issues.append(f'{name}@{a:g}:conflict_{key}')
    m=ridge.steps
    return dict(issues=issues,ends=ends,
                end_points={name:[list(ridge.point(t,*ridge.corners[name]))[:2] for t in interval]
                             for name,interval in ridge.at_intervals().items()},
                left_span_mm=ridge.boundary(0.),right_span_mm=ridge.boundary(ridge.length),
                edge_ranges_deg={lab:[degrees(q) for q in ab] for lab,ab in ridge.at_intervals().items()},
                stations=[ridge.station(i*tau/m)
                for i in range(round(m*ridge.turns)+1)],
                travel_mm=ridge.L*ridge.turns,length_mm=ridge.length,
                lead_mm=ridge.L,base_mm=ridge.b,crest_mm=ridge.c,divisions=m,
                hand=item['hand'],start=item['start'],turns=ridge.turns,
                flank_from_axis_deg=degrees(atan2(ridge.R-ridge.r,ridge.b-ridge.c)))


def plot(sheet,item,answer):
    """An aligned right and front view. This is a locus, not a thread symbol."""
    r=Ridge(dict(item,ends=answer['ends']))
    R=r.R
    end=r.length
    center=end+R+max(14.,R*.36)
    gap=R+5.
    sheet.curve([(-5.,0),(center+gap,0)],.18,0,'8 1 1 1')
    sheet.curve([(center,-gap),(center,gap)],.18,0,'8 1 1 1')
    heights={}
    stations=set()
    for sample in answer['stations']:
        for edge in sample['edges'].values():
            y=round(-edge['height_mm'],7)
            u=center+edge['right_mm']
            heights[y]=max(heights.get(y,0),u)
            stations.add(round(edge['x_mm'],7))
        if sample['at_deg']<360.-1.e-8:
            tip=sample['edges']['crest_in']
            sheet.curve([(center,0),(center+tip['right_mm'],-tip['height_mm'])],.115)
    for y,u in heights.items():
        if abs(y)>1.e-7:
            sheet.curve([(0.,y),(u,y)],.12)
    for x in sorted(stations):
        sheet.curve([(x,-R),(x,R)],.115)
    for radius in (r.r,R):
        sheet.circle((center,0.),radius,.46,2)
    for j in range(round(r.turns*2)+1):
        t=pi*j
        pts=[(x,-z)for x,z,_ in (r.point(t,u,rho)for u,rho in r.corners.values())]
        sheet.curve(pts,.13)
    if 'origin_label' in item:
        sheet.text((-3.6,-1.35),item['origin_label'],3.2)
    for x in (0.,r.length):
        sheet.curve([(x,-z) for z in r.boundary(x)],.46,2)
    for label,func,knots,step in r.paths():
        for pts in _pieces(func,knots,step,r.visible):
            if label in {'crest_parallel','core_parallel','start_or_end'}:
                pts=[pts[0],pts[-1]]
            sheet.curve([(x,-z)for x,z in pts],.46,2)
