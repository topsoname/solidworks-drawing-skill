"""Positive line evidence from registered, local grayscale drawings.

The probe geometry is suggested by differences between candidates. Ink
classification is blind to their predictions. An empty or cropped corridor
never proves that the indicated edge is absent.
"""
from math import ceil,hypot,isfinite
from projection_intervals import number,xy


def _runs(binary):
    import numpy as np
    return np.flatnonzero(np.diff(np.r_[False,binary,False].astype('int8'))).reshape(-1,2)


def _pattern(dashes,lo,hi,w):
    """Require two separate on-trace dashes and a regular local pitch.

    Neighbours may establish the pitch but cannot replace either mark.
    Short-long chain lines, an isolated crossing or a single hatch fail.
    """
    for i in range(len(dashes)-3):
        four=dashes[i:i+4]
        pieces=[max(0,min(hi,b)-max(lo,a)) for a,b in four]
        if sum(t>=.75*w for t in pieces)<2 or sum(pieces)<3.5*w:continue
        gaps=[c-b for (_,b),(c,_) in zip(four,four[1:])]
        widths=[b-a for a,b in four]
        periods=[c-a for (a,_),(c,_) in zip(four,four[1:])]
        if (min(gaps)<max(1.5,.8*w) or max(gaps)>6*w or
                max(gaps)>min(gaps)*2.3+1):continue
        if min(widths[1:-1])<2.6*w or max(widths)>15*w:continue
        if max(widths[1:-1])>1.45*min(widths[1:-1])+1:continue
        if min(widths[::3])<.29*min(widths[1:-1]):continue
        if max(periods)>1.35*min(periods)+1:continue
        if min(widths[1:-1])<1.22*max(gaps):continue
        if not any(b>lo and c<hi for (_,b),(c,_) in zip(four,four[1:])):continue
        # A correct few dashes cannot certify a longer trace with a blank,
        # solid, or irregular continuation inside its nominated portion.
        active=[(a,b) for a,b in dashes if b>lo and a<hi]
        if active[0][0]-lo>1.4*max(gaps) or hi-active[-1][1]>1.4*max(gaps):continue
        if any(b-a>1.5*max(widths) for a,b in active):continue
        if any(b-a<.55*min(widths[1:-1]) for a,b in active[1:-1]):continue
        if any(c-b>1.6*max(gaps) or c-b<.52*min(gaps)
               for (_,b),(c,_) in zip(active,active[1:])):continue
        return round(float(sum(periods))/3,3)


class Source:
    """Anchors map model (right, up) to screenshot (right, down), in pixels."""
    def __init__(self,gray,anchors,thin_px,threshold=165):
        import numpy as np
        a=np.asarray(gray)
        if a.ndim!=2 or a.dtype!=np.uint8 or min(a.shape)<24:
            raise ValueError('输入须为本地 8 位灰度图')
        self.w=number(thin_px)
        if not 1.4<=self.w<=32 or type(threshold)!=int or not 0<threshold<255:
            raise ValueError('需能分辨细线线宽，阈值取灰度范围内的整数')
        if not isinstance(anchors,(list,tuple)) or len(anchors)<4:
            raise ValueError('至少四个分散的独立同名点，每个点给出投影毫米和图像像素坐标')
        table=np.array([[number(i) for i in row] for row in anchors],float)
        if table.shape!=(len(anchors),4) or len(set(map(tuple,table[:,:2])))<4:
            raise ValueError('同名点的数量或格式有误')
        pos=table[:,:2]
        px=table[:,2:]
        if (px<0).any() or (px>=np.asarray(a.shape[::-1])).any():
            raise ValueError('标定点在图像外')
        mat=np.c_[pos,np.ones(len(pos))]
        frame,_,rank,_=np.linalg.lstsq(mat,px,rcond=None)
        defect=float(np.linalg.norm(mat@frame-px,axis=1).max())
        scale=np.linalg.svd(frame[:2],compute_uv=False)
        spread=np.linalg.svd(px-px.mean(axis=0),compute_uv=False)
        if (rank!=3 or not np.isfinite(frame).all() or np.linalg.det(frame[:2])>=0
                or scale[0]>1.14*scale[1] or spread[1]<8*self.w
                or not isfinite(defect) or defect>.65*self.w+.5):
            raise ValueError('同名点接近共线、图像翻转或几何误差过大，重新配准')
        self.frame=frame
        self.error_px=defect
        self.ink=a<threshold
        self.lo=pos.min(axis=0)-self.w/scale[1]
        self.hi=pos.max(axis=0)+self.w/scale[1]

    def measure(self,trace,window=None):
        import numpy as np
        def review(why):return dict(state='review',reason=why)
        if 'a' not in trace or 'b' not in trace:return review('straight_only')
        pos=np.array([xy(trace[k]) for k in ('a','b')])
        if ((pos<self.lo)|(pos>self.hi)).any():return review('outside_anchors')
        ends=np.c_[pos,[1.,1.]]@self.frame
        delta=ends[1]-ends[0]
        length=float(np.linalg.norm(delta))
        w=self.w
        if not isfinite(length) or length<max(18,9*w) or length>40000:
            return review('span_or_resolution')
        u,v=delta/length
        guard=ceil(3.3*w)
        extra=ceil(47*w)
        t=np.arange(-extra,ceil(length)+extra)
        j=np.arange(-guard,guard+1)
        x=np.rint(ends[0,0]+t[:,None]*u-j*v).astype(int)
        y=np.rint(ends[0,1]+t[:,None]*v+j*u).astype(int)
        ny,nx=self.ink.shape
        inside=((x>=0)&(y>=0)&(x<nx)&(y<ny)).all(axis=1)
        pts=pos[0]+t[:,None]*(pos[1]-pos[0])/length
        inside&=((pts>=self.lo)&(pts<=self.hi)).all(axis=1)
        if window is not None:
            inside&=((pts>=window[:2])&(pts<=window[2:])).all(axis=1)
        at=(t>=1.3*w)&(t<=length-1.3*w)
        if not inside[at].all():return review('cropped')
        cross=np.zeros_like(x,dtype=bool)
        cross[inside]=self.ink[y[inside],x[inside]]
        counts=cross.sum(axis=1)
        middle=(cross[:,abs(j)<=.72*w+.25].sum(axis=1)>=max(1,int(w*.27)))
        outer=cross[:,abs(j)>2.25*w].any(axis=1)
        if outer[at].mean()>.17:return review('nearby_ink')
        signal=middle & ~outer
        # Bridge rasterization pinholes only inside uninterrupted valid pixels.
        for a,b in _runs(~signal):
            if b-a<=max(1,w*.42) and inside[a:b].all() and not outer[a:b].any():signal[a:b]=True
        runs=[(int(a),int(b)) for a,b in _runs(signal) if b-a>=max(2,w*.48)]
        lo,hi=int(np.flatnonzero(at)[0]),int(np.flatnonzero(at)[-1])+1
        on=signal&at
        if not on.any():return review('blank')
        width=float(np.median(counts[on]))/w
        cover=float(signal[at].mean())
        stats=dict(stroke_ratio=round(width,3),ink_fraction=round(cover,3),
                   endpoints_px=np.round(ends,2).tolist())
        if (cover>=.96 and 1.55<=width<=3.5 and
                any(a<=lo+1 and b>=hi-1 for a,b in runs)):
            return dict(state='visible',**stats)
        if .52<=width<=1.52 and .21<cover<.93:
            repeat=_pattern(runs,lo,hi,w)
            if repeat:return dict(state='hidden',pitch_px=repeat,**stats)
        return dict(**review('unclear_pattern'),**stats)


def _independent(a,b,w):
    """Two pieces of a single line are one witness, regardless of their spacing."""
    p,q=a['endpoints_px']
    r,s=b['endpoints_px']
    u,v=q[0]-p[0],q[1]-p[1]
    x,y=s[0]-r[0],s[1]-r[1]
    f,g=hypot(u,v),hypot(x,y)
    if min(f,g)<=0:return False
    if abs(u*y-v*x)>.2*f*g:return True
    return min(abs(u*(k[1]-p[1])-v*(k[0]-p[0])) for k in (r,s))>=4*w


def decide(readings,views,minimum,result,sources):
    """Spend registered evidence only when independent carriers corroborate it."""
    from itertools import combinations
    from projection_choices import _probes,_pairs,_read,_resolve
    if (not isinstance(sources,dict) or not sources or set(sources)-set(views) or
            any(not isinstance(s,Source) for s in sources.values())):
        raise ValueError('灰度图须对应已登记视图')
    if result['state']!='inspect':return result
    remaining=result['remaining']
    read=[]
    used={t['id'] for v in views.values() for t in v.get('checks',())}
    counts={k:[] for k in remaining}
    extra={k:[] for k in views}
    n=0
    for v,src in sources.items():
        group={k:readings[v][k] for k in remaining}
        spec=views[v]
        items=sorted((r for r in _probes(v,spec,group,minimum)
                      if 'a' in r[1] and _pairs(r[3])),key=lambda r:-r[2])
        for _,line,_,_ in items[:48]:
            n+=1
            while f'ink_{n}' in used:n+=1
            q=dict(line,id=f'ink_{n}')
            observed=src.measure(line,spec.get('window'))
            row=dict(view=v,trace=q,**observed)
            read.append(row)
            actual=observed['state']
            if actual=='review':continue
            if actual=='hidden' and not spec['hidden']:
                row.update(reason='no_hidden_policy',state='review')
                continue
            prediction=_read(group,q)
            if not _pairs(prediction):
                row.update(reason='unconfirmed_carrier',state='review')
                continue
            for model,expected in prediction.items():
                if expected is not None and expected!=actual:counts[model].append(row)
            extra[v].append(dict(q,expect=actual))
    evidence=dict(measured=read,applied=False)
    trial=dict(result,scan=evidence)
    choices=[k for k,a in counts.items() if not a]
    if len(choices)!=1:
        evidence['reason']='conflicting_ink' if not choices else 'not_unique'
        return trial
    for k,conflicts in counts.items():
        if k in choices:continue
        if not any(a['view']==b['view'] and _independent(a,b,sources[a['view']].w)
                   for a,b in combinations(conflicts,2)):
            evidence['reason']='one_carrier_only'
            return trial
    combined={v:dict(s,checks=s.get('checks',[])+extra[v]) for v,s in views.items()}
    solved=_resolve(readings,combined,minimum)
    if solved['selected']!=choices[0]:
        evidence['reason']='unresolved_geometry'
        return trial
    evidence.update(applied=True,confirmed_by={k:[q['trace']['id'] for q in g]
                                               for k,g in counts.items() if g})
    return dict(solved,scan=evidence)
