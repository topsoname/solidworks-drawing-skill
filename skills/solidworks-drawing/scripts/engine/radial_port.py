"""Read the two wall crossings of a radial port from aligned front and plan.

Study of a straight, concentric boss cut by an orthogonal, centred drill in
a *known* cylindrical land. The image must be rectified and the two views
at the same scale. A pair of lips does not prove the machining operation or
that threads run through. Never turn pixel distances into model dimensions.
"""
from math import sqrt,hypot


def _runs(mask):
    import numpy as np
    return np.flatnonzero(np.diff(np.r_[0,mask,0].astype('i'))).reshape(-1,2)


def _circle(ink,initial):
    """Fit the middle of each continuous stroke, rejecting crossings."""
    import numpy as np
    x,y,r=map(float,initial)
    angles=np.linspace(0.,6.283185307179586,144,endpoint=False)
    c,s=np.cos(angles),np.sin(angles)
    w,h=ink.shape[1],ink.shape[0]
    design=np.column_stack((c,s,np.ones_like(c)))
    for i in range(4):
        band=max(6,min(15,int(r*.18)+3))
        offsets=np.arange(-band,band+.2,.5)
        u=np.rint(x+c[:,None]*(r+offsets)).astype(int)
        v=np.rint(y+s[:,None]*(r+offsets)).astype(int)
        inside=(u>=0)&(v>=0)&(u<w)&(v<h)
        obs=ink[v.clip(0,h-1),u.clip(0,w-1)]&inside
        # Nearest stroke and its two limits on every ray.
        pos=np.where(obs,abs(offsets),1.e5).argmin(axis=1)[:,None]
        ix=np.arange(len(offsets))
        low=np.where((ix<pos)&~obs,ix,-1).max(axis=1)+1
        high=np.where((ix>pos)&~obs,ix,len(offsets)).min(axis=1)-1
        valid=obs[np.arange(len(c)),pos[:,0]]&(low>0)&(high<len(offsets)-1)
        residual=(high+low)*.25-band
        thick=(high-low+1)*.5
        valid&=(thick<max(7,r*.21))
        if i>=2:valid&=abs(residual)<max(1.6,r*.035)
        if valid.mean()<(.7 if i==3 else .49):return
        dx,dy,dr=np.linalg.lstsq(design[valid],residual[valid],rcond=None)[0]
        x+=dx;y+=dy;r+=dr
        if r<7 or min(x,y,w-x,h-y)<r-1:return
    if np.quantile(abs(residual[valid]),.75)>max(1.7,r*.028):return
    return dict(x=float(x),y=float(y),r=float(r),thickness=float(np.median(thick[valid])))


def _rings(ink,center):
    import numpy as np
    x,y=center
    m=int(min(x,y,ink.shape[1]-x,ink.shape[0]-y))
    if m<17:return []
    t=np.linspace(0.,2*np.pi,236,endpoint=False)[:,None]
    r=np.arange(5,m-1)
    u=np.rint(x+np.cos(t)*r).astype(int)
    v=np.rint(y+np.sin(t)*r).astype(int)
    strength=ink[v,u].mean(axis=0)
    out=[]
    for start,end in _runs(strength>.42):
        candidate=_circle(ink,(x,y,(r[start]+r[end-1])/2))
        if (candidate and hypot(x-candidate['x'],y-candidate['y'])<2 and
                not any(abs(row['r']-candidate['r'])<2 for row in out)):out.append(candidate)
    return sorted(out,key=lambda row:row['r'])


def _seed(a):
    import cv2
    mask=a<180
    bl=cv2.GaussianBlur(a,(5,5),1.1)
    circles=cv2.HoughCircles(bl,cv2.HOUGH_GRADIENT,1,8,param1=103,param2=22,
                             minRadius=8,maxRadius=int(min(a.shape)*.48))
    if circles is None:return
    seen=[]
    for p in circles[0,:26]:
        if any(hypot(p[0]-x,p[1]-y)<4 for x,y in seen):continue
        found=_circle(mask,p)
        if not found:continue
        if any(hypot(found['x']-x,found['y']-y)<4 for x,y in seen):continue
        seen.append((found['x'],found['y']))
        yield found


def _vertical(ink,x,a,b,pad=2.):
    import numpy as np
    start,end=sorted((round(a),round(b)))
    reach=max(1,round(pad))
    if start<0 or end>=len(ink) or end-start<5 or x<reach or x+reach>=ink.shape[1]:return
    row=ink[start:end+1,round(x)-reach:round(x)+reach+1].any(axis=1)
    areas=_runs(row)
    return dict(coverage=round(float(row.mean()),3),
                longest=round(float(max((v-u for u,v in areas),default=0)/len(row)),3),
                parts=len(areas))


def _inspect(f,p,c,rings):
    """Require exactly one matched mouth, front walls and two end-view rims."""
    x,y,r=c['x'],c['y'],c['r']
    candidates=[]
    for u,v in zip(rings,rings[1:]):
        a,b=u['r'],v['r']
        if r>=a-3 or b-a<9:continue
        X,Y=(u['x']+v['x'])/2,(u['y']+v['y'])/2
        if abs(X-x)>max(1.8,.04*r):continue
        walls=[_vertical(f,x+sign*w,y-r,y+r) for w in (a,b) for sign in (-1,1)]
        if not all(walls) or min(z['coverage'] for z in walls)<.23:continue
        if min(z['coverage'] for z in walls[2:])<.78:continue
        # The wall endpoints on a tangent to the port are chords, not radii.
        lo=sqrt(a*a-r*r)+u['thickness']*.65+1.
        hi=sqrt(b*b-r*r)-v['thickness']*.65-1.
        if hi-lo<7:continue
        evidence={}
        for direction in (-1,1):
            scores=[]
            for sign in (-1,1):
                row=_vertical(p,X+sign*r,Y+direction*lo,Y+direction*hi)
                if not row:break
                offset=min(6.,.38*r)
                flanks=[_vertical(p,X+sign*r+q*offset,Y+direction*lo,Y+direction*hi,1)
                        for q in (-1,1)]
                noise=min((s['coverage'] for s in flanks if s),default=1.)
                row['contrast']=round(row['coverage']-noise,3)
                scores.append(row)
            if len(scores)!=2:break
            on=all(z['coverage']>=.36 and z['longest']>=.13 and z['contrast']>.25 for z in scores)
            off=all(z['coverage']<=.14 for z in scores)
            evidence[direction]=dict(edges=scores,reading='pair' if on else 'empty' if off else 'uncertain')
        if len(evidence)==2:
            candidates.append(dict(port=c,rings=[u,v],evidence=evidence))
    return candidates


def _split(ink):
    """A shared centreline may bridge an otherwise clear gap between views."""
    import numpy as np
    h,w=ink.shape
    thin=max(2,min(7,round(w*.014)))
    picks=[]
    for lo,hi in _runs(ink.sum(axis=1)<=thin):
        a,b=int(lo),int(hi)
        cut=(a+b)//2
        if not .19*h<cut<.81*h or b-a<3:continue
        trim=(b-a)//4
        occupied=np.flatnonzero(ink[a+trim:b-trim].any(axis=0))
        x=None
        if len(occupied):
            # Do not admit a longitudinal web or two boundary lines.
            first,last=map(int,(occupied[0],occupied[-1]))
            if last-first>=thin:continue
            x=.5*(first+last)
        picks.append((b-a,cut,x))
    if picks:return max(picks,key=lambda p:p[:2])[1:]


def read(gray,*,method,hidden,expect=None):
    """Coordinates in the normalised crop. First angle has the plan below."""
    import cv2
    import numpy as np
    if method not in ('first','third') or type(hidden)!=bool or expect not in (None,'near','far','both'):
        raise ValueError('须明确第一或第三角及是否完整显示不可见轮廓')
    a=np.asarray(gray)
    if a.ndim!=2 or a.dtype!='uint8' or min(a.shape)<88:raise ValueError('需提供足够清晰的两视图灰度裁片')
    h,w=a.shape
    if w>4*h or h>6*w:return dict(issues=['crop_two_aligned_views'])
    if h>600:
        a=cv2.resize(a,(round(w*560/h),560),interpolation=cv2.INTER_AREA)
    h,w=a.shape
    division=_split(a<190)
    if division is None:return dict(issues=['separate_the_aligned_views'])
    cut,axis=division
    f,p=a[:cut],a[cut:]
    if method=='third':f,p=p,f
    result=dict(issues=[],image=[w,h],split=cut,method=method)
    plans=[]
    for ring in _seed(p):
        bank=_rings(p<180,(ring['x'],ring['y']))
        if len(bank)>=2:plans.append(bank)
    rows=[row for c in _seed(f) for bank in plans for row in _inspect(f<180,p<180,c,bank)]
    if len(rows)!=1:
        return dict(result,candidates=len(rows),issues=['confirm_unique_boss_and_port'])
    row=rows[0]
    if axis is not None:
        if any(abs(x['x']-axis)>max(2.5,.05*row['port']['r'])
               for x in [row['port'],*row['rings']]):
            return dict(result,issues=['check_shared_axis'])
        result['shared_axis']=axis
    # The near wall is the one in front in the front view. The plan in
    # both first and third angle looks down, with the nearest edge below.
    result.update(front_circle=row['port'],plan_rings=row['rings'],
                  walls={name:row['evidence'][k] for name,k in (('near',1),('far',-1))})
    seen=[k for k,v in result['walls'].items() if v['reading']=='pair']
    if not hidden:result['issues'].append('confirm_hidden_edge_visibility')
    if not seen or any(v['reading']=='uncertain' for v in result['walls'].values()):
        result['issues'].append('confirm_end_view_lips')
    if not result['issues']:
        result['opening']='both' if len(seen)==2 else seen[0]
        # With a horizontal radial axis the orthogonal profile on the left
        # view curves inward by R - sqrt(R^2 - r^2) at the port centre.
        # Report dimensionless samples only, never manufactured radii.
        R=row['rings'][-1]['r']
        ratio=row['port']['r']/R
        result['left_profile']={}
        for wall in seen:
            sign=1 if wall=='near' else -1
            sample={}
            for name,ring in zip(('inner_hidden','outer_visible'),row['rings']):
                radius=ring['r']/R
                sample[name]=[[sign*sqrt(radius**2-(1-z*z)*ratio**2),ratio*z]
                              for z in (-1.,-.75,-.5,-.25,0.,.25,.5,.75,1.)]
            result['left_profile'][wall]=sample
        if expect is not None and expect!=result['opening']:result['issues'].append('check_radial_wall')
    return result
