"""Draw hole, shaft and signed difference zones from a single fit problem in mm."""
import argparse
from decimal import Decimal
from html import escape
import json
import math
from pathlib import Path
import sys

engine=str(Path(__file__).resolve().parent/'engine')
if engine not in sys.path:sys.path.insert(0,engine)
from fit_standard import assess, pair_result


def solve(data):
    if not isinstance(data,dict) or set(data)-{'nominal','hole','shaft','designation'}:
        raise ValueError('只使用本题的公称直径和配合代号或两组偏差')
    nominal=data.get('nominal')
    if type(nominal) not in (int,float) or not math.isfinite(nominal) or nominal<=0:
        raise ValueError('给出同一正公称直径')
    if 'designation' in data:
        if {'hole','shaft'}&set(data):raise ValueError('配合代号与给定偏差不得混用')
        spec=assess(nominal,data['designation'])
        if 'relation' not in spec:raise ValueError('须给出一对公差带')
        hole,shaft=(spec[k]['limits'] for k in ('hole','shaft'))
    else:
        hole,shaft=(data.get(k) for k in ('hole','shaft'))
        spec=pair_result(hole,shaft)
        if any(Decimal(str(nominal))+Decimal(str(v[0]))<=0 for v in (hole,shaft)):
            raise ValueError('极限直径须为正')
    return spec,[[Decimal(str(x))*1000 for x in vs] for vs in (hole,shaft,spec['clearance'])]


def _fmt(x,signed=False):
    if not x:return '0'
    s=format(x,'f')
    if '.' in s:s=s.rstrip('0').rstrip('.')
    return ('+' if signed and x>0 else '')+s.replace('-','−')


def diagram(data,common=None):
    result,bands=solve(data)
    # Use a common ordinate. Never boost a narrow band or round a half-micron.
    bottom=min(0,*(lo for lo,hi in bands))
    top=max(0,*(hi for lo,hi in bands))
    if common is not None:bottom,top=common
    height=266 if top/(top-bottom)>Decimal('0.90') else 300
    def y(v):return 121+height*float((top-v)/(top-bottom))
    zero=y(0)
    labels=['孔','轴',result['relation']+'配合']
    if 'designation' in data:
        labels[:2]=[label+'  '+code for label,code in zip(labels,data['designation'].split('/'))]
    ink='#1b2939'
    colors=['#155d8b','#8d4b22','#166551']
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="584" viewBox="0 0 1020 584">',
       '<title>孔轴尺寸公差带与配合公差带</title>',
       '<rect width="1020" height="584" fill="white"/>','<defs>']
    for i,col in enumerate(colors):
        angle=[45,-45,90][i]
        s.append(f'<pattern id="band{i}" width="8" height="8" patternUnits="userSpaceOnUse" '
                 f'patternTransform="rotate({angle})"><path stroke="{col}" stroke-width="2" d="M0 0V8"/></pattern>')
    s.append('</defs><g font-family="Arial, Microsoft YaHei, Noto Sans CJK SC, sans-serif">')

    def note(x,v,t,size=17,anchor='middle',color=ink):
        n=len(str(t))
        size=min(size,round(170/max(n,1),2)) if anchor=='start' else size
        s.append(f'<text x="{x}" y="{v:.4f}" text-anchor="{anchor}" font-size="{size}" '
                 f'fill="{color}">{escape(str(t))}</text>')

    def path(d,color=ink,w=1):
        s.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}"/>')

    note(329,33,'尺寸公差带',21)
    note(829,33,'配合公差带',21)
    path('M25 49H995M658 14V536M25 467H995','#b4bfc9')
    path(f'M47 {zero}H626M687 {zero}H990',ink,1.4)
    for x in (34,675):
        for dy,sign in ((-19,'+'),(6,'0'),(30,'−')):note(x,zero+dy,sign,16)
    path(f'M69 {zero+69}V{zero}',ink,1.2)
    s.append(f'<path d="M69 {zero}l-3 12h6Z" fill="{ink}"/>')
    s.append(f'<g transform="translate(59 {zero+42}) rotate(-90)">')
    note(0,0,'Φ'+_fmt(Decimal(str(data['nominal']))),16)
    s.append('</g>')
    for i,((lo,hi),x,col) in enumerate(zip(bands,(127,394,717),colors)):
        note(x+56,82,labels[i],19,color=col)
        t,b=y(hi),y(lo)
        s.append(f'<rect x="{x}" y="{t:.5f}" width="112" height="{b-t:.5f}" '
                 f'stroke="{col}" stroke-width="1.6" fill="url(#band{i})"/>')
        for above,a,yy in [(True,hi,t),(False,lo,b)]:
            # Keep the labels above and below their own limits. Move them off the zero line.
            dy=-6 if above else 18
            if -3<yy+dy-zero<16:
                dy=-6-(yy-zero) if above else 18-(yy-zero)
            path(f'M{x+112} {yy:.5f}h10',col,1.2)
            note(x+126,yy+dy,_fmt(a,True),17,'start',col)
        note(x+56,503,['Th','Ts','Tf'][i]+' = '+_fmt(hi-lo),19,color=col)
    note(326,554,'公称直径用 mm，偏差及公差用 μm',16,color='#465463')
    note(828,554,'孔减轴，正为间隙，负为过盈',16,color='#465463')
    s.append('</g></svg>')
    return '\n'.join(s)


def sheet(data):
    """Compare several independently solved exercises or before/after processing."""
    if not isinstance(data,dict) or 'cases' not in data:return diagram(data)
    if set(data)-{'cases','columns','common_scale'}:raise ValueError('核对公差带图集的参数')
    cases=data['cases']
    if not isinstance(cases,list) or not cases:raise ValueError('至少给一组配合')
    columns=data.get('columns',min(2,len(cases)))
    same=data.get('common_scale',False)
    if type(columns)!=int or not 1<=columns<=len(cases) or type(same)!=bool:
        raise ValueError('设置有效的整数列数和统一比例选项')
    panels=[]
    low=high=Decimal(0)
    for i,case in enumerate(cases,1):
        if not isinstance(case,dict):raise ValueError('每个图例单独列出')
        values=dict(case)
        title=values.pop('label',str(i))
        if not isinstance(title,str) or not title.strip() or len(title)>32:
            raise ValueError('每项给简短的小标题，最长 32 个字')
        _,bands=solve(values)
        low=min(low,*(l for l,h in bands))
        high=max(high,*(h for l,h in bands))
        panels.append((title,values))
    width=columns*1040+20
    height=((len(cases)+columns-1)//columns)*660+20
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}"><title>配合公差带对照</title>',
           '<rect width="100%" height="100%" fill="#e8eff2"/>']
    for i,(title,item) in enumerate(panels):
        body=diagram(item,(low,high) if same else None).split('>',1)[1].rsplit('</svg>',1)[0]
        body=body.replace('id="band',f'id="p{i}band').replace('url(#band',f'url(#p{i}band')
        x,y=20+i%columns*1040,20+i//columns*660
        lines.append(f'<g transform="translate({x} {y})">')
        lines.append('<rect width="1020" height="56" fill="#203b4f"/>')
        lines.append('<text font-family="Arial, Microsoft YaHei, Noto Sans CJK SC, sans-serif" '
                     f'font-size="24" x="22" y="37" fill="white">{escape(title)}</text>')
        lines.append('<g transform="translate(0 56)">'+body+'</g></g>')
    return '\n'.join(lines+['</svg>'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.suffix.lower()!='.svg':p.error('输出须为 SVG')
    drawing=sheet(json.loads(args.input.read_text(encoding='utf-8-sig')))
    with args.output.open('x',encoding='utf-8') as f:f.write(drawing)


if __name__=='__main__':
    main()
