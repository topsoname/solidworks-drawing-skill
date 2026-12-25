"""Recover straight strokes from clean, unannotated two- or three-view exercises.

This is a reading aid for orthogonal, aligned exercise figures. It never
fits nominal dimensions. Source observations, scale corrections, and
regions with unexplained ink remain separate from projected candidates.
"""
from math import dist
import numpy as np
import cv2


def _runs(t):
    changes=np.flatnonzero(np.diff(np.r_[False,t,False].astype('int8')))
    return changes.reshape(-1,2)


def panels(gray,threshold=190,*,with_origin=False,pair=None,method='first'):
    """Isolate only the requested figures. Nested contours are their features."""
    a=np.asarray(gray)
    if a.ndim!=2 or a.dtype!=np.uint8 or min(a.shape)<150:
        raise ValueError('需要只含基本视图的清晰本地灰度题图')
    if type(threshold)!=int or not 30<=threshold<=230:raise ValueError('灰度阈值无效')
    h,w=a.shape
    if h*w>12000000 or max(h,w)>7000:raise ValueError('请先裁到仅含本题的基本视图，图像过大')
    img=(a<threshold).astype('uint8')
    mask=cv2.morphologyEx(img,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    n,_,stats,_=cv2.connectedComponentsWithStats(mask)
    sizes=sorted([tuple(map(int,r[:4])) for r in stats[1:]
                  if r[2]>.11*w and r[3]>.11*h],key=lambda b:-b[2]*b[3])
    items=[]
    for x,y,b,d in sizes:
        if not any(i-3<=x and j-3<=y and i+l>=x+b-3 and j+m>=y+d-3 for i,j,l,m in items):
            items.append((x,y,b,d))
    if method not in ('first','third'):raise ValueError('输入题图应确认第一角法或第三角法')
    side='L' if method=='first' else 'R'
    if pair not in (None,'FU','F'+side):raise ValueError('双视图的侧视方向和投影法不一致')
    names=pair or 'F'+side+'U'
    if len(items)!=len(names):raise ValueError('只保留指定视图，去掉题号、注释和其他图形')
    if pair=='FU':
        f,u=sorted(items,key=lambda q:q[1]+q[3]/2,reverse=method=='third')
        figures=dict(F=f,U=u)
    elif pair=='F'+side:
        f,l=sorted(items)
        figures={'F':f,side:l}
    else:
        items.sort(key=lambda q:q[1]+q[3]/2,reverse=method=='third')
        f,l=sorted(items[:2])
        u=items[-1]
        figures={'F':f,side:l,'U':u}
    if (('U' in names and ((f[1]+f[3]>=u[1] if method=='first' else u[1]+u[3]>=f[1])
                           or abs(u[0]-f[0])>.15*w))
            or (side in names and (f[0]+f[2]>=l[0] or abs(f[1]-l[1])>.15*h))
            or (pair is None and u[0]+u[2]>=l[0]+l[2]*.5)):
        raise ValueError('图面位置或对正关系不明确')
    parts={}
    outside=img.copy()
    for name,(x,y,b,d) in figures.items():
        i,j=max(0,x-1),max(0,y-1)
        mask=img[j:y+d+1,i:x+b+1].copy()
        outside[j:y+d+1,i:x+b+1]=0
        if mask.mean()>.35:raise ValueError('黑色区域过大，先确认图线和白色纸面')
        parts[name]=(mask,(i,j),[]) if with_origin else mask
    if outside.sum()>max(40,.00025*w*h):
        # A short dot or line beyond the contour often does not touch the
        # rest of a chain line. Preserve it for review even if detached.
        boxes=cv2.connectedComponentsWithStats(outside)[2][1:]
        leftovers=0
        for x,y,b,d,size in boxes:
            if size<8:continue
            match=[]
            for name,(i,j,m,n) in figures.items():
                for p,r,t,s,a,k in ((x,b,i,m,y+d/2,(j,n)),(y,d,j,n,x+b/2,(i,m))):
                    if r>max(7,.025*s) or abs(p+r/2-(t+s/2))>max(4,.026*s):continue
                    start,span=k
                    if start-.55*span<a<start+1.55*span:
                        match.append((abs(a-start-span/2)/span,name))
            if not match:leftovers+=size;continue
            if with_origin:
                _,name=min(match)
                parts[name][2].append([int(z) for z in (x,y,b,d)])
        if leftovers>max(40,.00025*w*h):
            raise ValueError('三个视图外还有其他图线，请排除题号、尺寸或分离轮廓')
    return parts


def _direct(mask,bar):
    """Dominant supports first. Reconnect dashes only on their carrier."""
    opened=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((1,bar),np.uint8),
                            borderType=cv2.BORDER_CONSTANT,borderValue=0)
    sums=opened.sum(1)
    out=[]
    for a,b in _runs(sums>0):
        values=sums[a:b]
        take=values>=max(bar,.55*values.max())
        c=np.average(np.arange(a,b)[take],weights=values[take])
        y=int(round(c))
        radius=max(1,int(round(np.sum(take)*.29)))
        spans=_runs(np.any(mask[max(0,y-radius):y+radius+1]>0,axis=0))
        out.append((float(c),float(np.sum(take)),int(sums[y]),spans))
    return out


def _short(mask,rows,bar,width):
    """Find a series of short hidden dashes missed by a long opening."""
    small=min(mask.shape)
    window=max(5,round(max(2.5*width,.025*small)))
    if window>=bar:return
    for c,w,n,spans in _direct(mask,window):
        if not .3*width<=w<=1.6*width or n<max(3.9*width,.09*small):continue
        runs=[(a,b)for a,b in spans if b-a>=window]
        if len(runs)<2:continue
        if not any(1<j-b<=max(5.3*width,.1*small) and max(b-a,k-j)<3*min(b-a,k-j)
                   for (a,b),(j,k) in zip(runs,runs[1:])):continue
        hit=next((i for i,r in enumerate(rows) if abs(r[0]-c)<width),None)
        if hit is None:rows.append((c,w,n,spans))
        elif rows[hit][2]<n and rows[hit][2]<.24*small:rows[hit]=(c,w,n,spans)


def _primary(mask):
    small=min(mask.shape)
    bar=max(11,int(.07*small))
    data=[_direct(a,bar)for a in (mask,mask.T)]
    widths=[w for rows in data for c,w,n,t in rows if n>.24*small]
    if not widths:raise ValueError('无可靠直线基准，须单独处理斜边或曲面')
    width=float(np.quantile(widths,.68))
    if width<1 or 10*width>small:raise ValueError('图幅过小或轮廓线过粗')
    for oriented,rows in zip((mask,mask.T),data):_short(oriented,rows,bar,width)
    lines=[]
    for orient,rows in enumerate(data):
        other=data[1-orient]
        # A triangular projection may have no vertical carrier. In that
        # case its sloping sides, not artificial border lines, must bound it.
        low,high=(min(q[0] for q in other),max(q[0] for q in other)) if other else (0.,0.)
        for c,w,n,spans in rows:
            if w>1.85*width+1 or (w<.15*width and n<.4*small):continue
            runs=[(int(a),int(b))for a,b in spans if b-a>max(3.,width*1.7)]
            if not runs or n<max(3.85*width,.09*small) or max(b-a for a,b in runs)<max(2.6*width,.054*small):continue
            # Ignore isolated pixels where this carrier crosses a ramp.
            keep=sorted((a,b)for a,b in runs if b-a>max(2.45*width,.055*small))
            if keep:
                left,right=runs.index(keep[0]),runs.index(keep[-1])
                gap=max(.08*small,4.5*width)
                while left and runs[left][0]-runs[left-1][1]<=gap:left-=1
                while right+1<len(runs) and runs[right+1][0]-runs[right][1]<=gap:right+=1
                runs=runs[left:right+1]
            # Long, fine strokes extending past the body can be centrelines.
            # A few photocopies use the same width for chain lines and edges.
            # Two isolated dots between long runs are additional evidence.
            dots=sum(1 for i,(a,b) in enumerate(spans[1:-1],1)
                     if b-a<=1.5*width and min(spans[i-1][1]-spans[i-1][0],
                                              spans[i+1][1]-spans[i+1][0])>3*width)
            extending=((w<=.8*width or dots>=2) and high-low>.4*small and
                    (low-runs[0][0]>2.5*width or runs[-1][1]-high>2.5*width))
            if extending:
                # A real bold edge may lie on the centre carrier for just
                # part of its length. Keep sustained thick ink only.
                oriented=mask.T if orient else mask
                a=max(0,round(c-width))
                b=round(c+width+1)
                thick=oriented[a:b].sum(axis=0)>=max(w+1,width*.77)
                runs=[(i,j)for i,j in _runs(thick) if j-i>max(4*width,small*.12)]
                if not runs:continue
            def make(k):
                return np.array((c,k) if orient else (k,c),float)
            carriers=runs if extending else [(runs[0][0],runs[-1][1])]
            for left,right in carriers:lines.append((make(left),make(right-1)))
    return width,lines


def _frame(a,b):
    d=b-a
    length=float(np.linalg.norm(d))
    u=d/length
    return u,np.array((-u[1],u[0])),length


def _follow(mask,a,u,v,width):
    """Regain continuous ink lost when removing a thick adjoining stroke."""
    # Strong near-parallel directions remove a longer piece of a sloping
    # carrier around an acute vertex. Never continue through white paper.
    along=np.arange(1,round(width*6)+1)
    k=max(1,round(.25*width))
    probes=a+along[:,None,None]*u+np.arange(-k,k+1)[None,:,None]*v
    x,y=np.rint(probes).astype(int).T
    h,w=mask.shape
    filled=((x>=0)&(x<w)&(y>=0)&(y<h)&(mask[y.clip(0,h-1),x.clip(0,w-1)]>0))
    stops=np.flatnonzero(filled.mean(0)<.4)
    size=int(stops[0]) if len(stops) else len(along)
    return a+u*size


def _diagonals(mask,width):
    """Find a consensus centre of sloped ink, including broken continuations."""
    small=min(mask.shape)
    lim=max(13,3*width,.1*small)
    active=mask.copy()
    strip=max(round(3.8*width),round(.11*small),13)
    for kernel in ((strip,1),(1,strip)):
        long=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones(kernel,np.uint8),
                              borderType=cv2.BORDER_CONSTANT,borderValue=0)
        active[long>0]=0
    candidates=cv2.HoughLinesP(active,1,np.pi/720,max(9,int(lim*.62)),
                              minLineLength=int(lim*.85),maxLineGap=int(lim*.68))
    if candidates is None:return []
    if len(candidates)>400:raise ValueError("斜线过多，须确认无剖面线及曲线")
    dots=np.stack(np.nonzero(active)[::-1],axis=1).astype(float)
    merged=[]
    for row in sorted(candidates.reshape(-1,4).tolist(),key=lambda t:-dist(t[:2],t[2:])):
        if len(dots)<lim:break
        a=np.array(row[:2],float);b=np.array(row[2:],float)
        u,v,L=_frame(a,b)
        if min(abs(u))<.13:continue
        for scale in (1.15,.83,.69):
            q=dots-a
            pick=(abs(q@v)<max(1.55,width*scale)) & (q@u>-lim) & (q@u<L+lim)
            if pick.sum()<lim:break
            cloud=dots[pick]
            x,y,c,d=cv2.fitLine(cloud.astype('float32'),cv2.DIST_L2,0,.01,.01).flatten().tolist()
            if min(abs(x),abs(y))<.115:break
            u=np.array((x,y));v=np.array((-y,x));p=np.array((c,d))
            pos=(cloud-p)@u
            first,last=pos.min(),pos.max()
            a=p+first*u
            L=last-first
        else:
            if L<lim or pick.sum()/L<.6:continue
            q=dots-a
            dots=dots[~((abs(q@v)<width*1.6)&(q@u>-width*2)&(q@u<L+width*2))]
            merged.append((_follow(mask,a,-u,v,width),_follow(mask,a+L*u,u,v,width)))
    return merged


def _intersections(lines,margin):
    axes=[_frame(a,b) for a,b in lines]
    poles=[[] for _ in lines]
    for i,(a,b) in enumerate(lines):
        u,v,h=axes[i]
        for j in range(i):
            p,q=lines[j]
            m,n,k=axes[j]
            s=u@n
            if abs(s)<.08:continue
            x=(p-a)@n/s
            y=(a-p)@v/(m@v)
            if -margin<=x<=h+margin and -margin<=y<=k+margin:
                poles[i].append(x)
                poles[j].append(y)
    return poles

def _marks(mask,p,u,v,s,t,width):
    a=s+min(.12*(t-s),width*.8)
    b=t-min(.12*(t-s),width*.8)
    pts=p+np.linspace(a,b,1+int(round(b-a)))[:,None]*u
    k=max(1,int(round(width*.27)))
    x,y=np.rint(pts[:,None,:]+np.arange(-k,k+1)[None,:,None]*v).astype(int).T
    h,w=mask.shape
    on=((x>=0)&(x<w)&(y>=0)&(y<h)&(mask[y.clip(0,h-1),x.clip(0,w-1)]>0)).any(0)
    if on.mean()<.46:return None
    gaps=_runs(~on)
    blank=max((j-i for i,j in gaps),default=0)
    repeated=sum(j-i>=max(2,width*.24) for i,j in gaps)>=2
    if not repeated and blank<=max(1,.43*width):return 'visible'
    if blank>max(5.3*width,.1*min(mask.shape)):return None
    return 'hidden'


def _round_ink(mask,width):
    """An inscribed polygon is not a valid reading of a circular opening."""
    result=[]
    for contour in cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if min(w,h)<max(15,4*width) or len(contour)<20:continue
        if len(cv2.approxPolyDP(contour,max(1.1,.22*width),True))<8:continue
        (i,j),(a,b),angle=cv2.fitEllipse(contour)
        if a<width or b<width:continue
        u=contour.reshape(-1,2)-[i,j]
        c,s=np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
        radii=np.linalg.norm((u@np.array(((c,-s),(s,c))))/[a*.5,b*.5],axis=1)
        if np.quantile(abs(radii-1),.95)*min(a,b)/2>max(1.2,width*.25):continue
        result.append([x,y,w,h])
    return result


def trace(mask):
    width,lines=_primary(mask)
    sparse=len(lines)<3
    lines+=_diagonals(mask,width)
    if len(lines)>80:raise ValueError('线数过多，请检查是否混有尺寸或曲线')
    def intervals_for(line,levels):
        a,b=line
        u,v,h=_frame(a,b)
        stops=[]
        for d in sorted(levels):
            if not stops or d-stops[-1]>width:stops.append(d)
            else:stops[-1]=(stops[-1]+d)/2
        intervals=[]
        for l,r in zip(stops,stops[1:]):
            if r-l<max(5,1.85*width):continue
            state=_marks(mask,a,u,v,l,r,width)
            if state and intervals and intervals[-1][2]==state and l==intervals[-1][1]:
                intervals[-1][1]=r
            elif state:intervals.append([l,r,state])
        return intervals
    # Two diagonals across thick horizontal or vertical strokes can produce
    # a short spurious carrier. Do not break other traces at intersections
    # on a carrier for which there is no measurable interval of ink.
    for _ in range(2):
        poles=_intersections(lines,max(10,2.75*width))
        accepted=[(line,spans) for line,levels in zip(lines,poles)
                  if (spans:=intervals_for(line,levels))]
        if len(accepted)==len(lines):break
        lines=[line for line,_ in accepted]
    out={'visible':[],'hidden':[]}
    residual=mask.copy()
    for (a,b),intervals in accepted:
        u,_,_=_frame(a,b)
        for s,t,k in intervals:
            start,end=(a+s*u).tolist(),(a+t*u).tolist()
            out[k].append([start,end])
            cv2.line(residual,tuple(np.rint(start).astype(int)),tuple(np.rint(end).astype(int)),
                     0,round(width+2))
    if not out['visible']:raise ValueError('没有读到完整图线')
    if sparse:
        from view_envelope import outline
        outline([tuple(map(tuple,s)) for s in out['visible']],max(.5,.38*width))
    rect=np.asarray(out['visible']).reshape(-1,2)
    bounds=[rect.min(0),rect.max(0)]
    if min(bounds[1]-bounds[0])<=6*width:raise ValueError('有效图线跨度不足')
    n,_,stats,_=cv2.connectedComponentsWithStats(residual)
    unexplained=[list(map(int,row[:4])) for row in stats[1:]
                 if row[4]>=max(12,width*width*.65) and max(row[2:4])>=max(3*width,11)]
    unexplained.extend(_round_ink(mask,width))
    return out,width,bounds,unexplained


def _classify(rects,lo,hi,stroke):
    """Group near-centre fragments for inspection only. Keep the raw ink."""
    possible={}
    for axis in (0,1):
        mid=(lo[axis]+hi[axis])*.5
        ids=[i for i,r in enumerate(rects) if abs(r[axis]+r[axis+2]/2-mid)<=stroke
             and r[axis+2]<=1.35*stroke and r[3-axis]>2.5*r[axis+2]]
        if len(ids)<2:continue
        spans=[(rects[i][1-axis],rects[i][1-axis]+rects[i][3-axis]) for i in ids]
        if min(q[0] for q in spans)<lo[1-axis] and max(q[1] for q in spans)>hi[1-axis]:
            possible['vertical' if axis==0 else 'horizontal']=ids
    return possible


def extract(gray,*,pair=None,method='first'):
    raw={}
    sizes={}
    pieces=panels(gray,with_origin=True,pair=pair,method=method)
    side='L' if method=='first' else 'R'
    for v,(mask,(i,j),fragments) in pieces.items():
        raw[v]=trace(mask)
        raw[v][3].extend([[x-i,y-j,b,h] for x,y,b,h in fragments])
        lo,hi=raw[v][2]
        sizes[v]=hi-lo
    unit=dict(F=np.ones(2))
    if 'U' in sizes:unit['U']=np.array([sizes['F'][0]/sizes['U'][0],1.])
    if side in sizes:
        span=sizes['U'][1]/sizes[side][0] if 'U' in sizes else 1.
        unit[side]=np.array([span,sizes['F'][1]/sizes[side][1]])
    given={}
    info={}
    for v,(lines,width,(lo,hi),problems) in raw.items():
        origin=np.array([lo[0],lo[1] if v=='U' and method=='first' else hi[1]])
        given[v]={k:((np.array(pairs)-origin)*unit[v]*[1,-1]).tolist() if pairs else []
                  for k,pairs in lines.items()}
        offset=np.asarray(pieces[v][1])
        info[v]=dict(stretch=unit[v].round(7).tolist(),stroke=width,
                     origin=(origin+offset).tolist(),
                     unread=[[int(x+offset[0]),int(y+offset[1]),w,h] for x,y,w,h in problems],
                     possible_axes=_classify(problems,lo,hi,width))
    eps=round(max(3.,max(row[1] for row in raw.values())*.91),3)
    job=dict(given=given,epsilon=eps)
    if pair:job.update(cross_sections=True,output=[side if pair=='FU' else 'U'])
    return job,info


def read_image(path):
    """Only load a local raster crop. Composite transparency against paper."""
    from PIL import Image
    with Image.open(path,formats=('PNG','JPEG','BMP','TIFF')) as im:
        if im.width*im.height>12000000 or max(im.size)>7000:
            raise ValueError('请先裁到仅含本题的基本视图，图像过大')
        if getattr(im,'n_frames',1)!=1:raise ValueError('需要单张图像')
        ink=im.convert('RGBA')
        page=Image.new('L',im.size,255)
        page.paste(ink.convert('L'),mask=ink.getchannel('A'))
        return np.asarray(page)


def _source_marks(checks,info):
    out=[]
    for v,check in checks.items():
        def at(p):
            return [round(z+d/s,2) for z,d,s in
                    zip(info[v]['origin'],(p[0],-p[1]),info[v]['stretch'])]
        for key in ('missing_or_changed','extra'):
            for n,q in enumerate(check[key]):
                out.append(dict(view=v,group=key,index=n,ends=[at(q['a']),at(q['b'])],
                                drawing=q['expected' if key!='extra' else 'observed'],
                                candidate=q['observed' if key!='extra' else 'expected']))
    return out


def review(gray,recover=None,*,pair=None,method='first',hidden_complete=False):
    """Keep image units throughout. A trial is never a production dimension."""
    out=dict(state='review',units='registered_image_px',issues=[])
    if type(hidden_complete)!=bool or (hidden_complete and pair!='FU'):
        raise ValueError('请在配准的正俯两图上确认不可见轮廓是否完整')
    if pair=='FU':
        # Read the lips before the linear tracer can drop both circular views.
        # A port is local evidence only, never a complete third view.
        from radial_port import read as port
        try:
            local=port(gray,method=method,hidden=hidden_complete)
        except ValueError:
            local={}
        if 'walls' in local:
            if 'left_profile' in local and method=='third':
                local['right_profile']={side:{edge:[[-x,z] for x,z in path]
                                               for edge,path in traces.items()}
                                        for side,traces in local.pop('left_profile').items()}
            out['radial_port']=local
            out['issues'].extend(dict(reason=i) for i in local['issues'])
            out['issues'].append(dict(reason='local_port_only',view='L' if method=='first' else 'R'))
            return out
    try:
        job,info=extract(gray,pair=pair,method=method)
    except ValueError as exc:
        out['issues'].append(dict(reason=str(exc)))
        return out
    out.update(observations=job,registration=info)
    for v,row in info.items():
        if row['unread']:out['issues'].append(dict(view=v,reason='unread_ink'))
        if any(abs(1-r)>.20 for r in row['stretch']):
            out['issues'].append(dict(view=v,reason='large_stretch'))
    if recover is None:
        if not out['issues']:out['state']='traced'
        return out
    try:
        meta,models=recover(job)
    except (ValueError,RuntimeError) as exc:
        out['issues'].append(dict(reason=str(exc)))
        return out
    choices=[]
    for model in models:
        fields={k:v for k,v in model.items() if k not in ('shape','body','discrepancy_mm')}
        fields.update(unmatched_length_px=model['discrepancy_mm'],
                      source_marks=_source_marks(model['checks'],info))
        if pair:
            from view_envelope import projection
            v=job['output'][0]
            if 'curved_ramp' in model:
                from ledge_ramps import ink as curved
                edges=curved(model['body'],v)
            else:edges=projection(model['body'],v)
            fields['target']=dict(view=v,edges=edges)
        choices.append(fields)
    out['trial']=dict(meta,candidates=choices)
    if pair and len(models)>1 and meta['state']=='ambiguous':
        from projection_choices import locate
        names={str(i):m['shape'] for i,m in enumerate(models,1)}
        focus=locate(names,{job['output'][0]:dict(hidden=True)},max(6.,3*job['epsilon']))
        for item in focus['inspect']:
            item['span_px']=item.pop('span_on_sheet_mm')
        out['trial'].update(inspect=focus['inspect'],unseparated=focus['unseparated'])
    if meta['state'] not in ('unique_on_grid','consistent_envelope') or not choices:
        out['issues'].append(dict(reason=meta['state']))
    if not out['issues']:out['state']='candidate'
    return out
