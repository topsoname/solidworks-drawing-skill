"""Measure local print exercises between *stroke centres* in one scan.

This never creates a nominal, edits a document or reads an answer key.
Image coordinates are pixel edges. Rectangles are half-open. An X span is
between vertical strokes. Do not mix an enlargement with its parent view.
"""
from math import isfinite


def _stroke(gray,roi,d):
    import numpy as np
    h,w=gray.shape
    if (not isinstance(roi,list) or len(roi)!=4 or any(type(t)!=int for t in roi)
            or not 0<=roi[0]<roi[2]<=w or not 0<=roi[1]<roi[3]<=h):
        raise ValueError('给出笔画所在的四个整数坐标，矩形不能越界')
    x,y,u,v=roi
    a=gray[y:v,x:u]
    if d:a=a.T
    n,b=a.shape
    if n<5 or not 5<=b<=200 or n>1500:raise ValueError('在端点附近分别框取一条笔直轮廓的小段')
    mask=a<155
    counts=np.sum(mask,axis=1)
    starts=mask.argmax(axis=1)
    ends=b-np.flip(mask,axis=1).argmax(axis=1)
    valid=(counts>0)&(starts>=1)&(ends<b)&(ends-starts==counts)
    if np.count_nonzero(valid)<max(4,.76*n):return
    thickness=counts[valid]
    if np.ptp(thickness)>max(2.,np.median(thickness)*.4):return
    centers=(starts[valid]+ends[valid])*.5
    mid=float(np.median(centers))
    deviation=float(np.max(np.abs(centers-mid)))
    if deviation>1.:return
    return dict(station_px=float(roi[d]+mid),spread_px=deviation,
                thickness_px=float(np.median(thickness)),samples=int(len(centers)))


def read(gray,options):
    import numpy as np
    from exercise_scale import evaluate
    if (not isinstance(options,dict) or set(options)-{'id','measure_print','round_mm','observations',
            'pixels_per_paper_mm','error_mm','links','uniform','grid_mm','scale_band'}
            or options.get('measure_print') is not True):
        raise ValueError('只对明确要求量图的同一比例练习区取值')
    a=np.asarray(gray)
    if a.ndim!=2 or a.dtype!=np.uint8 or a.size>12000000:
        raise ValueError('需要灰度练习图局部裁片')
    ppm=options.get('pixels_per_paper_mm')
    error=options.get('error_mm')
    if not all(type(z) in (float,int) and isfinite(z) and 0.<z<=1.e6 for z in (ppm,error)):
        raise ValueError('须明确图像每纸面毫米的像素数和全段误差上界')
    observed=options.get('observations')
    if not isinstance(observed,list) or not 1<=len(observed)<=512:raise ValueError('逐项指定端点区域')
    measured={}
    raw=[]
    unread=[]
    floor=0.
    for r in observed:
        if (not isinstance(r,dict) or set(r)-{'id','axis','given_mm','regions'}
                or not isinstance(r.get('id'),str) or not r['id'].strip() or r['id']!=r['id'].strip()
                or r['id'] in measured or r.get('axis') not in ('x','y')
                or not isinstance(r.get('regions'),list) or len(r['regions'])!=2):
            raise ValueError('每项给唯一编号、量取方向和两处见证线的矩形')
        name=r['id']
        d=int(r['axis']=='y')
        pair=[_stroke(a,rect,d) for rect in r['regions']]
        measured[name]=pair
        if not all(pair):
            unread.append(name)
            continue
        p,q=pair
        span=abs(p['station_px']-q['station_px'])
        bound=1+p['spread_px']+q['spread_px']
        if span<=bound:
            unread.append(name)
            continue
        floor=max(floor,bound/ppm)
        raw.append(dict({k:v for k,v in r.items() if k!='regions'},paper_mm=span/ppm))
    info=dict(strokes=measured,unread=unread,scope='exercise_only',error_floor_mm=floor)
    # Ignoring a rejected anchor or one member of a linked set can conceal
    # the very discrepancy that made the measurement unsafe to assume.
    if unread:
        return dict(info,issues=['print_stroke_unclear'],readings={})
    spec={k:v for k,v in options.items() if k!='pixels_per_paper_mm'}
    spec.update(observations=raw,error_mm=max(error,floor))
    result=evaluate(spec)
    result.update(info,observation_set=spec)
    return result
