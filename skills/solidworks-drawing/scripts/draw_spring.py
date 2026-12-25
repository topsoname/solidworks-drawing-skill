"""Generate the axial section of a ground, round-wire compression spring for study."""
from pathlib import Path
import argparse
import json
from math import hypot
from draw_rivets import _Ink
from spring_section import section


def _label(v):
    text=('%0.6f'%v).rstrip('0').rstrip('.')
    if abs(float(text)-v)>1.e-8:raise ValueError('给出练习尺寸的小数位要求')
    return text


def convention(length,height,segments=9):
    """Local drawing coordinates. End bars and odd diagonals, no coil count."""
    from projection_intervals import number
    a,b=map(number,(length,height))
    if (type(segments)!=int or segments%2==0 or not 3<=segments<=99
            or not 2<=b<=300 or not segments<=a<=500):
        raise ValueError('确认简图的纸面宽高和奇数斜段数')
    return [(0.,b)]+[(a*j/segments,b if j%2 else 0.) for j in range(segments+1)]+[(a,0.)]


def _symbol(item):
    if (item.get('profile')!='EGD' or
            set(item)-{'kind','id','profile','length_mm','height_mm','diagonals'}):
        raise ValueError('简图只用于指定 EGD 练习，不接受簧丝、载荷或圈数等制造条件')
    points=convention(item['length_mm'],item['height_mm'],item.get('diagonals',9))
    a,b=points[-1][0],points[0][1]
    s=_Ink(a+16,b+12)
    s.center(f'M3 {6+b/2}H{13+a}')
    s.path('M'+'L'.join(f'{x+8:.6f} {y+6:.6f}' for x,y in points))
    info=dict(kind='spring_symbol',profile='EGD',points=points,issues=[])
    return '\n'.join(s.svg+['</g></svg>']),info


def render(item):
    if item.get('kind')=='spring_symbol':
        return _symbol(item)
    row=section(item)
    if row['issues']:return None,row
    d,D,H,t=[row[k] for k in ('wire','mean','free','pitch')]
    scale=next((k for k in (10,5,4,2.5,2,1,1/1.5,.5,.4,1/3,.25,.2,1/6,.1)
                if row['outer']*k<=185 and H*k<=265),None)
    if (scale is None or scale*D<20 or scale*d<3.8 or scale*t<9 or
            1.85*len(_label(t))+2>scale*t or
            any(len(_label(v))>7 for v in (D,H,d,t,D+d))):
        row['issues'].append('confirm_exercise_scale_and_precision')
        return None,row
    k=scale
    row['scale']=k
    a,b,r=D*k/2,H*k,d*k/2
    w=2*(a+r)+80
    left=w/2-a
    right=w/2+a
    x=w/2
    top=28.
    floor=top+b
    s=_Ink(w,b+73.)
    s.svg+=['<defs><clipPath id="ground">',
            f'<rect x="0" y="{top}" width="{w}" height="{b}"/></clipPath></defs>',
            '<g clip-path="url(#ground)">']
    def xy(point):
        return x+point[0]*k,top+point[1]*k
    for pair in row['tangents']:
        for p,q in pair:
            u,v=xy(p)
            j,l=xy(q)
            s.path(f'M{u} {v}L{j} {l}')
    # Ground flats cut through the last section. Use tangent endpoints
    # of the inner ground turn and the centre of the half section.
    sign=1 if row['depicted']=='right' else -1
    end=x+sign*(a+r)
    # Meet the upper tangent exactly, including a mirrored left-hand section.
    tangent=[xy(pt) for pt in row['tangents'][0][0 if sign==1 else 1]]
    (u0,v0),(u1,v1)=tangent
    j=x+sign*r*.13
    chord=v0+(v1-v0)*(j-u0)/(u1-u0)
    s.path(f'M{end} {top}H{x}L{j} {chord}')
    s.path(f'M{x-sign*a} {floor}H{end}')
    centers=[p for pair in row['pairs'] for p in pair]+row['half_ends'][:1]
    for pt in centers:
        u,v=xy(pt)
        s.svg.append(f'<circle cx="{u}" cy="{v}" r="{r}" fill="white" stroke="none"/>')
        s.svg.append(f'<circle cx="{u}" cy="{v}" r="{r}" fill="url(#h2)" stroke-width=".44"/>')
    s.svg.append('</g>')
    s.path(f'M{x} {top}H{end}M{x-sign*a} {floor}H{end}')
    for xx in (left,x,right):s.center(f'M{xx} {top-5}V{floor+5}')
    for pt in centers:
        u,v=xy(pt)
        if top+.01<v<floor-.01:s.center(f'M{u-r-1.8} {v}H{u+r+1.8}')
    # Four dimensions taken from their own model-space quantities.
    for xx in (left-r,right+r):s.path(f'M{xx} {top+r}V10',.17)
    s.span(left-r,right+r,12,'Ø'+_label(D+d))
    for xx in (left,right):s.path(f'M{xx} {floor+5}v10',.17)
    s.span(left,right,floor+13,'Ø'+_label(D))
    height_x=left-r-13
    s.path(f'M{height_x-2} {top}H{x-1} M{height_x-2} {floor}H{left-r-1}',.17)
    s.span(top,floor,height_x,_label(H),True)
    # Take pitch between homologous sections on the same side. If only
    # one active turn is drawn, its first and last right-hand sections suffice.
    stations=[xy(p)[1] for pair in row['pairs'][:-1] for p in pair if p[0]>0]
    pick=next(((p,q) for p,q in zip(stations[::-1][1:],stations[::-1]) if abs(q-p-t*k)<1.e-6),None)
    if pick is None:
        stations=[xy(p)[1] for pair in row['pairs'][:-1] for p in pair if p[0]<0]
        pick=next(((p,q) for p,q in zip(stations,stations[1:]) if abs(q-p-t*k)<1.e-6),None)
        if pick is None:
            row['issues'].append('confirm_pitch_witness')
            return None,row
        # A single active turn with a reversed view has its measuring pair on the left.
        pitch_x=left-r-7
        origin=left-r-2
    else:
        pitch_x=right+r+13
        origin=right+r+2
    for yy in pick:s.path(f'M{origin} {yy}H{pitch_x+(2 if pitch_x>right else -2)}',.17)
    s.span(*pick,pitch_x,_label(t),True)
    # The wire leader touches the outer quadrant of a real cut circle.
    u,v=xy(row['pairs'][0][1 if sign>0 else 0])
    m=r/hypot(1,1)
    p=u+m
    q=v-m
    s.path(f'M{p} {q}l7 -7h18',.18)
    s.path(f'M{p} {q}l1.42 -1.98 .56 .56Z',.1,'#142131')
    s.text(p+16,q-8,'Ø'+_label(d),3.2)
    label='n = '+_label(row['active'])+'   /   n₁ = '+_label(row['total'])
    if row.get('hand_note'):label+='   /   '+('LH' if row['hand_note']=='left' else 'RH')
    s.text(x,floor+26,label,3.3)
    s.text(x,floor+35,'STUDY    /    mm',2.7)
    return '\n'.join(s.svg+['</g></svg>']),row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!='.svg':raise ValueError('练习图须为 SVG')
        svg,data=render(json.loads(args.job.read_text('utf-8-sig')))
        if svg:
            with args.output.open('x',encoding='utf-8') as f:f.write(svg)
        print(json.dumps(data,ensure_ascii=False,allow_nan=False))
        return int(bool(data['issues']))
    except (OSError,ValueError,TypeError,KeyError) as exc:parser.error(str(exc))


if __name__=='__main__':raise SystemExit(main())
