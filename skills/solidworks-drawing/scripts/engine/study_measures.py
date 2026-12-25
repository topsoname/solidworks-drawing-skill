"""Model-space dimensions on local exercise sheets, independent of native drawings.

Only a visible straight edge, visible circular rim or proved axis can
supply a witness. A requested radius selects a rim. The measured geometry
supplies its value. No display overrides, fit choices or inferred machining.
"""
from math import ceil,cos,dist,hypot,pi,sin,sqrt,tau
from projection_intervals import number,xy
from sheet_layout import inside,overlap,crosses


_E=2.e-5
_H=3.6
_A=2.75


def _num(v):
    v=round(v,5)
    if v<=0:raise ValueError('尺寸应为正')
    return ('%.5f'%v).rstrip('0').rstrip('.')


def _width(label):
    return 1.+sum(1.15 if c=='.' else 3.35 if c in 'Φ↧' else 2.32 for c in label)


def _on(p,a,b):
    x,y=p
    u,v=b[0]-a[0],b[1]-a[1]
    k=hypot(u,v)
    return (k>_E and abs((x-a[0])*v-(y-a[1])*u)<=_E*k and
            -_E*k<=(x-a[0])*u+(y-a[1])*v<=(k+_E)*k)


def _support(p,d,edges,marks):
    """An explicit centre means an axis, never a nearby hole edge."""
    if isinstance(p,dict):
        if set(p)!={'center'}:raise ValueError('定位到孔心时给出 center')
        q=xy(p['center'])
        if (any(e.get('visible') and 'radius' in e and dist(q,e['center'])<_E for e in edges)
                or any(abs(e['a'][d]-e['b'][d])<_E and _on(q,e['a'],e['b']) for e in marks)):
            return q
        raise ValueError('该投影无法确认孔心或轴线')
    from study_views import _extent
    q=xy(p)
    for e in edges:
        if not e.get('visible'):continue
        if 'a' in e and _on(q,e['a'],e['b']):return q
        if 'a' not in e and any(dist(t,q)<_E for t in _extent(e)):return q
    raise ValueError('请在实际可见轮廓上选择端点或明确使用中心线')


def _paper(p,k):
    return p[0]*k,-p[1]*k


def _obstacles(edges,marks,additional,scale):
    from study_views import _point,_axes
    for e in edges+marks:
        if 'a' in e:
            yield (*_paper(e['a'],scale),*_paper(e['b'],scale))
            continue
        n=max(2,ceil(e['sweep_rad']*sqrt(max(_axes(e)[:2])*scale/.32)))
        if n>5000:raise ValueError('练习图圆弧过大')
        prev=_paper(_point(e,e['start_rad']),scale)
        for j in range(1,n+1):
            p=_paper(_point(e,e['start_rad']+e['sweep_rad']*j/n),scale)
            yield (*prev,*p)
            prev=p
    for pts in additional:
        for p,q in zip(pts,pts[1:]):yield (*_paper(p,scale),*_paper(q,scale))


def _text(x,y,s,vertical=False):
    w=_width(s)/2
    box=(x-4.1,y-w,x+.36,y+w) if vertical else (x-w,y-4.1,x+w,y+.36)
    rot=' transform="rotate(-90 %.5f %.5f)"'%(x,y) if vertical else ''
    tag=(f'<text x="{x:.5f}" y="{y:.5f}"{rot} font-size="{_H}" '
         f'font-family="Arial, sans-serif" text-anchor="middle" fill="#142131" stroke="none">{s}</text>')
    return box,tag


def _head(a,u,style='in'):
    x,y=a
    if style=='dot':
        return (x-.52,y-.52,x+.52,y+.52),f'<circle cx="{x}" cy="{y}" r=".46" fill="#142131" stroke="none"/>'
    dx,dy=u
    x1=x+_A*dx
    y1=y+_A*dy
    h=.39
    p=[(x,y),(x1-h*dy,y1+h*dx),(x1+h*dy,y1-h*dx)]
    path='M'+'L'.join('%.5f,%.5f'%q for q in p)+'Z'
    bounds=[f(c) for f in (min,max) for c in zip(*p)]
    return tuple(bounds),f'<path d="{path}" fill="#142131" stroke="none"/>'


def _line(line):
    return '<path d="M%.5f,%.5fL%.5f,%.5f"/>'%line


def _frame(data):
    for x,y,u,v in data:
        yield x,y
        yield u,v


def _derive(item,edges,marks,k):
    d=int('y' in item)
    if set(item)-{'id','xy'[d],'side'}:raise ValueError('只用 x 或 y 指定一条尺寸链')
    points=item['xy'[d]]
    if not isinstance(points,list) or len(points)<2:raise ValueError('一条尺寸链至少有两个站位')
    points=[_support(p,d,edges,marks) for p in points]
    if points[0][d]>points[-1][d]:points.reverse()
    if any(a[d]+_E>=b[d] for a,b in zip(points,points[1:])):
        raise ValueError('连续尺寸链必须按同一方向逐段接续')
    return d,points


def _chain(i,d,points,k,limits,dirn,level):
    """Keep short segments centred, share a dot when neighbouring heads compete."""
    def uv(p):return (p[1]*k,p[0]*k) if d else (p[0]*k,-p[1]*k)
    def pos(x,y):return (y,-x) if d else (x,y)
    side=('left','right') if d else ('top','bottom')
    sign=(-1,1)[dirn]
    base=limits[1-d+dirn*2]+sign*(8.5+7*level)
    pts=list(map(uv,points))
    spans=[q[0]-p[0] for p,q in zip(pts,pts[1:])]
    small={j for j,l in enumerate(spans) if l<2*_A+2.1}
    tags=[]
    text=[]
    arrows=[]
    lines=[]
    values=[]
    end=len(spans)
    for j,(t,r) in enumerate(pts):
        if abs(base-r)<2:raise ValueError('尺寸线不能压住尺寸界线起点')
        lines.append((*pos(t,r+sign*.65),*pos(t,base+sign*1.65)))
    for j,length in enumerate(spans):
        value=points[j+1][d]-points[j][d]
        label=_num(value)
        a,b=pts[j][0],pts[j+1][0]
        wide=length>=_width(label)+.6
        if not wide and j not in (0,end-1):return None
        shift=1 if j and not wide else -1
        mid=(a+b)/2 if wide else ((a if shift==-1 else b)+shift*(4.3+_width(label)*.5))
        box,tag=_text(*pos(mid,base-.96),label,bool(d))
        text.append(box)
        tags.append(tag)
        values.append(dict(value_mm=float(label),inside=wide,ends=[]))
        for m,(p,s) in enumerate(((a,1),(b,-1))):
            shared=0<j+m<end
            if shared and (j+m in small or j+m-1 in small):
                kind='dot'
                if not m:
                    values[-1]['ends'].append(kind)
                    continue
            else:kind='out' if j in small else 'in'
            left=kind=='out'
            u=pos(-s if left else s,0)
            rect,tag=_head(pos(p,base),u,kind)
            arrows.append(rect)
            tags.append(tag)
            values[-1]['ends'].append(kind)
        extra=4.+_width(label) if not wide else 0.
        if j==0 and j in small:a-=max(4.,extra if shift<0 else 0.)
        if j==end-1 and j in small:b+=max(4.,extra if shift>0 else 0.)
        lines.append((*pos(a,base),*pos(b,base)))
    return (dict(id=i,side=side[dirn],level=level,stations=points,segments=values),
            text,arrows,lines,tags)

def stacks(solid):
    """Extract the STEP wall profiles once for all selected entrances."""
    from step_preflight import solid_geometry
    from turret_physical_bores import build_holes
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(solid,props)
    return build_holes(solid_geometry(solid,'mm',props.Mass()))['solid_profiles']


def _step(rims,view,profiles):
    from projection_frame import AXES,_basis
    u,v,n=AXES[view]
    def at(p,i):return p[abs(i)-1]*(1 if i>0 else -1)
    def projects(pt):
        return (at(pt,u),at(pt,v))
    sizes=set()
    for c,r,_ in rims:
        candidates=[]
        for stack in profiles:
            q=stack.get('entry',{})
            if (q.get('mode')!='open' or dist(projects(q['center']),c)>_E
                    or abs(q['diameter']-2*r)>_E or dist(q['normal'],_basis(n))>_E):
                continue
            candidates.append(stack)
        if len(candidates)!=1:raise ValueError('须从唯一正视的真实大孔入口标沉孔')
        profile=candidates[0]
        layers=profile['stages']
        if (len(layers)!=2 or layers[0]['end']!='shoulder'
                or layers[0]['diameter']<=layers[1]['diameter']
                or profile['kind'] not in ('stepped_through','stepped_point_blind','stepped_flat_blind')):
            raise ValueError('不能把贯穿段、交叉油孔或多级孔标为单级沉孔')
        sizes.add((profile['kind'],layers[0]['to_mm'],layers[1]['diameter'],profile['depth_mm']))
    if len(sizes)!=1:raise ValueError('同组沉孔的深度、底孔或终止条件不一致')
    kind,depth,small,bottom=sizes.pop()
    return dict(depth_mm=depth,core_mm=small,through=kind=='stepped_through',core_depth_mm=bottom)


def _rims(item,edges):
    if set(item)!={'id','centers','radius','mark'} or item['mark'] not in ('diameter','radius','counterbore'):
        raise ValueError('明确指定真实圆边的圆心、半径和标注方式')
    if not isinstance(item['centers'],list) or not item['centers']:raise ValueError('缺少圆心')
    centers=list(map(xy,item['centers']))
    result=[]
    selector=number(item['radius'])
    for c in centers:
        if any(dist(c,q)<_E for q,_,_ in result):raise ValueError('重复圆心不能增加标注数量')
        matched=[e for e in edges if e['visible'] and 'radius' in e and dist(c,e['center'])<_E
                 and abs(e['radius']-selector)<_E and e['sweep_rad']>1.e-6]
        radii={round(e['radius'],6) for e in matched}
        if len(radii)!=1:raise ValueError('未找到唯一的可见圆边')
        r,=radii
        if item['mark']!='radius' and not any(e['sweep_rad']>=tau-1.e-6 for e in matched):
            raise ValueError('当前视图不见完整圆口，核对主投影或使用圆弧半径')
        result.append((c,r,matched))
    if len({r for _,r,_ in result})!=1:raise ValueError('不能合并不同半径的圆边')
    return result


def _round_options(item,rims,k,step):
    dia=item['mark']!='radius'
    value=rims[0][1]*(2 if dia else 1)
    label=((str(len(rims))+'×') if len(rims)>1 else '')+('Φ' if dia else 'R')+_num(value)
    if step:label+='↧'+_num(step['depth_mm'])
    length=_width(label)+1.6
    for c,r,edges in rims:
        x,y=_paper(c,k)
        for e in edges:
            t=e['start_rad']
            arc=e['sweep_rad']
            angles=[t+arc*.5]
            for j in (30,45,60,120,135,150,210,225,240,300,315,330,15,165,195,345):
                if arc>=tau-1.e-6 or .035<(j*pi/180-t)%tau<arc-.035:angles.append(j*pi/180)
            for a in angles:
                u,v=cos(a),-sin(a)
                if abs(v)<.08:continue
                p=(x+k*r*u,y+k*r*v)
                rect,tag=_head(p,(u,v))
                left=-1 if u<0 else 1
                for offset in (6.,9.,12.,16.,21.,26.,34.,45.):
                    tx,ty=p[0]+offset*u,p[1]+offset*v
                    box,text=_text(tx+.5*left*length,ty-.96,label)
                    lines=[(*p,tx,ty),(tx,ty,tx+left*length,ty)]
                    entry=dict(id=item['id'],mark=item['mark'],value_mm=value,
                               centers=[o for o,_,_ in rims],picked=c,tip_mm=list(p),
                               length_mm=offset)
                    entry.update(step)
                    yield (entry,[box],[rect],lines,[tag,text])


def _collides(rects,lines):
    return any(inside(line,r) for r in rects for line in lines)


def _overlaps(first,other):
    return any(overlap(t,r) for t in first for r in other)


def _score(option,near,placed,boxes,labels,witnesses):
    row,text,heads,lines,_=option
    common=[line for line in lines[:len(row.get('stations',()))] if any(
        _aligned(line,prev) for prev in witnesses)]
    if (any(_overlaps([a],text[n+1:]) for n,a in enumerate(text))
            or _overlaps(text+heads,boxes) or _collides(text,near)
            or _collides(text+heads,placed) or _collides(boxes,[s for s in lines if s not in common]) or _collides(labels,common)
            or _collides(text,lines) or _overlaps(heads,text)):
        return
    crossings=sum(crosses(a,b) for a in lines for b in placed)
    if 'segments' in row:
        witness=lines[:len(row['stations'])]
        return (row['level']*21.+sum(hypot(c-a,d-b) for a,b,c,d in witness)*.36+
                6*crossings+sum(crosses(a,b) for a in witness for b in near)*1.45)
    if _collides([(*text[0][:2],text[0][2],text[0][3]+1.55)],near):
        return
    a,b,c,d=lines[0]
    w=row['length_mm']
    # Check the road just beyond the tip rather than rejecting the target itself.
    first=(a+(c-a)*.5/w,b+(d-b)*.5/w,c,d)
    if any(_aligned(first,q) or crosses(first,q) and inside(q,heads[0]) for q in near):return
    return w+7*crossings+6*sum(crosses(first,q) for q in near)+1.5*abs(abs(c-a)-abs(d-b))/w


def _aligned(a,b):
    # Same-side independent spans must not extend onto one another. Allow a
    # common witness, never an overlaid dimension line or merged arrow flank.
    for i in (0,1):
        j=1-i
        if abs(a[j]-a[j+2])+abs(b[j]-b[j+2])+abs(a[j]-b[j])<.08:
            if min(max(a[i],a[i+2]),max(b[i],b[i+2]))>max(min(a[i],a[i+2]),min(b[i],b[i+2]))+.1:
                return True
    return False


def place(requests,edges,marks,additional,scale,limits,view=None,profiles=()):
    """Joint paper allocation for one exercise view. No writes on failure."""
    if not isinstance(requests,list) or not requests:raise ValueError('给出待标的尺寸清单')
    near=list(_obstacles(edges,marks,additional,scale))
    placed=[]
    boxes=[]
    labels=[]
    witnesses=[]
    paths=['<g class="measures" stroke-width=".18">']
    completed=[]
    names=set()
    controls=set()
    work=[]
    for item in requests:
        if (not isinstance(item,dict) or not isinstance(item.get('id'),str) or not item['id'].strip()
                or item['id'] in names):raise ValueError('尺寸任务须有唯一名称')
        name=item['id']
        names.add(name)
        if 'centers' in item:
            rims=_rims(item,edges)
            keys=[('rim',c,r) for c,r,e in rims]
            work.append((1,len(rims),name,item,rims))
        else:
            d,pts=_derive(item,edges,marks,scale)
            keys=[('xy'[d],p,q) for p,q in zip(pts,pts[1:])]
            work.append((0,pts[-1][d]-pts[0][d],name,item,(d,pts)))
        if any(key in controls for key in keys):raise ValueError('同一尺寸重复指定')
        controls.update(keys)
    dimension_lines=[]
    for circular,_,name,item,task in sorted(work):
        best=None
        if circular:
            sizes=_step(task,view,profiles) if item['mark']=='counterbore' else {}
            options=_round_options(item,task,scale,sizes)
        else:
            d,pts=task
            sides=('left','right') if d else ('top','bottom')
            choice=item.get('side')
            if 'side' in item and choice not in sides:raise ValueError('尺寸线方向和标注侧不匹配')
            options=(_chain(name,d,pts,scale,limits,j,h)
                     for h in range(9) for j,side in enumerate(sides) if not choice or choice==side)
        for cand in options:
            if not cand:continue
            if circular and best and cand[0]['length_mm']>best[0]:continue
            if not circular and best and cand[0]['level']*21.>best[0]:break
            if not circular and any(_aligned(a,b) for a in cand[3][len(pts):] for b in dimension_lines):
                continue
            score=_score(cand,near,placed,boxes,labels,witnesses)
            if score is not None and (not best or score<best[0]):best=score,cand
        if best is None:raise ValueError(f'{name} 缺少清晰落点，请更换视图、调整尺寸链或放大比例')
        _,(row,txt,heads,lines,tags)=best
        if not circular:
            dimension_lines.extend(lines[len(pts):])
            witnesses.extend(lines[:len(pts)])
        paths.extend(_line(line) for line in lines)
        paths.extend(tags)
        boxes.extend(txt+heads)
        labels.extend(txt)
        placed.extend(lines)
        completed.append(row)
    paths.append('</g>')
    extent=list(_frame([limits,*placed,*boxes]))
    span=[f(axis) for f in (min,max) for axis in zip(*extent)]
    return paths,completed,span
