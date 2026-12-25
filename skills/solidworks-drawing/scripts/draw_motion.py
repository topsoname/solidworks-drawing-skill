"""Plot an original, full-size construction sheet from one motion problem.

The input contains question data only. Do not use a key to pick a branch.
All coordinates in the generated SVG are millimetres. This sheet explains
a geometric solution: it is not a manufacturing profile or CAD release.
"""
import argparse
from html import escape
import json
from math import cos, sin, radians, pi, ceil, dist, asin, degrees, isfinite
from pathlib import Path
import sys

engine = str(Path(__file__).resolve().parent / "engine")
if engine not in sys.path:
    sys.path.insert(0, engine)

from cam_diagram import Diagram, Radial
from dimension_evidence import check
from projection_intervals import number


def ray(deg, radius, centre=(0.,0.)):
    a=radians(deg)
    return centre[0]+radius*cos(a),centre[1]-radius*sin(a)


def plus(p,base):
    return p[0]+base[0],p[1]+base[1]


def between(a,b,t):
    return tuple(x+t*(y-x) for x,y in zip(a,b))


class Sheet:
    def __init__(self):
        self.layers=[[],[],[],[]]
        self.corners=[]
        self.obstacles=[]

    def curve(self,pts,width=.16,level=0,dash='',closed=False):
        points=list(pts)
        self.corners.extend(points)
        path='M'+'L'.join(f'{x:.5f},{y:.5f}' for x,y in points)+('Z' if closed else '')
        pen=f' stroke-dasharray="{dash}"' if dash else ''
        self.layers[level].append(f'<path d="{path}" stroke-width="{width}"{pen}/>')
        if level>=1:
            self.obstacles.extend(zip(points,points[1:]))

    def arc(self,o,r,start,sweep,**style):
        n=max(2,ceil(abs(sweep)*2))
        self.curve((ray(start+sweep*i/n,r,o) for i in range(n+1)),**style)

    def circle(self,p,r=.45,width=.2,level=1,dot=False,dash=''):
        x,y=p
        self.corners.extend([(x-r,y-r),(x+r,y+r)])
        pattern=f' stroke-dasharray="{dash}"' if dash else ''
        fill=' fill="#18222c"' if dot else ''
        self.layers[level].append(f'<circle cx="{x:.5f}" cy="{y:.5f}" r="{r:.5f}"'
                                  f' stroke-width="{width}"{pattern}{fill}/>')

    def arrow(self,tip,angle):
        back=[ray(angle+v,3.,tip) for v in (166,194)]
        self.curve([back[0],tip,back[1]],.38,2)

    def text(self,p,text,size=3,turn=0):
        x,y=p
        if any(ord(c)<32 for c in str(text)):
            raise ValueError('请给单行点名')
        name=escape(str(text))
        hx=max(1,len(name))*size*.35
        a,b=(size,hx) if turn else (hx,size)
        self.corners.extend([(x-a,y-b),(x+a,y+b)])
        self.layers[3].append(f'<text x="{x:.4f}" y="{y:.4f}" transform="rotate({turn} {x} {y})" '
                              f'font-size="{size}" stroke="white" paint-order="stroke fill" stroke-width=".95" text-anchor="middle" '
                              f'fill="#18222c">{name}</text>')

    def labels(self,points):
        used=[]
        for name,p in points.items():
            def choose():
                for d in (4,5.5,7,9):
                    for a in (45,135,225,315,90,0,180,-90):
                        q=ray(a,d,p)
                        if any(dist(q,other)<4 for other in used+list(points.values())):
                            continue
                        close=False
                        for g,h in self.obstacles:
                            u,v=h[0]-g[0],h[1]-g[1]
                            if (q[0]<min(g[0],h[0])-2.7 or q[0]>max(g[0],h[0])+2.7
                                    or q[1]<min(g[1],h[1])-2.7 or q[1]>max(g[1],h[1])+2.7):
                                continue
                            t=((q[0]-g[0])*u+(q[1]-g[1])*v)/(u*u+v*v or 1.)
                            if dist(q,between(g,h,max(0.,min(1.,t))))<2.2:
                                close=True
                                break
                        if not close:
                            return q
                return ray(45,5,p)
            q=choose()
            used.append(q)
            self.text((q[0],q[1]+1.),name,3.25)

    def svg(self):
        xx,yy=zip(*self.corners)
        if not all(isfinite(v) and abs(v)<1.e9 for v in (*xx,*yy)):
            raise ValueError('图幅超出图解范围')
        x,y=min(xx)-6,min(yy)-6
        w,h=max(xx)-x+6,max(yy)-y+6
        body='\n'.join(line for layer in self.layers for line in layer)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.5f}mm" height="{h:.5f}mm" '
                f'viewBox="{x:.5f} {y:.5f} {w:.5f} {h:.5f}">\n'
                f'<rect x="{x:.5f}" y="{y:.5f}" width="{w:.5f}" height="{h:.5f}" fill="white"/>\n'
                '<g stroke="#18222c" fill="none" stroke-linejoin="round" font-family="Arial,sans-serif">\n'
                +body+'\n</g>\n</svg>\n')


def _linspace(a,b,step):
    n=max(1,ceil(abs(b-a)/step))
    return [a+(b-a)*k/n for k in range(n+1)]


def flight(sheet,answer):
    """Thin radial strip. Only its trimmed ends are radial edges."""
    inner,outer=answer['shaft_mm']/2,answer['outside_mm']/2
    phase,sign,end=answer['phase_deg'],answer['direction'],answer['turns']*360.
    offset=outer+max(12.,outer*.44)
    last=offset+answer['length_mm']
    centre=(0.,0.)
    def x(t):return offset+answer['lead_mm']*t/360.
    def y(t,r):return -r*sin(radians(phase+sign*t))
    gap=outer+5
    sheet.curve([(-gap,0),(last+6,0)],.18,0,'8 1 1 1')
    sheet.curve([(0,-gap),(0,gap)],.18,0,'8 1 1 1')
    sheet.circle(centre,inner,.48,2)
    sheet.arc(centre,outer,phase,sign*min(end,360.),width=.48,level=2)
    ends=(0.,end) if end<360.-1.e-8 else (0.,)
    for t in ends:
        a=phase+sign*t
        sheet.curve([ray(a,inner),ray(a,outer)],.48,2)
    projections={}
    for row in answer['stations']:
        t=row['at_deg']
        if t<360.-1.e-8:
            sheet.curve([centre,ray(row['left_deg'],outer)],.125)
        sheet.curve([(x(t),-outer),(x(t),outer)],.125)
        for key in ('end_root_mm','end_tip_mm'):
            u,v=row[key]
            h=round(-v,7)
            projections[h]=min(projections.get(h,u),u)
    for h,u in projections.items():
        if abs(h)>1.e-7:sheet.curve([(u,h),(last,h)],.12)
    for t in (0.,end):
        # End generators project onto the end face inside the shaft.
        top,bottom=min(-inner,y(t,outer)),max(inner,y(t,outer))
        sheet.curve([(x(t),top),(x(t),bottom)],.48,2)
    for name,runs in answer['ranges_deg'].items():
        for start,stop in runs:
            if name in ('top','bottom'):
                h=-inner if name=='top' else inner
                pts=[(x(start),h),(x(stop),h)]
            else:
                r=inner if name=='root' else outer
                pts=[(x(t),y(t,r)) for t in _linspace(start,stop,.75)]
            sheet.curve(pts,.48,2)
    labels=answer['labels']
    start={'center':centre,'root':ray(phase,inner),'tip':ray(phase,outer)}
    sheet.labels({tag:start[k]for k,tag in labels.items()})
    sheet.labels({tag:(offset,start[k][1])for k,tag in labels.items() if k!='center'})


def _angle_labels(sheet,q,pitch,angles):
    """Show off-grid phase boundaries, even if the major grid misses them."""
    lanes=[]
    size=min(2.9,max(1.95,pitch*.34))
    for a in sorted(set(range(0,361,30))|{round(t,8) for t in angles}):
        name=f'{a:g}°'
        pos=q(a,0)[0]
        half=size*(.31*len(name)+.18)
        lane=next((i for i,right in enumerate(lanes) if pos-half>=right+.5),len(lanes))
        if lane==len(lanes):lanes.append(0.)
        lanes[lane]=pos+half
        sheet.text(q(a,-4-4*lane),name,size)
    sheet.text(q(180,-7.-4*len(lanes)),f'Rotation   30° = {pitch:g} mm     360° = {12*pitch:g} mm',3.)


def graph(sheet,d,x,y,pitch,stations,spacing=15.):
    w=12*pitch
    high=d.high-d.low
    def q(t,h):
        return x+t*pitch/30,y-h
    boundaries={a for a,*_ in d.parts}
    for t in stations:
        sheet.curve((q(t,0),q(t,high+1.)),.12)
    for a in sorted(set(range(0,361,30))|boundaries):
        sheet.curve((q(a,0),q(a,high)),.22)
    _angle_labels(sheet,q,pitch,boundaries)
    sheet.text((x-14,y-high/2),'s (mm)',3.,-90)
    sheet.text((x+w/2,y-high-6),'Displacement   1:1',3.)
    last=-10.
    for h in sorted(set(round(b-d.low,9) for _,b,*_ in d.parts)):
        sheet.curve([q(0,h),q(360,h)],.2)
        if h-last>=4:
            sheet.text(q(-165/pitch,h-1.),f'{h:g}',2.65)
            last=h
    right=0.
    paths=[]
    for a,h,da,dh,law in d.parts:
        h-=d.low
        if law=='parabolic':
            # In each half, join the stationary end to equal ordinates
            # on the midline. Intersect at the corresponding abscissa.
            n=max(2,ceil(da/(2*spacing)-1.e-10))
            mid=q(a+da/2,h+dh/2)
            for j in (0,1):
                origin=q(a+j*da,h+j*dh)
                edge=(mid[0],origin[1])
                sheet.curve([edge,mid],.14)
                for i in range(1,n+1):
                    u=i/n
                    post=between(edge,mid,u)
                    sheet.curve([origin,post],.125)
                    point=between(origin,post,u)
                    sheet.curve([(point[0],y),point],.115)
                    sheet.curve([(post[0]-.9,post[1]),(post[0]+.9,post[1])],.16)
        if law=='harmonic':
            n=max(2,ceil(da/spacing-1.e-10))
            R=abs(dh)/2
            c=(x+w+right+4,y-h-dh/2)
            right+=R+6
            sheet.arc(c,R,-90,180,width=.18)
            for i in range(n+1):
                t=a+da*i/n
                p=(c[0]+R*sin(pi*i/n),y-d.lift(t))
                foot=q(t,d.lift(t))
                sheet.curve([c,p,foot],.125)
                sheet.curve([foot,q(t,0)],.115)
        paths.extend(_linspace(a,a+da,.25))
    sheet.curve([q(t,d.lift(t)) for t in paths],.48,2)
    for t in stations:
        sheet.circle(q(t,d.lift(t)),.34,.09,2,True)
    return q


def cam(sheet,case,answer,step,bore,stem,pivot):
    d=Diagram(case['phases'])
    stations=sorted({r['at_deg'] for r in answer['stations']})
    if 'geometry' not in case:
        graph(sheet,d,0,0,step,stations,case.get('step_deg',15.))
        return
    c=Radial(d,case['geometry'])
    if bore>=2*(c.p0-c.r):
        raise ValueError('中心孔已到达基圆，核对实际起始位置')
    outer=c.p0+d.high-d.low+c.r
    # Carry the ordinates horizontally to the upper reference radius before
    # rotating into the required ray. Keep the graph outside the follower.
    margin=max(outer,c.pitch(0)+(stem[0] if stem else 0))
    q=graph(sheet,d,margin+27,-c.p0,step,stations,case.get('step_deg',15.))
    sheet.curve([(0,-outer-5),(0,outer+4)],.18,0,'8 1 1 1')
    sheet.curve([(-outer-4,0),(outer+4,0)],.18,0,'8 1 1 1')
    if bore>0:
        sheet.circle((0,0),bore/2,.48)
    sheet.circle((0,0),c.p0-c.r,.19,0,dash='8 1 1 1')
    if c.r:
        sheet.circle((0,0),c.p0,.17,0,dash='8 1 1 1')
    for t in stations:
        if t>=360:
            continue
        r=c.pitch(t)
        a=c.a0+c.sign*t
        pt=ray(a,r)
        sheet.curve([(0,0),ray(a,r+c.r+2)],.135)
        sheet.curve([(0,-r),q(t,d.lift(t))],.105)
        delta=(a-90+180)%360-180
        if abs(delta)>.01:
            sheet.arc((0,0),r,90,delta,width=.1)
        if c.r and t!=0:
            sheet.circle(pt,c.r,.16,0)
        sheet.circle(pt,.34,.1,1,True)
    # Curves used for display include every phase boundary. Refuse to fill
    # an unresolved envelope by drawing a straight line through missing data.
    data=[]
    for a in sorted(set(stations+_linspace(0,360,.5))):
        lo,hi=c.surface(a,.001)
        if hi-lo>.001:
            raise ValueError('轮廓需再细分，请查对应角位')
        data.append(ray(c.a0+c.sign*a,(lo+hi)/2))
    sheet.curve(data,.54,2,closed=True)
    if c.r:
        sheet.curve([ray(c.a0+c.sign*a,c.pitch(a)) for a in _linspace(0,360,.5)],.18,1,'3 1')
        centre=ray(c.a0,c.pitch(0))
        if stem:
            if stem[1]>2*c.r or stem[0]<c.r:
                raise ValueError('滚子或杆端几何不适合半圆头的画法')
            gap=degrees(asin(stem[1]/(2*c.r)))
            sheet.arc(centre,c.r,c.a0+gap,360.-2*gap,width=.48,level=2)
        else:
            sheet.circle(centre,c.r,.48)
    if stem:
        length,width,tip=stem
        if c.r and tip or not c.r and tip<=0 or not 0<=tip<length or width<=0:
            raise ValueError('核对杆宽、杆长、尖顶轴向长度或滚子中心')
        def p(h,side):
            return plus(ray(c.a0,c.pitch(0)+h),ray(c.a0+90.,side*width/2))
        sides=[p(tip,1),p(length,1),p(length,-1),p(tip,-1)]
        if c.r:
            sheet.curve(sides,.46,2)
            sheet.arc(p(0,0),width/2,c.a0+90,180,width=.46,level=2)
        else:
            sheet.curve([p(0,0),*sides],.46,2,closed=True)
        sheet.curve([p(0,0),p(length+3,0)],.16,1,'6 1 1 1')
    r0=max(4,bore/2+2.)
    sheet.arc((0,0),r0,223,-c.sign*76,width=.32,level=2)
    a=223-c.sign*76
    sheet.arrow(ray(a,r0),a-c.sign*90)
    if pivot:
        sheet.text(ray(315,max(3.8,bore*.28)),pivot,2.9)
    for t in (0,90,180,270):
        # Keep text beyond the rollers and off the stem and profile.
        r=outer+5.
        if not t and stem:
            r=max(r,c.pitch(0)+length+7.)
        sheet.text(ray(c.a0+c.sign*t,r),f'{t}°',2.9)


def locus(sheet,case,answer):
    base={k:(x,-y) for k,(x,y) in case['fixed'].items()}
    sweep=case.get('sweep_deg',360)
    for c in case['cranks']:
        o=base[c['pivot']]
        arc=min(sweep,c.get('oscillate_deg',sweep))*(-1 if c['rotation']=='cw' else 1)
        sheet.arc(o,c['radius_mm'],c['start_deg'],arc,width=.21,level=1,dash='8 1 1 1')
        angle=c['start_deg']+arc*.28
        sheet.arrow(ray(angle,c['radius_mm'],o),angle+(90 if arc>0 else -90))
    edges=[(c['pivot'],c['point']) for c in case['cranks']]
    for j in case['joints']:
        if j['kind']=='slider':
            edges.append((j['center'],j['point']))
            sheet.curve([base[u] for u in j['guide']],.23,1,'8 1 1 1')
        elif j['kind']=='rocker':
            edges.extend((u,j['point']) for u in j['centers'])
        elif j['kind']=='translate':
            edges.append((j['origin'],j['point']))
        else:
            edges.append((j['line'][0],j['point']))
    drawn=set()
    for sample in answer['stations']:
        if sample.get('analysis_only'):
            continue
        pos={**base,**{k:(x,-y) for k,(x,y) in sample['points'].items()}}
        initial=sample['at_deg']==0
        key=tuple((round(x,8),round(y,8)) for x,y in pos.values())
        if key in drawn:continue
        drawn.add(key)
        for a,b in edges:
            sheet.curve([pos[a],pos[b]],.51 if initial else .135,int(initial))
        for k in case['trace']:
            sheet.circle(pos[k],.42,.1,2,True)
        if initial:
            start=pos
    fine=check(dict(case,step_deg=.5))
    if fine['issues']:
        raise ValueError(str(fine['issues'][:5]))
    for k in case['trace']:
        pts=[row['points'][k] for row in fine['stations']]
        sheet.curve([(x,-y) for x,y in pts],.57,2)
    for k,p in start.items():
        sheet.circle(p,.85 if k in base else .55,.25,2)
    sheet.labels(start)


def render(item, *, per_30_mm=10., shaft_diameter_mm=0., stem=None, pivot_label=None):
    if item.get('kind') not in ('linkage','cam','flight','thread_locus'):
        raise ValueError('选择凸轮、连杆轨迹或螺旋面题')
    if 'compare' in item:
        raise ValueError('作图请给未附解答的原始题面，另用 review_plan 核对')
    if number(per_30_mm)<=0 or number(shaft_diameter_mm)<0:
        raise ValueError('核对图解比例和轴径')
    if stem is not None:
        if not isinstance(stem,(list,tuple)) or len(stem)!=3:
            raise ValueError('指定杆长、杆宽和尖端长度')
        stem=tuple(number(x) for x in stem)
        if stem[0]<=0 or stem[1]<=0:
            raise ValueError('杆长及杆宽须为正')
    if pivot_label is not None and (not isinstance(pivot_label,str) or not pivot_label.strip()):
        raise ValueError('轴心标签请给点名')
    if (stem or pivot_label or shaft_diameter_mm) and not item.get('geometry'):
        raise ValueError('仅对已给定凸轮几何的题面绘制从动件和轴孔')
    r=check(item)
    if r['issues']:
        raise ValueError(str(r['issues'][:5]))
    sheet=Sheet()
    if item['kind']=='thread_locus':
        from thread_locus import plot
        plot(sheet,item,r)
    elif item['kind']=='flight':
        flight(sheet,r)
    elif item['kind']=='linkage':
        locus(sheet,item,r)
    else:
        cam(sheet,item,r,per_30_mm,shaft_diameter_mm,stem,pivot_label)
    return sheet.svg()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--per-30-mm',type=float,default=10.)
    p.add_argument('--shaft-diameter-mm',type=float,default=0.)
    p.add_argument('--pivot-label')
    p.add_argument('--stem',nargs=3,metavar=('LENGTH','WIDTH','TIP'),type=float)
    a=p.parse_args()
    try:
        if a.output.suffix.lower()!='.svg':
            raise ValueError('输出须为新的 SVG 文件')
        batch=json.loads(a.input.read_text(encoding='utf-8-sig'))['evidence_checks']
        item,=[r for r in batch if r['id']==a.id]
        svg=render(item,per_30_mm=a.per_30_mm,shaft_diameter_mm=a.shaft_diameter_mm,
                   stem=a.stem,pivot_label=a.pivot_label)
        with a.output.open('x',encoding='utf8') as f:
            f.write(svg)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    main()
