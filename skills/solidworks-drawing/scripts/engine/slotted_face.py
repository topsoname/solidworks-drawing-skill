"""Read one open straight-sided slot on a projected rectangular end.

Use the two adjacent edge directions of the *same* flat end. A vertical
stroke on the page need not be parallel to either edge. Use the exterior
sides of the two slot flanks; a floor or a line behind the slot can cross
the interior. This gives a shape class only, never a machining dimension.
"""
from math import hypot
from projection_intervals import xy


def _auto(mask,side):
    import cv2
    import numpy as np
    parts,_=cv2.findContours(mask.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not parts:return
    parts=sorted(parts,key=cv2.contourArea,reverse=True)
    if len(parts)>1 and cv2.contourArea(parts[1])>.15*cv2.contourArea(parts[0]):return
    part=parts[0]
    x,y,w,h=cv2.boundingRect(part)
    if min(x,y,mask.shape[1]-x-w,mask.shape[0]-y-h)<1:return
    hull=cv2.approxPolyDP(cv2.convexHull(part),.029*w,True).reshape(-1,2)
    if len(hull)<5:return
    i=int(hull[:,1].argmax())
    if np.partition(hull[:,1],-2)[-2]+h*.055>=hull[i,1]:return
    direction=1 if side=='right' else -1
    step=1 if (hull[(i+1)%len(hull),0]-hull[i,0])*direction>0 else -1
    p,q,r=[hull[(i+j*step)%len(hull)] for j in range(3)]
    if ((q[0]-p[0])*direction<.22*w or p[1]-q[1]<.08*h or q[1]-r[1]<.23*h
            or abs(r[0]-q[0])>.7*(q[1]-r[1])):return
    return np.array([p+r-q,r,q,p],float)


def _basis(q):
    import numpy as np
    a,b,c,d=q
    u,v=(b-a+c-d)/2,(d-a+c-b)/2
    x,y=hypot(*u),hypot(*v)
    if min(x,y)<44 or abs(u[0]*v[1]-u[1]*v[0])<.46*x*y:return
    if hypot(*(a+c-b-d))>max(3.,min(x,y)*.056):return
    return q.mean(axis=0)-.5*(u+v),u,v


def _sample(mask,frame):
    import numpy as np
    p,x,y=frame
    uv=np.arange(-40,241)/200.
    pts=p+uv[None,:,None]*x+uv[:,None,None]*y
    i,j=np.rint(pts).astype(int).transpose(2,0,1)
    valid=(i>=0)&(i<mask.shape[1])&(j>=0)&(j<mask.shape[0])
    return valid & mask[j.clip(0,mask.shape[0]-1),i.clip(0,mask.shape[1]-1)]


def _profile(ink,pitch):
    import numpy as np
    # Locate both silhouette rails, then follow the first trace inward on
    # each side. No assumption about a known width or a centred floor.
    # At the actual mouth there must be two shoulder lands and an opening
    # between them. A closed recess near that edge is not an open slot.
    seen=False
    for n in range(-12,13):
        rim=ink[40+n,40:241]
        if rim.mean()>.96:return
        if min(rim[15:32].mean(),rim[169:186].mean())>.7 and not rim[70:131].all():
            loose=np.flatnonzero(np.diff(np.r_[False,~rim[35:166],False])).reshape(-1,2)
            if len(loose) and max(hi-lo for lo,hi in loose)>=9:seen=True
    if not seen:return
    records=[]
    complete=[]
    for n in range(201):
        row=ink[40+n]
        bounds=(np.flatnonzero(np.diff(np.r_[False,row,False])).reshape(-1,2)-40)/200.
        bounds=bounds[(bounds[:,1]-bounds[:,0])>=min(.01,.8/pitch)]
        if len(bounds)<2:continue
        centers=bounds.mean(axis=1)
        i,j=int(abs(centers).argmin()),int(abs(centers-1).argmin())
        if max(abs(centers[i]),abs(centers[j]-1))>.105:continue
        if n>10 and max(bounds[i,1]-bounds[i,0],bounds[j,1]-bounds[j,0])>.188:continue
        if i+1==j:
            complete.append(n)
            continue
        if i+1>j or bounds[i+1,0]-bounds[i,1]<.018 or bounds[j,0]-bounds[j-1,1]<.018:continue
        left,right=bounds[i+1,0],bounds[j-1,1]
        if right-left<.11:continue
        # Following outer boundaries also removes changes in pen width.
        records.append((n,left-bounds[i,0],bounds[j,1]-right,j==i+2,right-left,
                        centers[i],centers[j]))
    if len(records)<25:return
    seq=np.array(records)
    depths=seq[:,0]
    if depths[0]>31:return
    gaps=np.nonzero(np.diff(depths)>9)[0]
    if gaps.size:seq=seq[:gaps[0]+1]
    end=seq[-1,0]
    if end<48 or end>169 or len(seq)<.64*end:return
    if not any(end<i<end+15 for i in complete):return
    # A closed back wall should cross the slot near its bottom, followed by
    # a band of unbroken material. Reject two unrelated flanks ending in air.
    if not any(last[3] and last[0]>=end-10 for last in seq):return
    if sum(end<i<min(end+25,193) for i in complete)<10:return
    used=seq[(seq[:,0]>max(11,end*.13))&(seq[:,0]<.84*end)]
    if len(used)<22:return
    t=used[:,0]/end
    if min(used[:,4])<.14 or max(np.ptp(used[:,5:],axis=0))>.094:return
    # Use separated stations so that a pixel of stair-stepping on adjacent
    # scan lines cannot turn a rectangular opening into a tapered one.
    a,b=np.where(t[None,:]-t[:,None]>.31)
    if len(a)<35:return
    w=used[:,1:3]
    slopes=np.median((w[b]-w[a])/(t[b]-t[a])[:,None],axis=0)
    deviations=w-t[:,None]*slopes
    residual=np.abs(deviations-np.median(deviations,axis=0))
    noise=float(np.quantile(residual,.85))
    if noise>max(.028,1.75/pitch):return
    limit=max(.027,3.2/pitch,3.6*noise)
    motion=-slopes
    change=float(sum(motion))
    kind=None
    if max(abs(motion))<=limit and abs(change)<=limit*1.35:kind='parallel'
    elif min(motion)>-limit*.5 and change>max(.075,limit*2.):kind='wider_inside'
    elif max(motion)<limit*.5 and change<-max(.075,limit*2.):kind='narrower_inside'
    return dict(profile=kind,stations=len(used),width_change_fraction=round(change,4),
                width_noise=round(noise,5),wall_motion=[round(float(v),4) for v in motion])


def read(gray,*,opening,side=None,corners=None,box=None,threshold=170,expect=None):
    """Use a caller-selected slotted face. Automatic corners require one isolated axonometric."""
    import numpy as np
    if opening not in ('top','bottom') or expect not in (None,'parallel','wider_inside','narrower_inside'):
        raise ValueError('请给槽口所在端及可选的待核槽型')
    if (side is None)==(corners is None) or side not in (None,'left','right'):
        raise ValueError('给出所见端面方位，或按口所在图像的左上、右上、右下、左下给四角')
    if type(threshold) is not int or not 0<threshold<255:raise ValueError('无效灰度阈值')
    image=np.asarray(gray)
    if image.ndim!=2:raise ValueError('须使用单张灰度题图')
    h,w=image.shape
    if box is None:box=[0,0,w,h]
    if not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(v) is not int for v in box):
        raise ValueError('裁区给整数像素左、上、右、下界')
    l,t,r,b=box
    if not (0<=l<r<=w and 0<=t<b<=h and (r-l)*(b-t)<=12000000):
        raise ValueError('核对裁区或只选单个轴测体')
    mask=image[t:b,l:r]<threshold
    out=dict(issues=[],profile=None,opening=opening)
    if corners is None:q=_auto(mask,side)
    else:
        if not isinstance(corners,list) or len(corners)!=4:raise ValueError('须给矩形所在面的四角')
        q=np.array(list(map(xy,corners)))-[l,t]
    if q is None or np.any(q<0) or np.any(q>=[r-l,b-t]) or _basis(q) is None:
        return dict(out,issues=['confirm_face_corners'])
    out['corners']=(q+[l,t]).tolist()
    frame=_basis(q)
    ink=_sample(mask,frame)
    if opening=='bottom':ink=ink[::-1]
    profile=_profile(ink,hypot(*frame[1]))
    if not profile:return dict(out,issues=['incomplete_slot_trace'])
    out.update(profile)
    if not out['profile']:out['issues'].append('unresolved_slot_slope')
    elif expect and out['profile']!=expect:out['issues'].append('slot_profile_conflict')
    return out
