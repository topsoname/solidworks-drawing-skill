"""Plot textbook rivet exercises in two aligned first-angle views, to SVG."""
import argparse
import json
import sys
from pathlib import Path
from math import hypot
from html import escape

engine=str(Path(__file__).resolve().parent/'engine')
if engine not in sys.path:sys.path.insert(0,engine)
from rivet_study import evaluate


def _n(x):
    return ('%.3f'%x).rstrip('0').rstrip('.')


def _head(h,d,k):
    """Half section in paper mm. Baseline y=0, crown at negative y."""
    v=h['rise_mm']*k
    w=h['width_mm']*.5*k
    c=h['sink_mm']*k
    r=h.get('radius_mm',0.)*k
    a=h.get('edge_radius_mm',0.)*k
    kind=h['shape']
    if kind in ('snap','round_sunk','truss'):
        tip=f'A{r} {r} 0 0 1 {w} 0'
    if kind=='high_button':
        r=h['side_radius_mm']*k
        tip=f'A{r} {r} 0 0 1 0 {-v}A{r} {r} 0 0 1 {w} 0'
    if kind=='cone':tip=f'L{-d/2} {-v}H{d/2}L{w} 0'
    if kind=='pan':
        x=h['tangent_x_mm']*k
        z=h['tangent_z_mm']*k
        y=h['straight_mm']*k
        tip=(f'V{-y}A{a} {a} 0 0 1 {-x} {-z}A{r} {r} 0 0 1 {x} {-z}'
             f'A{a} {a} 0 0 1 {w} {-y}V0')
    if kind=='flat':
        return f'M{a-w} 0A{a} {a} 0 0 1 {a-w} {-v}H{w-a}A{a} {a} 0 0 1 {w-a} 0'
    if kind=='flush':tip=f'H{w}'
    sides=f'L{d/2} {c}H{-d/2}' if c else ''
    return f'M{-w} 0{tip}{sides}'


class _Ink:
    def __init__(self,w,h):
        self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
                  f'width="{w}mm" height="{h}mm"><defs>']
        for i,(pitch,angle) in enumerate(((3,45),(3,-45),(2,45),(2,-45))):
            self.svg.append(f'<pattern id="h{i}" patternUnits="userSpaceOnUse" width="{pitch}" '
                            f'height="{pitch}" patternTransform="rotate({angle})">'
                            f'<path d="M.2 0V{pitch}" stroke="#233241" stroke-width=".18"/></pattern>')
        self.svg+=['</defs><rect width="100%" height="100%" fill="white"/>',
                   '<g stroke="#142131" stroke-linejoin="round" fill="none">']

    def path(self,d,w=.44,f='none',dash='none'):
        self.svg.append(f'<path d="{d}" fill="{f}" stroke-width="{w}" stroke-dasharray="{dash}"/>')

    def text(self,x,y,t,size=3.5,vertical=False):
        self.svg.append(f'<text x="{x}" y="{y}" transform="rotate({-90 if vertical else 0} {x} {y})" '
                        f'font-family="Arial,sans-serif" font-size="{size}" fill="#142131" '
                        f'text-anchor="middle" stroke="none">{escape(t)}</text>')

    def span(self,a,b,y,value,vertical=False,dots=False):
        m=(a+b)/2
        self.svg.append(f'<g transform="translate({y} 0) rotate(90)">' if vertical else
                        f'<g transform="translate(0 {y})">')
        x,t=(2.5,.38) if b-a>=6 else (-2.5,-.38)
        self.path(f'M{a} 0H{b}',.18)
        for tip,sign in ((a,1),(b,-1)):
            if dots:self.svg.append(f'<circle cx="{tip}" cy="0" r=".47" fill="#142131" stroke="none"/>')
            else:self.path(f'M{tip} 0l{x*sign} {t}v{-2*t}Z',.09,'#142131')
        if x<0 and not dots:self.path(f'M{a} 0h-4M{b} 0h4',.18)
        if vertical:
            self.svg.append(f'<g transform="translate({m} 0) rotate(180)">')
            self.text(0,-1.,value,3.2)
            self.svg.append('</g>')
        else:self.text(m,-1.,value,3.2)
        self.svg.append('</g>')

    def center(self,d):self.path(d,.18,dash='7 1 .8 1')


def render(item):
    r=evaluate(item)
    if r['issues']:return None,r
    # Same paper scale along all three axes and both views. Length labels
    # always come from the full-precision model. This is an exercise print.
    d=max(15.,*(r['diameter_mm']*(1.85*len(_n(t))+1.5)/t for t in r['plates_mm']))
    k=d/r['diameter_mm']
    h=r['head']
    size=h['width_mm']*k/2
    v=h['rise_mm']*k
    c=h['sink_mm']*k
    p=r['pitch_mm']*k
    band=r['outer_span_mm']*k
    levels=[t*k for t in r['plates_mm']]
    if d>26 or min(levels)<3 or p>200 or band>800 or sum(levels)>160:
        return None,dict(r,issues=['rivet_scale_review'])
    W=band+122
    C=W/2
    x0,x1=61,W-61
    lo,hi=x0-19,x1+19
    top=26+v
    total=sum(levels)
    bottom=top+total
    up=bottom+v+30
    down=up+2*p+2*size+10
    H=down+34
    lap=r['joint']=='lap'
    axes=[(C+x*k,y*k) for x,y in r['axes_mm']]
    visible=[(C+x*k,y*k) for x,y in r['section_centers_mm']]
    beveled=r['bevel_mm']*k
    s=_Ink(W,H)
    s.text(C,7.,'  /  '.join(str(q).replace('_',' ').upper() for q in
           (r['joint'],r['pattern'],h['shape'])),4.3)
    s.text(C,14.,'A – A',3.6)
    def plate(a,b,y,Y,i):
        # The contact edge is the datum for margin. Recess the outside only.
        u=beveled if a==x0 else 0.
        v=beveled if b==x1 else 0.
        if y==top:
            s.path(f'M{a+u} {y}H{b-v}L{b} {Y}H{a}Z',.43,f'url(#h{i})')
        elif Y==bottom:
            s.path(f'M{a} {y}H{b}L{b-v} {Y}H{a+u}Z',.43,f'url(#h{i})')
        else:s.path(f'M{a} {y}H{b}V{Y}H{a}Z',.43,f'url(#h{i})')
    if lap:
        plate(lo,x1,top,top+levels[0],0)
        plate(x0,hi,top+levels[0],bottom,1)
    else:
        a=top+levels[0]
        b=a+levels[1]
        plate(x0,x1,top,a,0)
        plate(lo,C,a,b,1)
        plate(C,hi,a,b,2)
        if len(levels)==3:plate(x0,x1,b,bottom,3)
    cap=_head(h,d,k)
    for x,offset in axes:
        sectioned=(x,offset) in visible
        if sectioned:
            s.path(f'M{x-d/2} {top+c}H{x+d/2}V{bottom-c}H{x-d/2}Z',.43,'white')
        for sense,level in ((1,top),(-1,bottom)):
            s.svg.append(f'<g transform="translate({x} {level}) scale(1 {sense})">')
            if sectioned:s.path(cap+'Z',.43,'white')
            elif v:
                exposed=cap.split(f'L{d/2} {c}H')[0] if c else cap
                s.path(exposed+'Z',.43,'white')
            if c and sectioned:
                # The shank and countersinks are one continuous fastener.
                s.path(f'M{-d/2+.25} {c}H{d/2-.25}',.67,'white')
                s.svg[-1]=s.svg[-1].replace('<path ','<path stroke="white" ')
            s.svg.append('</g>')
        s.center(f'M{x} {top-v-3}V{bottom+v+3}')
    # Separate the grip thickness chain from the repeating plan pitch.
    y=top
    for n,t in enumerate(levels):
        x=hi+11
        left=hi if (lap and n==1) or (not lap and n==1) else x1
        s.path(f'M{left+.7} {y}H{x+1}M{left+.7} {y+t}H{x+1}',.17)
        s.span(y,y+t,x,_n(r['plates_mm'][n]),True,min(levels)<11.5)
        y+=t
    first=visible[0][0]
    s.path(f'M{first-size} {top-1}V18 M{first+size} {top-1}V18',.17)
    s.span(first-size,first+size,19,_n(h['width_mm']))
    s.path(f'M{first-d/2} {bottom+v+.6}v10 M{first+d/2} {bottom+v+.6}v10',.17)
    s.span(first-d/2,first+d/2,bottom+v+9,'Ø'+_n(r['diameter_mm']))
    # The top view is interrupted along and across the seam.
    middle=(up+down)/2
    for y in (up,down):
        s.path(f'M{lo} {y}H{lo+7}l1.5 -2 2 4 1.5 -2H{hi}',.22)
    for x in (lo,hi):
        s.path(f'M{x} {up}V{up+5}l2 1.5 -4 2 2 1.5V{down}',.22)
    s.path(f'M{x1} {up}V{down}')
    if beveled:
        s.path(f'M{x1-beveled} {up}V{down}')
        s.path(f'M{x0+beveled} {up}V{down}',.22 if lap else .43,
               dash='3 1' if lap else 'none')
    if lap:s.path(f'M{x0} {up}V{down}',.22,dash='3 1')
    else:
        s.path(f'M{x0} {up}V{down}')
        s.path(f'M{C} {up}V{down}',.22,dash='3 1')
    def circle(x,y,rad,width,dash='none'):
        s.svg.append(f'<circle cx="{x}" cy="{y}" r="{rad}" stroke-width="{width}" '
                     f'stroke-dasharray="{dash}"/>')
    for x,y in axes:
        s.center(f'M{x} {up-2}V{down+2}')
        for j in (-1,0,1):
            Y=middle+y+j*p
            if Y+size>=down-.1:continue
            circle(x,Y,size,.43)
            if h['shape']=='cone':circle(x,Y,d/2,.43)
            else:circle(x,Y,d/2,.21,'2.8 1')
            if h['shape']=='flat':circle(x,Y,size-k*h['edge_radius_mm'],.23)
            s.center(f'M{x-size-2} {Y}h{2*size+4}')
    # Select an actual centre on each row. Use stepped cutting paths
    # for staggered holes. A jog is never put through a rivet.
    for sign,tip,y in [(-1,lo-6,visible[0][1]),(1,hi+6,visible[-1][1])]:
        Y=middle+y
        s.path(f'M{tip} {Y}h{-sign*8}',.62)
        s.path(f'M{tip} {Y}v8',.22)
        s.path(f'M{tip} {Y}l-.55 3.4h1.1Z',.09,'#142131')
        s.text(tip,Y+13,'A',3.9)
    start=lo-6
    for i,(x,y) in enumerate(visible):
        end=(x+visible[i+1][0])/2 if i+1<len(visible) else hi+6
        s.center(f'M{start} {middle+y}H{end}')
        if i+1<len(visible) and visible[i+1][1]!=y:
            Y1,Y2=middle+y,middle+visible[i+1][1]
            s.center(f'M{end} {Y1}V{Y2}')
            sv=1 if Y2>Y1 else -1
            s.path(f'M{end-2.5} {Y1}h2.5v{3*sv}M{end} {Y2-3*sv}v{3*sv}h2.5',.56)
        start=end
    # Show the pitch at the outermost column and the stagger on the
    # opposite side. Dimension the repeating spans once, outside the heads.
    Y1=middle+axes[-1][1]-p
    Y2=Y1+p
    for Y in (Y1,Y2):s.path(f'M{axes[-1][0]+size+2.6} {Y}H{hi+17}',.17)
    s.span(Y1,Y2,hi+16,_n(r['pitch_mm']),True)
    if r['pattern']=='zigzag':
        for x,y in axes[:2]:
            s.path(f'M{lo-16} {middle+y-p}H{x-size-2.6}',.17)
        s.span(middle-p,middle-p/2,lo-15,_n(r['offset_mm']),True)
    half=axes[:1 if r['rows']==1 else 2]
    xlist=[x0,*[x for x,_ in half],x1 if lap else C]
    for x in xlist:s.path(f'M{x} {down+3}v9',.18)
    for a,b in zip(xlist,xlist[1:]):
        s.span(a,b,down+11,_n((b-a)/k))
    if not lap:
        s.path(f'M{x0} {down+12}v8 M{x1} {down+1}v19',.18)
        s.span(x0,x1,down+19,_n(r['outer_span_mm']))
    s.text(C,H-5,'STUDY    /    FIRST ANGLE    /    mm',2.9)
    r.update(paper_mm=[W,H],scale=k)
    return '\n'.join(s.svg+['</g></svg>']),r


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('job',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    try:
        if args.output.suffix.lower()!='.svg':raise ValueError('练习图使用 SVG 扩展名')
        item=json.loads(args.job.read_text('utf-8-sig'))
        svg,r=render(item)
        if svg:
            with args.output.open('x',encoding='utf-8') as f:f.write(svg)
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
        return int(bool(r['issues']))
    except (ValueError,OSError,TypeError,KeyError,OverflowError) as exc:
        ap.error(str(exc))


if __name__=='__main__':
    raise SystemExit(main())
