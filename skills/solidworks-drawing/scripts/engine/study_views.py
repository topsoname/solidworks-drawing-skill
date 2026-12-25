"""Orthographic exercise plots from one solid. Model mm, SVG physical mm.

Obtain each view from a common model basis. Coalesce coincident drawing
intervals only after hidden-line removal. Never change the underlying edges.
"""
from collections import defaultdict
from math import atan2, ceil, cos, degrees, dist, pi, sin, tau

import projected_ellipse as ellipse
from projection_frame import AXES
from projection_intervals import _partition, number
from projection_centers import inventory, plan
from step_sight import _encode_edges, _project
from view_envelope import segments


def _conics(shapes):
    """Union circular/elliptical parameter intervals and join across the seam."""
    groups=defaultdict(list)
    for e in shapes:
        if 'a' in e:continue
        if 'radius' in e:
            a=b=e['radius']
            phi,t=0.,e['start_rad']%tau
        else:
            a,b=e['semi_major'],e['semi_minor']
            phi,t=ellipse.canonical(e['rotation_rad'],e['start_rad'])
        sample=(tuple(round(x,7) for x in e['center']),round(a,7),round(b,7),round(phi,11))
        groups[sample].append((t,e))
    for key,items in sorted(groups.items()):
        ref=items[0][1]
        spans=[]
        for t,e in items:
            spans.extend((start,start+e['sweep_rad'],e['visible']) for start in (t-tau,t))
        runs=_partition(tau,spans,1.e-7/key[1],tau)
        # Only close the artificial parameter seam. Keep other real gaps.
        if (len(runs)>1 and runs[0][0]<=1.e-9/key[1] and tau-runs[-1][1]<=1.e-9/key[1]
                and runs[0][2]==runs[-1][2]):
            runs[0][0]=runs.pop()[0]-tau
        for t,u,state in runs:
            if state=='missing':continue
            edge=dict(ref,start_rad=t%tau,sweep_rad=u-t,visible=state=='visible')
            if 'semi_major' in edge:
                edge['rotation_rad']=ellipse.canonical(ref['rotation_rad'],0)[0]
            yield edge


def strokes(shapes):
    """Make a plotting copy with visible priority and one dash phase per run."""
    src=list(shapes)
    return segments(e for e in src if 'a' in e)+list(_conics(src))


def _axes(e):
    if 'radius' in e:return e['radius'],e['radius'],0.
    return e['semi_major'],e['semi_minor'],e['rotation_rad']


def _point(e,t):
    if 'radius' not in e:return ellipse.point(e,t)
    x,y=e['center']
    return x+e['radius']*cos(t),y+e['radius']*sin(t)


def _extent(e):
    if 'a' in e:
        yield e['a']
        yield e['b']
        return
    a,b,phi=_axes(e)
    t=e['start_rad']
    w=e['sweep_rad']
    yield _point(e,t)
    yield _point(e,t+w)
    for q in (atan2(-b*sin(phi),a*cos(phi)),atan2(b*cos(phi),a*sin(phi))):
        for j in (q,q+pi):
            if (j-t)%tau<=w+1.e-10:yield _point(e,j)


def _coord(p,k):
    return f'{p[0]*k:.7f},{-p[1]*k:.7f}'


def path(e,scale=1.):
    """Exact SVG conics, including complete curves and negative screen Y."""
    if 'a' in e:return 'M'+_coord(e['a'],scale)+'L'+_coord(e['b'],scale)
    a,b,phi=_axes(e)
    start=e['start_rad']
    width=e['sweep_rad']
    line='M'+_coord(_point(e,start),scale)
    n=max(1,ceil(width/pi))
    for i in range(n):
        end=start+width*((i+1)/n)
        line+=f'A{a*scale:.7f} {b*scale:.7f} {-degrees(phi):.8f} 0 0 '+_coord(_point(e,end),scale)
    return line


def _plot(view,scale,shape,inv,hidden,centers,dimensions=None,profiles=()):
    from projection_saddles import merge,points
    paper=[]
    ink,other=_project(shape,view,prepared=True,paper=paper)
    if other!=len(paper):
        raise ValueError(f'{view} 有 {other-len(paper)} 条未解析的曲线，暂不生成可能缺线的图')
    curves=[r for r in merge(paper) if hidden or r['visible']]
    plots=[list(points(r,scale)) for r in curves]
    drawn=[e for e in strokes(ink) if hidden or e['visible']]
    if not drawn:raise ValueError('视图无轮廓')
    marks=[]
    if centers:
        infos=plan(inv,view,drawn,dict(scale=scale,hidden=hidden,inclined=True))
        from center_pattern import pattern
        for group in pattern(infos['traces'],scale,drawn):
            marks.append(dict(a=group[0][0],b=group[-1][1],lines=group))
    pts=[(x*scale,-y*scale) for e in drawn+marks for x,y in _extent(e)]
    pts.extend((x*scale,-y*scale) for chain in plots for x,y in chain)
    bounds=[f(axis) for f in (min,max) for axis in zip(*pts)]
    from hidden_pattern import plan as phase,style
    centerlines=[(m['a'],m['b'])for m in marks]
    styles={id(drawn[i]):style(row)for i,row in phase(drawn,scale,centerlines).items()}
    paths=[]
    for edges,width,mode in ((marks,.18,'axis'),([e for e in drawn if not e['visible']],.22,'hidden'),
                             ([e for e in drawn if e['visible']],.45,'visible')):
        for e in edges:
            dash=styles.get(id(e),'')
            ink_path=(''.join(path(dict(a=a,b=b),scale) for a,b in e['lines'])
                      if mode=='axis' else path(e,scale))
            paths.append(f'<path class="{mode}" d="{ink_path}" stroke-width="{width}"{dash}/>')
        if mode=='axis':continue
        for profile,pts in zip(curves,plots):
            if profile['visible']!=(mode=='visible'):continue
            dash=''
            if mode=='hidden':
                from hidden_pattern import _gaps
                length=sum(dist(a,b) for a,b in zip(pts,pts[1:]))*scale
                dash=style(dict(length=length,gaps=list(_gaps(length,[],set(),[],False))))
            d='M'+'L'.join(_coord(p,scale) for p in pts)
            paths.append(f'<path class="{mode}" d="{d}" stroke-width="{width}"{dash}/>')
    result=dict(bounds=bounds,visible=sum(e['visible'] for e in drawn+curves),
                hidden=sum(not e['visible'] for e in drawn+curves),axes=len(marks))
    if curves:result.update(intersections=curves,chord_error_mm=.003)
    if dimensions is not None:
        from study_measures import place
        labels,measured,box=place(dimensions,drawn,marks,plots,scale,bounds,view,profiles)
        paths.extend(labels)
        result.update(bounds=box,outline_bounds=bounds,dimensions=measured)
    return result,paths


def _layout(boxes,method,gap=18.):
    """Nest views on physical, aligned rows, not by bounding-box centres."""
    x,y,X,Y=boxes['F']
    pos={'F':(0.,0.)}
    extend=X
    order=('R','L','D','U') if method=='first' else ('L','R','U','D')
    for i,v in enumerate(order):
        if v not in boxes:continue
        a,b,c,d=boxes[v]
        if i==0:pos[v]=(x-gap-c,0.)
        if i==1:
            pos[v]=(X+gap-a,0.)
            extend=X+gap-a+c
        if i==2:pos[v]=(0.,y-gap-d)
        if i==3:pos[v]=(0.,Y+gap-b)
    if 'B' in boxes:pos['B']=(extend+gap-boxes['B'][0],0.)
    # Front, left, right and rear share the Z datum. Top and bottom share X.
    span=[[p[0]+boxes[v][j],p[1]+boxes[v][j+1]] for v,p in pos.items() for j in (0,2)]
    a,b=map(min,zip(*span))
    c,d=map(max,zip(*span))
    return {v:[x-a+8,y-b+8] for v,(x,y) in pos.items()},c-a+16,d-b+16


def render(solid,job):
    if not isinstance(job,dict) or set(job)-{'method','views','scale','centers','hidden','breakouts','sections','dimensions'}:
        raise ValueError('未知的正投影设置')
    method=job.get('method')
    if method not in ('first','third'):raise ValueError('练习须明确第一角法或第三角法')
    views=job.get('views')
    if (not isinstance(views,list) or not all(isinstance(v,str) and v in AXES for v in views)
            or 'F' not in views or len(set(views))!=len(views)):
        raise ValueError('以 F 为主视图，按需给出 U、D、L、R、B，每个投影限一次')
    hidden,centers=(job.get(k,True) for k in ('hidden','centers'))
    scale=number(job.get('scale',1.))
    if type(hidden)!=bool or type(centers)!=bool or scale<=0:raise ValueError('核对实虚线、中心线开关和比例')
    partial=job.get('breakouts',{})
    if not isinstance(partial,dict) or set(partial)-set(views):
        raise ValueError('局部剖的母视图不在本次练习图内')
    from half_sheet import aligned
    halves=aligned(job.get('sections',[]),views,partial)
    measures=job.get('dimensions',{})
    if (not isinstance(measures,dict) or set(measures)-set(views)
            or (set(partial)|halves)&set(measures)
            or any(not isinstance(seq,list) or not seq for seq in measures.values())):
        raise ValueError('练习尺寸仅用于本次输出的完整基本视图')
    profiles=()
    if any(isinstance(item,dict) and item.get('mark')=='counterbore'
           for group in measures.values() for item in group):
        from study_measures import stacks
        profiles=stacks(solid)
    shape=_encode_edges(solid) if set(views)-halves else None
    evidence=inventory(solid) if centers or halves else None
    inv=evidence if centers else None
    records={}
    paths={}
    for v in views:
        if v in halves:
            paths[v]=[]
            continue
        records[v],paths[v]=_plot(v,scale,shape,inv,hidden and v not in partial,centers,measures.get(v),profiles)
        if v in partial:
            from section_break import overlay
            result,paths[v]=overlay(solid,v,partial[v],scale,paths[v])
            records[v]['breakout']=result
    extra={}
    below=[]
    parts=[]
    if 'sections' in job:
        from section_sheet import prepare,place
        parts=prepare(job['sections'],solid,records,paths,scale,inv,half_inventory=evidence)
        by_id={item['id']:item for item,_ in parts}
        by_id.update({records[v]['half']['id']:records[v]['half'] for v in halves})
        extra.update(sections=[by_id[s['id']] for s in job['sections']])
    origins,w,h=_layout({v:r['bounds'] for v,r in records.items()},method)
    if parts:
        before=w
        w,h,below=place(parts,w,h)
        for p in origins.values():p[0]+=(w-before)*.5
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.5f}mm" height="{h:.5f}mm" viewBox="0 0 {w:.5f} {h:.5f}">',
         f'<title>Orthographic study, {method} angle, scale {scale:g}</title>',
         '<rect width="100%" height="100%" fill="white"/>',
         '<g stroke="#142131" fill="none">']
    for v in views:
        ox,oy=origins[v]
        records[v]['origin_mm']=[ox,oy]
        if v in halves:records[v]['half']['origin_mm']=[ox,oy]
        svg.append(f'<g id="{v}" transform="translate({ox:.7f} {oy:.7f})">')
        svg.extend(paths[v])
        svg.append('</g>')
    svg.extend(below)
    svg.append('</g></svg>')
    return '\n'.join(svg),dict(views=records,method=method,size_mm=[w,h],scale=scale,**extra)
