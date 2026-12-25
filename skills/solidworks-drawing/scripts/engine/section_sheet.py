"""Aligned section indicators and independent cut views on exercise sheets."""
from math import radians,sin,cos,dist
from re import fullmatch
from center_pattern import pattern
from projection_centers import plan
from projection_frame import AXES
from projection_saddles import points
from section_break import _ring
from section_linework import _form
from section_planes import sections
from study_views import _coord, _extent, path, strokes


def _bounds(pts):
    return [fn(t) for fn in (min,max) for t in zip(*pts)]


def _text(x,y,word):
    return (f'<text x="{x:.6f}" y="{y+1.4:.6f}" text-anchor="middle" '
            f'font-family="Arial,sans-serif" font-size="4.1" fill="#152537" stroke="none">{word}</text>')


def _indicator(row,scale,taken):
    def raw(p):return p[0]*scale,-p[1]*scale
    def vect(p):return p[0],-p[1]
    def line(a,b,w):
        return f'<path d="M{a[0]:.7f} {a[1]:.7f}L{b[0]:.7f} {b[1]:.7f}" stroke-width="{w}"/>'
    corner=row['trace'].get('corner')
    # A stepped trace changes station at each pair of elbows. Show short
    # right-angle strokes only on the parent. A full connector on the child
    # would read like a wall. Scale the strokes, never the turning points.
    steps=[raw(p) for p in row['trace'].get('path',())] if row['kind']=='offset' else []
    for p,q,r in zip(steps,steps[1:],steps[2:]):
        def leg(t):
            delta=dist(t,q)
            f=min(.40,3.4/delta)
            return tuple(a+(b-a)*f for a,b in zip(q,t))
        a,b=leg(p),leg(r)
        yield (f'<path class="cut-jog" d="M{a[0]:.7f} {a[1]:.7f}L{q[0]:.7f} {q[1]:.7f}'
               f'L{b[0]:.7f} {b[1]:.7f}" stroke-width=".64"/>')
        taken.append(_bounds((a,b,q)))
    for arm in row['trace']['arms']:
        x,y=raw(arm['at'])
        ux,uy=vect(arm['out'])
        dx,dy=vect(arm['arrow'])
        if corner is not None:
            a,b=raw(corner)
            yield line((a,b),(a+ux*4.,b+uy*4.),.64)
        def at(t,s):return x+t*ux+s*dx,y+t*uy+s*dy
        for rise in (9.,16.,23.,30.):
            a,b=at(rise,-4.)
            ends=[at(rise,-7),at(rise,10)]
            rect=_bounds(ends)
            rect=[v+(3. if k>1 else -3.) for k,v in enumerate(rect)]
            if all(l>rect[2] or r<rect[0] or u>rect[3] or d<rect[1] for l,u,r,d in taken):
                break
        else:raise ValueError('剖切线标记过密，分开同一视图的断面')
        taken.append(rect)
        yield line(at(rise-5.5,0),at(rise,0),.64)
        yield line(at(rise,0),at(rise,9),.29)
        polygon=' '.join(f'{s:.6f},{t:.6f}' for s,t in (at(rise,10),at(rise+.7,5),at(rise-.7,5)))
        yield f'<polygon points="{polygon}" stroke="none" fill="#152537"/>'
        yield _text(a,b,row['id'])


def _at_stations(features,stations,view):
    """Only the features inside a given strip may contribute its axes."""
    from projection_centers import _span
    n=abs(AXES[view][2])-1
    for zone in stations:
        i,left,right=zone['band']
        signed=AXES[view][i]
        j=abs(signed)-1
        for f in features:
            box=f['box']
            if not box[n]-1.e-5<=zone['at']<=box[n+3]+1.e-5:continue
            low,high=_span(box,signed)
            lo,hi=max(left,low),min(right,high)
            if hi-lo<1.e-5:continue
            if f['kind']!='sphere' and f['axis']!=n and abs(f['center'][n]-zone['at'])>1.e-5:
                continue
            clipped=list(box)
            clipped[j],clipped[j+3]=(lo,hi) if signed>0 else (-hi,-lo)
            yield dict(f,box=clipped)


def _plot(row,view,scale,inv):
    key=row['id']
    info=row['linework']
    tag='section-hatch-'+key
    ink=[f'<defs><pattern id="{tag}" patternUnits="userSpaceOnUse" width="2.7" height="2.7" '
         'patternTransform="rotate(-45)"><path d="M.15 0V2.7" stroke="#142131" '
         'stroke-width=".18"/></pattern></defs>']
    for region in row['regions']:
        d=''.join(_ring(r,scale) for r in (region['outer'],*region['openings']))
        ink.append(f'<path d="{d}" fill-rule="evenodd" fill="url(#{tag})" stroke="none"/>')
    contours=strokes(_form(info['visible']))
    guides=[]
    if inv:
        n=abs(AXES[view][2])-1
        if row['kind']=='offset':
            feats=list(_at_stations(inv['features'],row['stations'],view))
        else:
            feats=[f for f in inv['features'] if f['box'][n]-.00001<=row['at']<=f['box'][n+3]+.00001]
        local=dict(inv,features=feats,planes=inv['planes'] if row['kind']=='half' else [],round_planes=[])
        traces=plan(local,view,contours,dict(scale=scale,hidden=False))['traces']
        for group in pattern(traces,scale,contours):
            d=''.join(path(dict(a=a,b=b),scale) for a,b in group)
            ink.append(f'<path class="axis" d="{d}" stroke-width=".18"/>')
            guides.extend((group[0][0],group[-1][1]))
    pts=[q for edge in contours for q in _extent(edge)]+guides
    paths=[path(e,scale) for e in contours]
    for r in info.get('intersections',[]):
        arc=list(points(r,scale))
        pts.extend(arc)
        paths.append('M'+'L'.join(_coord(p,scale) for p in arc))
    for d in paths:ink.append(f'<path class="section-visible" d="{d}" stroke-width=".45"/>')
    angle=0.
    roll=0.
    if row['kind']=='inclined':
        roll=row['frame']['shown_rotation_deg']
        angle=row['frame']['local_rotation_deg']-roll
    if angle:
        # SVG Y is down. The model's working frame has to turn back to
        # the parent projection; rotate hatch, centrelines and ink together.
        ink=[f'<g transform="rotate({angle:.10f})">',*ink,'</g>']
        c,s=cos(radians(angle)),sin(radians(angle))
        # Enclose arc extrema as well as endpoints after rotation.
        L,B,R,T=_bounds(pts)
        pts=[(a*c+b*s,b*c-a*s) for a in (L,R) for b in (B,T)]
    x,y,X,Y=_bounds([(a*scale,-b*scale) for a,b in pts])
    mid=(x+X)/2
    if roll:
        from section_inclined import rotated_label
        ink.extend(rotated_label(mid,y-6.5,key,roll))
        x=min(x,mid-12)
        X=max(X,mid+12)
    else:
        ink.append(_text(mid,y-6.5,key+'—'+key))
    if row['kind']=='half':
        row['label_bounds']=[mid-8,y-10,mid+8,y-3]
    location=(dict(stations=row['stations'],trace=row['trace']) if row['kind']=='offset'
              else dict(at=row['at']))
    return dict(id=key,view=view,**location,kind=row['kind'],parent=row['trace']['parent'],
                area_mm2=row['area_mm2'],regions=len(row['regions']),beyond=len(info['beyond']),
                bounds=[min(x,mid-8),y-10,max(X,mid+8),Y]),ink


def prepare(plan_rows,solid,records,paths,scale,inv,*,half_inventory=None):
    if not isinstance(plan_rows,list) or not 1<=len(plan_rows)<=16:
        raise ValueError('断面和全剖视图按清单给出')
    taken={p:[] for p in paths}
    parts=[]
    ids=set()
    pending=[]
    mirrored={}
    for item in plan_rows:
        keys={'id','view','at','kind','parent'}
        if isinstance(item,dict) and item.get('kind')=='half':keys.update(['side','divider'])
        if isinstance(item,dict) and item.get('kind')=='offset':
            keys={'id','kind','view','parent','cut_path','arrows'}
        if isinstance(item,dict) and item.get('kind')=='inclined':
            keys={'id','kind','parent','through','arrows'}|(set(item)&{'turn_to','ribs'})
        if (not isinstance(item,dict) or set(item)!=keys
                or item['kind'] not in ('removed','full','half','inclined','offset') or type(item['id'])!=str
                or not fullmatch('[A-Z]',item['id']) or item['id'] in ids
                or type(item['parent'])!=str or item['parent'] not in paths):
            raise ValueError('逐项给出唯一大写剖切代号、实际母视图、观察方向、位置和剖切类型')
        ids.add(item['id'])
        spec=dict(item,linework={})
        parent=spec['parent']
        if spec['kind']=='inclined':
            from section_inclined import inspect
            local_solid,row=inspect(solid,spec)
            view='F'
        else:
            view=spec.pop('view')
            row,=sections(solid,view,[spec],ellipse_rims=True)
        if row['status']!='planned':
            reason=row.get('reason') or row.get('linework',{}).get('reason') or '轮廓不明确'
            raise ValueError(f"{item['id']} 断面待核对，{reason}")
        if row['kind']=='half':
            from half_sheet import guides
            if view not in paths or half_inventory is None:raise ValueError('半剖所用基本视图缺失')
            local=guides(row,view,solid,half_inventory,mirrored,inv is not None)
            report,paths[view]=_plot(row,view,scale,local)
            taken[view].append(row['label_bounds'])
            report.update(side=row['side'],divider=row['divider'],trace=row['trace'])
            records[view]=dict(bounds=report['bounds'],half=report,hidden=0,
                               axes=sum('class="axis"' in s for s in paths[view]),
                               visible=sum('class="section-visible"' in s for s in paths[view]))
        elif row['kind']=='inclined':
            from projection_centers import inventory
            evidence=inventory(local_solid) if inv is not None else None
            report,ink=_plot(row,view,scale,evidence)
            report.update(view='inclined',frame=row['frame'],trace=row['trace'])
            if 'ribs' in row:
                report.update(ribs=row['ribs'],material_area_mm2=row['material_area_mm2'])
            parts.append((report,ink))
        else:
            parts.append(_plot(row,view,scale,inv))
        pending.append((parent,row))
    # Generate indicators last. A parent can itself be a half section.
    for parent,row in pending:
        paths[parent].extend(_indicator(row,scale,taken[parent]))
    for parent,boxes in taken.items():
        if not boxes:continue
        data=records[parent]
        data['ink_bounds']=data['bounds']
        data['bounds']=_bounds([p for b in [data['bounds'],*boxes] for p in (b[:2],b[2:])])
    return parts


def place(parts,width,height):
    gap=15.
    weights=[r['bounds'][2]-r['bounds'][0] for r,_ in parts]
    span=sum(weights)+gap*(len(parts)-1)
    new_width=max(width,span+16)
    align=max(-p['bounds'][1] for p,_ in parts)+height+6.
    ink=[]
    x=(new_width-span)/2
    for w,(p,rows) in zip(weights,parts):
        a,b,c,d=p['bounds']
        p['origin_mm']=[x-a,align]
        ink.append(f'<g id="cut-{p["id"]}" transform="translate({x-a:.7f} {align:.7f})">')
        ink.extend(rows)
        ink.append('</g>')
        x+=w+gap
    return new_width,align+8+max(p['bounds'][3] for p,_ in parts),ink
