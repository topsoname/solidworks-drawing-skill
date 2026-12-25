"""Read grids of independent orthographic exercises without answer data.

The input explicitly identifies panel order and projection convention. Do
not infer an object from its neighbours. Fit common stations only to the
precision of the print, then check the recovered solid against *unfitted*
observations. Neither these coordinates nor their volumes are design data.
"""
from copy import deepcopy
from math import dist
from pathlib import Path
from statistics import median
import cv2
import numpy as np

from projection_frame import AXES
from sketch_scan import read_image,review


def _rectangles(gray,layout):
    """Find complete exterior contours, with short detached strokes left in."""
    ink=cv2.morphologyEx((gray<190).astype('uint8'),cv2.MORPH_CLOSE,
                         np.ones((3,3),np.uint8))
    stats=cv2.connectedComponentsWithStats(ink)[2][1:]
    pieces=[]
    needed=sum(map(len,layout))*3
    for x,y,w,h,n in sorted(stats,key=lambda r:-int(r[2])*int(r[3])):
        x,y,w,h=map(int,(x,y,w,h))
        if min(w,h)<42:continue
        if any(i<=x and j<=y and x+w<=m and y+h<=l for i,j,m,l in pieces):continue
        if len(pieces)==needed:
            # Tiny question text is permitted in the gutters only.
            if min(w,h)<.4*min(min(m-i,l-j) for i,j,m,l in pieces):continue
            raise ValueError('视图数超过题目布局，请确认有无其他图或多余轮廓')
        pieces.append((x,y,x+w,y+h))
    if len(pieces)!=needed:raise ValueError('未能分离全部视图，请检查分辨率和图间空白')
    pieces.sort(key=lambda r:r[1]+r[3])
    rects={}
    bottom=0
    for row in layout:
        count=3*len(row)
        strip,pieces=pieces[:count],pieces[count:]
        if min(r[1] for r in strip)<=bottom:raise ValueError('行间界限或题图上缘不清')
        bottom=max(r[3] for r in strip)
        strip.sort(key=lambda r:r[0]+r[2])
        right=0
        for name in row:
            block,strip=strip[:3],strip[3:]
            x,y,X,Y=(func(col) for col,func in zip(zip(*block),(min,min,max,max)))
            if x<=right or X>=gray.shape[1] or Y>=gray.shape[0]:
                raise ValueError('相邻组有重叠或题图被裁切')
            right=X
            rects[name]=[max(0,x-4),max(0,y-4),min(gray.shape[1],X+4),min(gray.shape[0],Y+4)]
    return rects


def _pitch(stations,groups,gap):
    """Regularize nearly equal successive steps only with two-view support."""
    base=stations[:]
    changes=[]
    i=0
    while i+2<len(base):
        if any(len({r[4] for r in g})<2 for g in groups[i:i+3]):
            i+=1
            continue
        end=i+2
        while end<len(base):
            if len({r[4] for r in groups[end]})<2:break
            step=(base[end]-base[i])/(end-i)
            if any(abs(base[k]-(base[i]+(k-i)*step))>gap/2 for k in range(i+1,end)):break
            end+=1
        j=end-1
        if j==i+1:
            i+=1
            continue
        step=(base[j]-base[i])/(j-i)
        for k in range(i+1,j):
            stations[k]=base[i]+step*(k-i)
            if abs(stations[k]-base[k])>1.e-6:
                changes.append([round(base[k],5),round(stations[k],5)])
        i=j
    return changes


def _on_page(r,p):
    return [round(z+d/s,2) for z,d,s in zip(r['origin'],(p[0],-p[1]),r['stretch'])]


def register(raw,stroke,*,reading=None):
    """Associate signed coordinates across the two projections of each axis."""
    given=deepcopy(raw)
    groups=[[] for _ in range(3)]
    endpoints=[]
    for v,ink in given.items():
        for kind,segments in ink.items():
            for original,line in zip(raw[v][kind],segments):
                endpoints.append((original,line))
                for p in line:
                    for k,w in enumerate(AXES[v][:2]):
                        sign=1 if w>0 else -1
                        groups[abs(w)-1].append((p[k]*sign,p,k,sign,v,tuple(p)))
    gap=min(4.,max(.64,.345*stroke))
    info={}
    for axis,samples in zip('xyz',groups):
        runs=[]
        for r in sorted(samples,key=lambda t:t[0]):
            if not runs or r[0]-runs[-1][0][0]>gap:runs.append([])
            runs[-1].append(r)
        stations=[median(r[0] for r in g) for g in runs]
        for i,(a,b) in enumerate(zip(stations,stations[1:])):
            if b-a>=stroke:continue
            if reading is not None:
                near={r[4:6] for run in runs[i:i+2] for r in run}
                reading['misaligned']=dict(axis=axis,levels_px=[a,b],ends=[
                    dict(view=k,at=_on_page(reading['registration'][k],p))
                    for k,p in sorted(near)])
            raise ValueError('相邻投影位置接近线宽，不能自动并线')
        changes=_pitch(stations,runs,gap)
        info[axis]=dict(stations_px=stations,pitch_adjustments_px=changes)
        for g,h in zip(runs,stations):
            for _,p,k,sign,_,_ in g:p[k]=h*sign
    shift=max(dist(a,b) for raw_line,line in endpoints for a,b in zip(raw_line,line))
    limit=max(.85,min(4.,.45*stroke))
    if shift>limit or any(dist(*line)<=2*limit for _,line in endpoints):
        raise ValueError('图线配准偏差过大或短棱无法分辨')
    return given,dict(axes=info,max_move_px=shift,residual_tolerance_px=limit)


def equal_spacing(reading):
    """Propose a *conditional* interpretation of a slightly distorted print.

    Both projections must have independently seen every station of the
    same pitch. A successful hypothesis is not a match to the unaltered
    observations. Keep the uncorrected ink and point out the displaced ends.
    """
    raw=reading['observed']
    info=reading['registration']
    stroke=min(r['stroke']*min(r['stretch']) for r in info.values())
    coords=deepcopy(raw)
    samples=[{} for i in range(3)]
    pairs=[]
    for view in coords:
        for kind,edges in coords[view].items():
            for measured,segment in zip(raw[view][kind],edges):
                pairs.append((view,measured,segment))
                for p in segment:
                    for k,d in enumerate(AXES[view][:2]):
                        sign=1 if d>0 else -1
                        samples[abs(d)-1].setdefault(view,[]).append((p[k]*sign,p,k,sign))
    evidence=[]
    for axis in samples:
        if len(axis)!=2:return
        votes=[]
        for observations in axis.values():
            levels=sorted({r[0] for r in observations})
            start,stop=levels[0],levels[-1]
            # Check levels, not the number of times an endpoint was repeated.
            for count in range(1,9):
                step=(stop-start)/count
                if step<6*stroke:break
                indices=[round((x-start)/step) for x in levels]
                errors=[abs(start+j*step-x) for x,j in zip(levels,indices)]
                if (len(set(indices))==count+1 and max(errors)<=min(stroke,.05*step)
                        and sum(errors)<=.55*stroke*len(errors)):
                    votes.append((count,start,stop))
                    break
        if len(votes)!=2 or votes[0][0]!=votes[1][0]:return
        count=votes[0][0]
        start,stop=(sum(v[k] for v in votes)/2 for k in (1,2))
        step=(stop-start)/count
        for obs in axis.values():
            for x,p,k,sign in obs:
                j=round((x-start)/step)
                if not 0<=j<=count or abs(start+j*step-x)>stroke:return
                p[k]=sign*(start+j*step)
        evidence.append(dict(views=list(axis),intervals=count,pitch_px=step))
    if not any(r['intervals']>=3 for r in evidence):return
    limit=max(.85,min(4.,.45*stroke))
    changes=[]
    seen=set()
    for name,line,moved in pairs:
        if dist(*moved)<3*stroke:return
        for p,q in zip(line,moved):
            shift=dist(p,q)
            if shift>1.3*stroke:return
            tag=name,tuple(p)
            if tag in seen or shift<=limit:continue
            seen.add(tag)
            changes.append(dict(view=name,at=_on_page(info[name],p),
                                proposed=_on_page(info[name],q),move_px=shift))
    if not changes:return
    return coords,dict(axes=evidence,residual_tolerance_px=limit,
                       max_move_px=max(q['move_px'] for q in changes),moved_ends=changes)


def scan(job,folder):
    if set(job)-{'image','layout','expect','method'}:
        raise ValueError('图片只接受投影法、题型和按行排列的各组名称')
    method=job.get('method')
    if method not in ('first','third'):raise ValueError('图片须标明第一角法或第三角法')
    layout=job.get('layout')
    if not isinstance(layout,list) or not layout or not all(isinstance(r,list) and r for r in layout):
        raise ValueError('按从上到下、从左到右的顺序给各行名称')
    names=[k for row in layout for k in row]
    if (len(names)>8 or any(not isinstance(k,str) or not k.strip() or k.strip()!=k
            or not k.isprintable() or len(k)>14 for k in names) or len(set(names))!=len(names)):
        raise ValueError('一次给一到八组，不可重名')
    filename=job['image']
    if (not isinstance(filename,str) or not filename.strip() or ':' in filename or
            filename.startswith(('/','\\')) or '..' in filename.replace('\\','/').split('/')):
        raise ValueError('仅支持题目所在文件夹内的图片')
    root=Path(folder or '.').resolve()
    path=(root/filename).resolve()
    if root not in path.parents:raise ValueError('只识别本地题图')
    gray=read_image(path)
    try:rects=_rectangles(gray,layout)
    except ValueError as exc:return {key:dict(reason=str(exc)) for key in names}
    out={}
    for key,rect in rects.items():
        x,y,X,Y=rect
        reading=review(gray[y:Y,x:X],method=method)
        row=out[key]=dict(rect_px=rect,issues=reading['issues'])
        if 'registration' in reading:
            row['registration']=reading['registration']
            for r in row['registration'].values():
                r['origin']=[r['origin'][0]+x,r['origin'][1]+y]
                for box in r['unread']:
                    box[0]+=x
                    box[1]+=y
            row['observed']=reading['observations']['given']
        if reading['state']!='traced':
            row['reason']='题图存在未辨认的线迹或投影关系'
            continue
        try:
            stroke=min(r['stroke']*min(r['stretch']) for r in row['registration'].values())
            row['given'],row['fit']=register(row['observed'],stroke,reading=row)
        except ValueError as exc:
            row['reason']=str(exc)
            guess=equal_spacing(row)
            if guess:
                corrected,trial=guess
                row['pitch_trial']=dict(trial,proposed=corrected)
    return out


def recheck(models,reading):
    """Both visibility methods must still match the original linework."""
    from projection_shadow import independent
    from view_envelope import check
    rows={v:dict(lines=ink) for v,ink in reading['observed'].items()}
    eps=reading['fit']['residual_tolerance_px']
    accepted=[]
    for model in models:
        try:
            if any(q['length'] for q in check(model['body'],rows,eps).values()):continue
            independent(model['shape'],rows,eps)
        except (ValueError,RuntimeError,OverflowError):continue
        accepted.append(model)
    reading['raw_checks']=dict(checked=len(models),matched=len(accepted))
    return accepted


def pixel_units(value):
    """Rename model-space quantities without changing actual sheet lengths."""
    if isinstance(value,dict):
        keys={'volume_mm3':'volume_px3','span_on_sheet_mm':'span_px'}
        return {keys.get(k,k.removesuffix('_mm')+'_px' if k.endswith('_mm') else k):
                pixel_units(v) for k,v in value.items()}
    if isinstance(value,list):return [pixel_units(v) for v in value]
    return value


def mark_trial(shapes,reading):
    """Locate residuals at the original stroke threshold, even after a trial."""
    from view_envelope import check
    from sketch_scan import _source_marks
    from step_sight import _encode_edges
    raw={v:dict(lines=r) for v,r in reading['observed'].items()}
    records=[]
    for shape in shapes:
        checks=check(_encode_edges(shape),raw,reading['pitch_trial']['residual_tolerance_px'])
        records.append(dict(error_length_px=sum(r['length'] for r in checks.values()),
                            source_marks=_source_marks(checks,reading['registration'])))
    return records


def _suspect_ends(key,reading,width,y,trial):
    """Circles identify suspect endpoints on the original trace, not a model."""
    from html import escape
    marks=reading['pitch_trial']['moved_ends'] if trial else reading['misaligned']['ends']
    caption=('圈出偏移超过读线误差的端点' if trial else
             '沿 '+reading['misaligned']['axis'].upper()+' 核对相近的投影位置')
    groups=list(dict.fromkeys(q['view'] for q in marks))
    lines=[f'<text font-size="4" fill="#993517" x="10" y="{y+7}">'
           +escape(key)+'   待核原图   /   '+caption+'</text>']
    y+=13
    step=(width-20)/len(groups)
    for col,view in enumerate(groups):
        r=reading['registration'][view]
        def original(p):
            return tuple(z+d/s for z,d,s in zip(r['origin'],(p[0],-p[1]),r['stretch']))
        ls=[(original(a),original(b),kind) for kind,path in reading['observed'][view].items()
            for a,b in path]
        pts=[p for a,b,k in ls for p in (a,b)]
        x0,y0=map(min,zip(*pts))
        x1,y1=map(max,zip(*pts))
        scale=min((step-12)/(x1-x0),48/(y1-y0))
        def at(p):
            return (10+step*(col+.5)+scale*(p[0]-(x0+x1)/2),y+scale*(p[1]-y0))
        for a,b,kind in ls:
            p,q=at(a),at(b)
            dash=' stroke-dasharray="2 1"' if kind=='hidden' else ''
            lines.append(f'<path d="M{p[0]} {p[1]}L{q[0]} {q[1]}" fill="none" '
                         f'stroke="#203952" stroke-width=".38"{dash}/>')
        seen=[]
        for row in marks:
            if row['view']!=view:continue
            x,z=at(row['at'])
            if any(dist((x,z),p)<1.8 for p in seen):continue
            seen.append((x,z))
            lines.append(f'<circle cx="{x}" cy="{z}" r="2.15" fill="none" '
                         'class="check-station" stroke="#bc3e14" stroke-width=".55"/>')
        lines.append(f'<text x="{10+step*(col+.5)}" y="{y+55}" fill="#183349" '
                     f'font-size="4" text-anchor="middle">{view}</text>')
    return lines,y+62


def review_rows(sets,width,y):
    """Pair the original trace and a conditional change on one common scale."""
    from html import escape
    from itertools import groupby
    names=dict(F='主视',L='左视',R='右视',U='俯视',B='后视',D='仰视')
    paths=[]
    def word(x,y,text,colour='#183349',size=3.9):
        paths.append(f'<text x="{x:.3f}" y="{y:.3f}" font-size="{size}" fill="{colour}">{escape(text)}</text>')
    def stroke(p,q,kind,colour,weight=.38):
        if kind=='missing':return
        dash=' stroke-dasharray="2 .85"' if kind=='hidden' else ''
        paths.append(f'<path d="M{p[0]:.4f} {p[1]:.4f}L{q[0]:.4f} {q[1]:.4f}" '
                     f'stroke="{colour}" stroke-width="{weight}"{dash} fill="none"/>')
    subtitle=False
    for key,r in sets.items():
        if r['status']!='review':continue
        reading=r.get('reading',{})
        if 'conditional' in r or 'misaligned' in reading:
            added,y=_suspect_ends(key,reading,width,y,'conditional' in r)
            paths.extend(added)
        marks=reading.get('envelope_trial',{}).get('source_marks',[])
        if not marks:continue
        if len(marks)>6 and len({q['view'] for q in marks})>1:
            paths.append(f'<text x="10" y="{y+7:.4f}" font-size="4" fill="#993517">'
                         +escape(key)+'   多个方向差异较大，须重新辨认内部结构</text>')
            y+=13
            continue
        if not subtitle:
            subtitle=True
            paths.append(f'<path d="M10 {y}h{width-20}" stroke="#bfd0db" stroke-width=".38"/>')
            word(10,y+8,'待核   /   图线与投影交集的差异','#9c380f',4.6)
            word(10,y+15,'仅表示这一候选的差异，仍可能有其他结构。')
            y+=20
        for v,group in groupby(marks,key=lambda m:m['view']):
            group=list(group)
            info=reading['registration'][v]
            def page(p):
                return tuple(c+s/u for c,s,u in zip(info['origin'],(p[0],-p[1]),info['stretch']))
            traces=[(page(a),page(b),kind) for kind,edges in reading['observed'][v].items()
                    for a,b in edges]
            predicted=[(page(q['a']),page(q['b']),'visible' if q['visible'] else 'hidden')
                       for q in reading['envelope_trial']['projected'][v]]
            points=([p for a,b,k in traces+predicted for p in (a,b)]+
                    [p for g in group for p in g['ends']])
            x0,y0=map(min,zip(*points))
            x1,y1=map(max,zip(*points))
            scale=min((width*.46-12)/(x1-x0),49/(y1-y0))
            h=(y1-y0)*scale
            w=(x1-x0)*scale
            xstart=width*.25-w/2
            word(10,y+6,key+'   '+names[v]+'   /   题图线迹','#00675e')
            word(width/2+3,y+6,'投影交集试算','#9c380f')
            y+=11
            for part,state in enumerate(('drawing','candidate')):
                def xy(p):
                    return (xstart+width*.5*part+scale*(p[0]-x0),y+scale*(p[1]-y0))
                for a,b,kind in (predicted if part else traces):stroke(xy(a),xy(b),kind,'#203952')
                for mark in group:
                    a,b=map(xy,mark['ends'])
                    stroke(a,b,mark[state],'#bc3e14',.7)
            y+=h+8
    return paths,y
