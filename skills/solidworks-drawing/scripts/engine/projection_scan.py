"""Read a horizontal projection symbol from a local grayscale title region.

This is a proposal for an aligned scan. Use actual sheet settings on native
documents. No OCR, model access, image export or drawing edits are involved.
"""
from bisect import bisect_left,bisect_right
from math import dist
from projection_method import evaluate as projection
from section_register import evaluate as register
from projection_intervals import xy,number


def _bars(ink,minimum):
    """Merge neighbouring columns of an uninterrupted vertical end stroke."""
    import numpy as np
    jumps=np.diff(ink.T.view(np.int8),axis=1,prepend=np.int8(0),append=np.int8(0))
    xs,ys=np.nonzero(jumps==1)
    ends=np.nonzero(jumps==-1)[1]-1
    valid=np.flatnonzero(ends-ys>=minimum)
    groups=[]
    active=[]
    for x,lo,hi in zip(xs[valid].tolist(),ys[valid].tolist(),ends[valid].tolist()):
        active=[g for g in active if x-g[1]<=1]
        tol=max(2.,.045*(hi-lo))
        for g in active:
            if max(abs(g[2]-lo),abs(g[3]-hi))<=tol:
                g[1]=x
                break
        else:
            g=[x,x,lo,hi]
            active.append(g)
            groups.append(g)
    for a,b,y,Y in groups:
        w=b-a+1
        r=(Y-y+1-w)*.5
        if w<=.45*r and r>=minimum*.38:
            yield (a+b)*.5,(y+Y)*.5,r,w


def _sample(ink,xx,yy):
    import numpy as np
    x=np.rint(xx).astype(int);y=np.rint(yy).astype(int)
    return ink[np.clip(y,0,ink.shape[0]-1),np.clip(x,0,ink.shape[1]-1)]


def _ring(ink,x,y,R,r,stroke):
    """Check arcs away from both axes and white space between the rims."""
    import numpy as np
    t=np.deg2rad(np.arange(4)[:,None]*90+np.linspace(18,72,13))
    u,v=np.cos(t),np.sin(t)
    tol=max(1.25,.06*R,.75*stroke)
    tol=min(tol,.35*(R-r))
    scores=[]
    cx=x[:,None,None,None]
    for radius in (R,r):
        radii=radius+np.linspace(-tol,tol,max(3,int(2*tol+2)))[:,None,None]
        on=_sample(ink,cx+u*radii,y+v*radii).any(axis=1)
        scores.append(on.mean(axis=2).min(axis=1))
    white=_sample(ink,cx[:,0]+u*(R+r)*.5,y+v*(R+r)*.5).mean(axis=(1,2))
    return np.minimum(*scores)-white


def _detect(ink,minimum,axes):
    import numpy as np
    bars=sorted(_bars(ink,minimum))
    keys=[a[0] for a in bars]
    u=np.linspace(.08,.92,19)
    for a,ya,r,wa in bars:
        start=bisect_left(keys,a-9*r)
        stop=bisect_right(keys,a+9*r)
        for b,yb,R,wb in bars[start:stop]:
            if not (.31*R<r<.79*R and 1.1*R<abs(a-b)<3.8*R and
                    abs(ya-yb)<=max(1.8,.07*R) and R>=minimum):continue
            tol=max(1.,.06*R,.65*max(wa,wb))
            y=(ya+yb)/2
            X=a+u*(b-a)
            radii=r+u*(R-r)
            y=max((y,y+.75,y-.75),key=lambda yz:_sample(axes,X,yz).mean())
            if _sample(axes,X,y).mean()<.24:continue
            q=np.linspace(-tol,tol,max(3,int(2*tol+2)))[:,None]
            sides=[_sample(ink,X,y+sign*radii+q).any(axis=0).mean() for sign in (-1,1)]
            if min(sides)<.84:continue
            # A cross in a table or the stems of a letter must not match.
            if _sample(ink,X,y+radii*.55).mean()>.32:continue
            direction=1 if b>a else -1
            for off,sgn in ((a,-direction),(b,direction)):
                x=np.arange(round(off+sgn*1.14*R),round(off+sgn*4.25*R),sgn,dtype=float)
                x=x[(x>R)&(x<ink.shape[1]-1-R)]
                if not len(x):continue
                scores=_ring(ink,x,y,R,r,max(wa,wb))
                if scores.max()<.72:continue
                axis=np.linspace(-1.12*R,1.12*R,51)
                xx=x[:,None]
                across=_sample(axes,xx+axis,y).mean(axis=1)
                up=_sample(axes,xx,axis+y).mean(axis=1)
                good=(scores>=.72)&(up>=.4)&(across>=.4)
                if not good.any():continue
                j=int(np.argmax(good*(scores+.16*(up+across))))
                c=float(x[j])
                sym=dict(ends=[[[a,y-r],[a,y+r]],[[b,y-R],[b,y+R]]],
                         circles=[[c,y,r],[c,y,R]])
                result=projection(dict(symbol=sym,resolution=.55))
                if not result.get('method'):continue
                yield dict(method=result['method'],symbol=sym,
                           bounds=[min(a,b,c-R),y-R,max(a,b,c+R),y+R],
                           support=round(float(min(*sides,scores[j])),3))


def scan(gray,threshold=170,minimum_radius=10,box=None):
    """Use a 2-D array of pixel intensities in 0..255, black on white."""
    import numpy as np
    gray=np.asarray(gray)
    if (gray.ndim!=2 or not gray.size or gray.dtype!=np.uint8 or
            type(threshold)!=int or not 1<=threshold<=254 or
            type(minimum_radius)!=int or minimum_radius<7):
        raise ValueError('需要灰度 8 位图像、有效阈值和最小外半径')
    height,width=gray.shape
    if box is None:box=[0,0,width,height]
    if (not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(x)!=int for x in box)
            or not 0<=box[0]<box[2]<=width or not 0<=box[1]<box[3]<=height):
        raise ValueError('标题栏范围为左、上、右、下像素坐标')
    x,y,right,bottom=box
    hits=[]
    crop=gray[y:bottom,x:right]
    for row in sorted(_detect(crop<threshold,minimum_radius,crop<max(232,threshold)),
                      key=lambda q:-q['support']):
        sym=row['symbol']
        for point in sym['circles']+[p for end in sym['ends'] for p in end]:
            point[0]+=x;point[1]+=y
        row['bounds']=[t+u for t,u in zip(row['bounds'],[x,y,x,y])]
        c=sym['circles'][-1]
        if any(q['method']==row['method'] and
               dist(q['symbol']['circles'][-1],c)<c[2]*.22 for q in hits):continue
        hits.append(row)
    return hits


def read(gray,*,targets=None,method=None,resolution=2.,**options):
    """Infer names only for registered, directly aligned basic views."""
    if method is not None and method not in ('first','third'):raise ValueError('未知制式')
    if number(resolution)<=0:raise ValueError('同名点对齐误差须为正值')
    if targets is None:targets={}
    if not isinstance(targets,dict):raise ValueError('请按视图登记投影同名点')
    for tag,spec in targets.items():
        if (not isinstance(tag,str) or not tag.strip() or not isinstance(spec,dict)
                or set(spec)-{'front','point','shown'} or not {'front','point'}<=set(spec)):
            raise ValueError('每一组应提供主视图和目标视图的同名点')
        xy(spec['front']);xy(spec['point'])
        if 'shown' in spec and spec['shown'] not in ('L','R','U','D'):
            raise ValueError('已标视图不是基本方向')
    hits=scan(gray,**options)
    out=dict(issues=[],symbols=hits,views={})
    if len(hits)!=1:
        out['issues'].append('no_symbol' if not hits else 'multiple_symbols')
        return out
    actual=hits[0]['method']
    if method and method!=actual:
        out['issues'].append('method_conflict')
        return out
    out['method']=actual
    for tag,spec in targets.items():
        args=dict(front=spec['front'],parent=spec['point'],
                  method=actual,y_down=True,resolution=resolution)
        if 'shown' in spec:args['shown']=dict(view=spec['shown'])
        result=register(args)
        out['views'][tag]=result
        out['issues'].extend(tag+':'+error for error in result['issues'])
    return out
