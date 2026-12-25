"""Rank cropped isometric sketches against verified solids. Only visible lines count."""
import math
from itertools import product
import cv2
import numpy as np

_N=160
_BORDER=6


def _field(mask,aspect):
    core=np.pad(mask.astype('uint8'),_BORDER)
    y,x=np.nonzero(core)
    field=cv2.distanceTransform(1-core,cv2.DIST_L2,5)
    return dict(aspect=float(aspect),x=x,y=y,field=field)


def _scan(gray,threshold=166):
    a=np.asarray(gray)
    if a.ndim!=2 or a.dtype!=np.uint8 or min(a.shape)<45 or a.size>6000000:
        raise ValueError('每项应为独立、清晰的灰度轴测图')
    mask=(a<threshold).astype('uint8')
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask)
    valid=np.flatnonzero(stats[:,cv2.CC_STAT_AREA]>=max(3,a.size*.00002))
    mask=(np.isin(labels,valid)&(labels>0)).astype('uint8')
    x,y,w,h=cv2.boundingRect(mask)
    if min(w,h)<42 or min(w,h)*4<max(w,h):
        raise ValueError('裁图有效范围过小或长宽比过大')
    crop=mask[y:y+h,x:x+w]
    if not .014<=np.mean(crop)<=.32:
        raise ValueError('裁图墨迹量异常，请只保留可见轮廓')
    normalized=cv2.resize(crop.astype('float32'),(_N,_N),interpolation=cv2.INTER_AREA)
    return dict(_field(normalized>.25,w/h),bounds_px=[x,y,w,h])


def _trace(paths):
    pts=np.asarray(paths,dtype=float)
    if pts.ndim!=3 or pts.shape[1:]!=(2,2) or not len(pts) or not np.isfinite(pts).all():
        raise ValueError('缺少可比较的轴测直棱')
    lo=pts.min(axis=(0,1))
    span=pts.max(axis=(0,1))-lo
    if min(span)<1.e-5:raise ValueError('轴测投影退化')
    xy=np.rint(16*(2+(pts-lo)*(_N-5)/span)).astype('int32')
    mask=np.zeros((_N,_N),'uint8')
    cv2.polylines(mask,xy,False,1,1,cv2.LINE_8,4)
    return _field(mask,span[0]/span[1])


def _off(a,b,allowance):
    x,y=a['x'],a['y']
    d=b['field'][y,x]
    far=np.maximum(0,d-allowance)
    value=float(np.mean(np.minimum(far,15)))
    part=float(np.mean(far>2.))
    i=int(far.argmax())
    point=[round((int(z[i])-_BORDER)/(_N-1),3)for z in (x,y)] if far[i]>2. else None
    return value,part,point


def _match(scan,wire):
    a,b,p=_off(scan,wire,2.4)
    c,d,q=_off(wire,scan,1.5)
    diff=abs(math.log(scan['aspect']/wire['aspect']))
    cost=a+c+2*(b+d)+max(0,diff-.045)*3
    return dict(cost=round(cost,5),unexplained=round(b,4),missing=round(d,4),
                aspect_error=round(diff,4),extra_at=p,missing_at=q)


def _pictures(shape,eyes):
    from isometric_study import _project
    for eye in eyes:
        lines=list(_project(shape,eye,1.))
        yield eye,_trace(lines)


def _refit(scan,wire):
    """Allow only a small rigid scan adjustment. Never mirror or change the model."""
    direct=_match(scan,wire)
    if direct['cost']<.05:return direct
    def layer(field):
        return (field['field']==0).astype('float32')
    def blurred(data):
        return cv2.GaussianBlur(data,(11,11),2)
    scale=wire['field'].shape[0]
    src,dst=layer(wire),layer(scan)
    try:
        _,matrix=cv2.findTransformECC(blurred(src),blurred(dst),np.eye(2,3,dtype='float32'),
                                cv2.MOTION_EUCLIDEAN,(cv2.TERM_CRITERIA_COUNT|cv2.TERM_CRITERIA_EPS,16,.0001))
    except cv2.error:
        return direct
    if not np.isfinite(matrix).all():return direct
    degrees=math.degrees(math.atan2(matrix[1,0],matrix[0,0]))
    center=(scale-1)/2
    delta=matrix@np.array([center,center,1.])-center
    if abs(degrees)>2.5 or max(abs(delta))>4:return direct
    rot=cv2.warpAffine(src,matrix,(scale,scale),flags=cv2.INTER_LINEAR)>.27
    if not np.any(rot):return direct
    ys,xs=np.nonzero(rot)
    reg=dict(field=cv2.distanceTransform((~rot).astype('uint8'),cv2.DIST_L2,5),
             y=ys,x=xs,aspect=wire['aspect'])
    fit=_match(scan,reg)
    if fit['cost']>=direct['cost']:return direct
    return dict(fit,deskew_deg=round(degrees,3),shift_fraction=[round(float(s)/_N,4)for s in delta])


def _verified(shape,eye):
    """Compare the visible isometric spans with a separate depth computation."""
    from projection_shadow import _flat,_picture
    from projection_frame import dot
    from isometric_study import _q,_project
    from view_envelope import discrepancy
    triangles,edges,_=_flat(shape)
    def rotate(faces):
        return [[(*_q(eye,p),dot(eye,p)) for p in face]for face in faces]
    other=_picture(rotate(triangles),rotate(edges),'U')
    return discrepancy(dict(visible=list(_project(shape,eye,1.))),other,.0002)['length']==0


def _candidates(rows,eps,solve):
    """The sketches and their labels never enter reconstruction."""
    from projection_hulls import find as convex
    from projection_panels import find as relief
    from projection_shadow import independent
    plain=all(min(abs(x-y)for x,y in zip(a,b))<=eps
              for r in rows.values()for lines in r['lines'].values()for a,b in lines)
    models={}
    def collect(pool):
        for m in pool:
            if m['discrepancy_mm']!=0:continue
            try:
                proof=m.get('proof') or independent(m['shape'],rows,eps)
            except (ValueError,RuntimeError):
                continue
            k=tuple(proof['boundary'])
            if k not in models:models[k]=(m['shape'],proof)
    if not plain:
        collect(convex(rows,eps,cap=8))
        collect(relief(rows,eps,cap=48))
    if not models:
        given={v:r['lines'] for v,r in rows.items()}
        _,pool=solve(dict(given=given,epsilon=eps))
        collect(pool)
    return {str(i):m for i,m in enumerate(models.values(),1)}


def _rank(planes,scans):
    # Compare both directions. A drawing with spurious strokes should not
    # win just because all expected edges are also present.
    results={}
    for name,scan in scans.items():
        raw=[(_match(scan,wire),label,eye,wire)for label,eye,wire in planes]
        raw.sort(key=lambda row:row[0]['cost'])
        if not raw:raise ValueError('没有可供比对的有效投影')
        shortlist=[]
        for j,(fit,label,eye,wire) in enumerate(raw):
            if j<4:fit=_refit(scan,wire)
            shortlist.append(dict(fit,model=label,eye=list(eye)))
        shortlist.sort(key=lambda row:row['cost'])
        best=shortlist[0]
        possible=sorted({row['model'] for row in shortlist if row['cost']<=best['cost']+.08})
        results[name]=dict(best,bounds_px=scan['bounds_px'],near_models=possible)
    return results


def review(job,folder,solve):
    """Image similarity is evidence about a sketch, never unique 3D geometry."""
    from pathlib import Path
    from sketch_scan import read_image
    from isometric_study import _eye
    from view_envelope import prepare
    from projection_witnesses import _enabled
    if (not isinstance(job,dict) or set(job)-{'given','options','eyes','epsilon'} or
            not isinstance(job.get('options'),dict) or not 2<=len(job['options'])<=10):
        raise ValueError('给定基本投影，另列二至十幅独立轴测练习图')
    eye_rows=job.get('eyes',list(product((-1,1),(-1,1),(1,))))
    if not isinstance(eye_rows,list) or not 1<=len(eye_rows)<=8:
        raise ValueError('请给一至八个可观察的方向')
    eyes=list(dict.fromkeys(_eye(row) for row in eye_rows))
    eps=job.get('epsilon',.001)
    rows,_=prepare(job.get('given'),eps)
    if not _enabled(rows):
        raise ValueError('已知图须给完整虚实线，每图最多二十四段直线')
    scans={}
    for key,f in job['options'].items():
        if not all(isinstance(t,str) and t.strip() for t in (key,f)):
            raise ValueError('每个选项须有名称和本地裁图文件名')
        scans[key]=_scan(read_image(Path(folder)/f))
    unknown=dict(state='review',complete=False,candidate=None)
    try:
        models=_candidates(rows,eps,solve)
        if not models:return dict(unknown,reason='没有还原出与全部已知投影一致的平面棱体')
        planes=[(label,eye,wire)for label,(s,proof)in models.items()
                for eye,wire in _pictures(s,eyes)]
        scores=_rank(planes,scans)
        order=sorted(scores,key=lambda k:scores[k]['cost'])
        name=order[0]
        best=scores[name]
        gap=scores[order[1]]['cost']-best['cost']
        shape,proof=models[best['model']]
        result=dict(unknown,order=order,scores=scores,model_count=len(models),
                    lead_margin=round(gap,5),projection_evidence=proof)
        warnings=[]
        if not _verified(shape,tuple(best['eye'])):warnings.append('两种消隐计算对轴测可见棱有分歧')
        if (best['cost']>.70 or max(best['missing'],best['unexplained'])>.05
                or best['aspect_error']>.14):warnings.append('形状或线迹残差过大')
        if gap<.20:warnings.append('不同图的支持程度过于接近')
        if warnings:return dict(result,reason='，'.join(warnings))
        return dict(result,state='candidate',candidate=name)
    except (ValueError,RuntimeError,OverflowError)as exc:
        return dict(unknown,reason=str(exc))
