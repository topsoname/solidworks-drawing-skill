"""Fast paper-space proposals. Only positions at already verified rims.

The network estimates the cost of using up space another leader may need.
Geometric tests, draw/readback and the user's datum policy stay independent.
Coordinates are paper mm. Each option is x,y, text box, arrow ray, cost, source.
"""
from math import hypot
import re
from functools import lru_cache

import numpy as np


def label(rows):
    # Include both the native shoulder and an allowance for a proportional font.
    def length(row):
        chars=re.sub(r'<[^>]+>', '〇', row)
        return sum(2.08 if ord(c)<128 else 3.65 for c in chars)
    w=4.+max(map(length,rows))
    return w,(3.55 if len(rows)==1 else 5.+4.3*(len(rows)-2)),3.8


def _hits(x,y,a,b,l,d,r,u):
    """Vectorised slab test. Parallel rays on a box boundary count as contact."""
    dx,dy=a-x,b-y
    px,py=abs(dx)<1.e-10,abs(dy)<1.e-10
    ix,iy=1./np.where(px,1.,dx),1./np.where(py,1.,dy)
    h,j=(l-x)*ix,(r-x)*ix
    k,m=(d-y)*iy,(u-y)*iy
    lo=np.maximum(np.where(px,0.,np.minimum(h,j)),np.where(py,0.,np.minimum(k,m)))
    hi=np.minimum(np.where(px,1.,np.maximum(h,j)),np.where(py,1.,np.maximum(k,m)))
    return ((~px|((x>=l)&(x<=r))) & (~py|((y>=d)&(y<=u))) &
            (np.maximum(lo,0.)<=np.minimum(hi,1.)))


def conflict(a,b):
    """Text/text and both leader/text directions. Inputs can broadcast."""
    l,d,r,u,x,y,h,k=np.moveaxis(a[...,2:10],-1,0)
    L,D,R,U,X,Y,H,K=np.moveaxis(b[...,2:10],-1,0)
    return (((l<=R)&(L<=r)&(d<=U)&(D<=u)) |
            _hits(x,y,h,k,L,D,R,U) | _hits(X,Y,H,K,l,d,r,u))


def crossing(a,b):
    x,y,h,k=np.moveaxis(a[...,6:10],-1,0)
    X,Y,H,K=np.moveaxis(b[...,6:10],-1,0)
    dx,dy=h-x,k-y
    vx,vy=H-X,K-Y
    return (((dx*(Y-y)-dy*(X-x))*(dx*(K-y)-dy*(H-x))<-.0001) &
            ((vx*(y-Y)-vy*(x-X))*(vx*(k-Y)-vy*(h-X))<-.0001))


_ANGLE=np.deg2rad((18.,31.,44.,57.,70.,79.))
_OUT=np.repeat((6.5,10.,15.,21.,28.,37.,49.,66.,86.),len(_ANGLE))
_CO=np.tile(np.cos(_ANGLE),9)
_SI=np.tile(np.sin(_ANGLE),9)
_OFFSET=np.tile((6.,12.,19.,27.,37.,48.,61.,78.),2)
_LANE=np.repeat((4.,16.),8)
_SIDE=np.array([-1.,-1.,1.,1.]).reshape(4,1)
_UP=np.array((-1.,1.,-1.,1.)).reshape(4,1)


def _proposals(pt,r,w,below,above,outline,ref,*,fine=False):
    """Common columns near the boundary and compact inward radial landings."""
    x,y=pt
    l,d,h,u=outline
    intervals,co,si=_OUT,_CO,_SI
    if fine:
        # Rare case: the only available corridor lies between neighbouring
        # drilled openings or existing witness lines, between the coarse rays.
        angles=np.deg2rad(np.arange(13.,85.,2.))
        extents=np.arange(7.,106.,5.)
        intervals=np.repeat(extents,len(angles))
        co=np.tile(np.cos(angles),len(extents))
        si=np.tile(np.sin(angles),len(extents))
    dx=np.broadcast_to((intervals+r)*co,(4,len(intervals)))
    dy=np.broadcast_to(np.concatenate(((intervals+r)*si,_OFFSET)),(4,len(intervals)+len(_OFFSET)))
    ext=(np.where(_SIDE>0,h,l)-x)*_SIDE+_LANE
    ex=x+_SIDE*np.concatenate((dx,ext),axis=1)
    ey=y+_UP*dy
    # In SW 2021 the reference sits very near the shoulder on a two-row
    # callout. On a single-line diameter the reference is above the shoulder.
    cx,cy=ex+_SIDE*(w*.5-1.20),ey+(-.30 if below>4. else 2.04)
    span=np.hypot(ex-x,ey-y)
    valid=((ex-x)*_SIDE>1.75)&(span>r+4.2)
    tipx=x+r*(ex-x)/span
    tipy=y+r*(ey-y)/span
    outside=np.hypot(np.maximum(0.,np.maximum(l-cx,cx-h)),
                     np.maximum(0.,np.maximum(d-cy,cy-u)))
    cost=.65*(span-r)+.29*outside+np.maximum(0.,outside-24.)*.3
    cost+=np.maximum(0.,.26-np.minimum(abs(ex-x),abs(ey-y))/span)*16.
    return np.stack((cx,cy,cx-w/2.,cy-below,cx+w/2.,cy+above,tipx,tipy,ex,ey,cost,
                     np.full_like(cx,ref)),axis=-1)[valid]


def _near(objs,area):
    if not len(objs):return objs
    a,b,c,d=area
    x,y,u,v=objs.T
    return objs[(np.maximum(x,u)>=a)&(np.minimum(x,u)<=c)&(np.maximum(y,v)>=b)&(np.minimum(y,v)<=d)]


def _screen(a,lines,circles,boxes,others,limits,origin):
    """Reject text strikes, landings outside paper, and paths through other mouths."""
    l,d,r,u=a[:,2:6].T
    a=a[(l>=limits[0])&(d>=limits[1])&(r<=limits[2])&(u<=limits[3])]
    if not len(a):return a
    lo=a[:,[2,3,6,7,8,9]].reshape(-1,2).min(axis=0)-1.
    hi=a[:,[4,5,6,7,8,9]].reshape(-1,2).max(axis=0)+1.
    area=tuple(lo)+tuple(hi)
    for objects,protect_path in ((others,False),(boxes,True)):
        if not len(a):break
        subset=_near(objects,area)
        if not len(subset):continue
        l,d,r,u,x,y,h,k=a[:,2:10].T[:,:,None]
        L,D,R,U=subset.T
        bad=(l<=R)&(L<=r)&(d<=U)&(D<=u)
        if protect_path:bad|=_hits(x,y,h,k,L,D,R,U)
        a=a[~bad.any(axis=1)]
    if not len(a):return a
    # Full rings are tested analytically. A large boss can contain an
    # annotation. Small discs retain clearance to the whole opening.
    if len(circles):
        i,j,R,full=circles.T
        near=(i+R>=lo[0])&(i-R<=hi[0])&(j+R>=lo[1])&(j-R<=hi[1])
        if near.any():
            i,j,R,full=circles[near].T
            l,d,r,u,x,y,h,k=a[:,2:10].T[:,:,None]
            dx=np.maximum(0.,np.maximum(l-i,i-r))
            dy=np.maximum(0.,np.maximum(d-j,j-u))
            inner=np.maximum(abs(l-i),abs(r-i))**2+np.maximum(abs(d-j),abs(u-j))**2
            bad=(dx*dx+dy*dy<=(R+.35)**2)&((R<=12.)|(inner>=(R-.35)**2))
            vx,vy=h-x,k-y
            t=np.clip(((i-x)*vx+(j-y)*vy)/(vx*vx+vy*vy),0.,1.)
            hit=(x+t*vx-i)**2+(y+t*vy-j)**2<=(R+.65)**2
            small=(R<=11.)&(full>0.)&(np.hypot(i-origin[0],j-origin[1])>R+.01)
            a[:,10]+=.45*np.sum(hit&~small,axis=1)
            a=a[~(bad|(hit&small)).any(axis=1)]
    for j in range(0,len(lines),256):
        if not len(a):break
        segs=_near(lines[j:j+256],area)
        if not len(segs):continue
        l,d,r,u,x,y,h,k=a[:,2:10].T[:,:,None]
        X,Y,H,K=segs.T
        bad=_hits(X,Y,H,K,l-.42,d-.42,r+.42,u+.42)
        # A few crossings of unlabelled contour lines are preferable to
        # moving a legible callout away from its own view.
        vx,vy=h-x,k-y
        p=((X-x)*vy-(Y-y)*vx)*((H-x)*vy-(K-y)*vx)
        q=((x-X)*(K-Y)-(y-Y)*(H-X))*((h-X)*(K-Y)-(k-Y)*(H-X))
        a[:,10]+=.85*np.sum((p<0.)&(q<0.),axis=1)
        a=a[~bad.any(axis=1)]
    return a


def _array(items):
    return np.asarray(items,dtype=float).reshape(-1,4)


def _geometry(edges,scale):
    segs=[]
    rings=set()
    arcs={}
    for g in edges.values():
        if g[1]=='l':segs.append(g[2:6])
        elif g[1]=='c' and g[4]>0 and g[5]>.001:
            radius=scale*g[4]/2
            if len(g)>8 and (abs(hypot(g[7][0]-g[2],g[7][1]-g[3])-radius)>.03 or
                             abs(g[7][2]-g[8][2])>.03):
                if g[7][:2]!=g[8][:2]:segs.append([*g[7][:2],*g[8][:2]])
                continue
            if g[5]<359.99 and len(g)>8:
                arcs[g[0]]=g
            else:
                rings.add((g[2],g[3],radius,float(g[5]>=359.99)))
    if arcs:
        from sheet_layout import Layout
        segments=Layout({}, {'v':arcs}, {'v':scale}).lines
        segs.extend(row[2] for row in segments)
    return _array(segs),_array(sorted(rings))


def _diverse(a,limit=56):
    # Keep the best landing in each small square before taking another.
    if not len(a):return a
    order=np.argsort(a[:,10],kind='stable')
    if len(a)<=limit:return a[order]
    a=a[order]
    cells=np.floor(a[:,:2]/7.).astype(np.int64)
    ids=cells[:,0]*100000+cells[:,1]
    _,idx=np.unique(ids,return_index=True)
    ids=np.sort(idx)[:limit]
    if len(ids)<limit:
        rest=np.ones(len(a),bool)
        rest[ids]=False
        ids=np.sort(np.r_[ids,np.flatnonzero(rest)[:limit-len(ids)]])
    return a[ids]


def occluded(origin,radius,rectangles):
    """Do not waste a finer search on an entirely covered rim."""
    x,y=origin
    return any(l<=x-radius and d<=y-radius and r>=x+radius and u>=y+radius
               for l,d,r,u in rectangles)


def options(families,views,geo,limits,blocked):
    """For every label, keep only approved alternative origins and references."""
    result=[]
    guard=_array(blocked)
    out={k:v['outline'] for k,v in views.items() if k in geo and 'outline'in v}
    prepared={}
    # A centre-mark circle and upcoming angle legs are absent from a
    # solid-edge scan. Reserve them for every callout in the same view.
    pitches={}
    for group in families:
        for t in group:
            if 'openings' in t:
                pitches.setdefault(t['view'],[]).append(t)
    for group in families:
        proposals=[]
        for ix,t in enumerate(group):
            k=t['view']
            s=views[k]['scale']
            if k not in prepared:
                l,d,r,u=out[k]
                others=_array([b for j,b in out.items() if k!=j and
                               (b[2]<l or b[0]>r or b[1]>u or b[3]<d)])
                lines,rings=_geometry(geo[k],s)
                if k in pitches:
                    bands=[(*p['center'],p['value']*s*.5,0.) for p in pitches[k]]
                    rays=[v for p in pitches[k] for v in p.get('layout_strokes',())]
                    rings=np.vstack((rings,_array(bands)))
                    if rays:lines=np.vstack((lines,_array(rays)))
                prepared[k]=(lines,rings,others)
            lines,rings,others=prepared[k]
            origin=t['center']
            def rays(fine=False):
                a=_proposals(origin,t['value']*s*.5,*label(t['rows']),out[k],ix,fine=fine)
                if 'land_half' in t:
                    # A keyed cylinder only has material on the intact arc.
                    axis=np.asarray(t['land_half'])
                    a=a[((a[:,6:8]-origin)@axis)>.05*t['value']*s]
                if 'openings' in t:
                    # A native pitch diameter must point to the pitch line
                    # between holes, never at an opening or its centre cross.
                    for x,y,r in t['openings']:
                        a=a[np.hypot(a[:,6]-x,a[:,7]-y)>r+1.9]
                if 'sector' in t:
                    # A true radius must meet the interior of this specific
                    # arc. Keep a margin for the native shoulder calculation.
                    start,width=t['sector']
                    radius=t['value']*s*.5
                    delta=np.remainder(np.arctan2(a[:,7]-origin[1],a[:,6]-origin[0])-start,2*np.pi)
                    edge=min(width*.28,max(.045,.45/radius))
                    mask=(delta>edge)&(delta<width-edge)
                    a=a[mask]
                    a[:,10]+=1.1*abs(2.*delta[mask]/width-1.)
                return a
            a=rays()
            a=_screen(a,lines,rings,guard,others,limits,origin)
            if (not len(a) and not any(map(len,proposals)) and
                    not occluded(origin,t['value']*s*.5,guard)):
                samples=rays(True)
                if len(samples):
                    a=np.vstack([_screen(samples[j:j+384],lines,rings,guard,others,limits,origin)
                                 for j in range(0,len(samples),384)])
            proposals.append(a)
        result.append(_diverse(np.vstack(proposals)))
    return result

MAX_LOSS=60.


def _value(a,b):
    return a[:,10]+3.2*crossing(a,b)


def _pair_features(a,b):
    """For one contested best placement b[0], encode its alternatives.

    Expensive pairwise visibility against *all* placements is reserved for
    the training oracle. Runtime looks only at the best three locations.
    """
    j=np.minimum((0,1,2,6,14),len(b)-1)
    gap=np.minimum(30.,b[j,10]-b[0,10])/15.
    dist=np.hypot(b[j,0]-b[0,0],b[j,1]-b[0,1])
    head=b[0]
    base=[min(len(b),36)/36.,(head[4]-head[2])/35.,(head[5]-head[3])/16.,
          np.hypot(head[6]-head[8],head[7]-head[9])/35.,*gap[1:],
          dist[1]/30.,dist[2]/30.,dist[3]/40.]
    w=np.minimum(a[:,4],head[4])-np.maximum(a[:,2],head[2])
    h=np.minimum(a[:,5],head[5])-np.maximum(a[:,3],head[3])
    d=np.hypot(a[:,0]-head[0],a[:,1]-head[1])
    tight=conflict(a[:,None,:],b[None,j[1:3],:])
    var=np.column_stack((w/20.,h/10.,d/30.,tight,
                         np.hypot(a[:,0]-head[6],a[:,1]-head[7])/30.,
                         (a[:,4]-a[:,2])/35.,(a[:,5]-a[:,3])/16.))
    return np.clip(np.column_stack((np.broadcast_to(base,(len(a),len(base))),var)),-2.,2.)


def _oracle(a,b):
    bad=conflict(a[:,None,:],b[None,:,:])
    return np.minimum(MAX_LOSS,np.where(bad,1.e6,b[None,:,10]).min(axis=1)-b[0,10])


@lru_cache(maxsize=1)
def _weights():
    from leader_weights import W1,B1,W2,B2
    return tuple(np.asarray(w) for w in (W1,B1,W2,B2))


def predict(features):
    W1,B1,W2,B2=_weights()
    z=np.maximum(0.,features@W1+B1)
    return np.clip(z@W2+B2,0.,MAX_LOSS)


def _penalty(a,others,mode,collect):
    result=np.zeros(len(a))
    if mode=='local' and collect is None:return result
    best=np.asarray([b[0] for b in others])
    hit=conflict(a[:,None,:],best[None,:,:])
    if not hit.any():return result
    if mode=='fixed':
        result+=4.*hit.sum(axis=1)
    if mode=='oracle' and collect is None:
        # Resolve all threatened landings in one batch rather than one by one.
        ia,ib=np.nonzero(hit)
        ids,inv=np.unique(ib,return_inverse=True)
        sizes=np.array([len(others[j]) for j in ids])
        K=int(sizes.max())
        other=np.zeros((len(ids),K,a.shape[1]))
        other[:,:,10]=1.e6
        for j,k in enumerate(ids):other[j,:sizes[j]]=others[k]
        for start in range(0,len(ia),512):
            take=ia[start:start+512]
            test=other[inv[start:start+512]]
            bad=conflict(a[take,None,:],test)
            loss=np.where(bad,1.e6,test[:,:,10]).min(axis=1)-test[:,0,10]
            np.add.at(result,take,np.minimum(MAX_LOSS,loss))
        return result
    offsets=[]
    fields=[]
    for k in np.flatnonzero(hit.any(axis=0)):
        idx=np.flatnonzero(hit[:,k])
        b=others[k]
        if mode=='fixed' and len(b)>3:continue
        if len(b)<=3 or mode=='oracle' or collect is not None:
            values=_oracle(a[idx],b)
            if collect is not None and len(b)>3:
                collect.append((_pair_features(a[idx],b),values))
            if len(b)<=3 or mode=='oracle':
                result[idx]+=values-(4. if mode=='fixed' else 0.)
                continue
        if mode=='learned':
            offsets.append(idx)
            fields.append(_pair_features(a[idx],b))
    if offsets:
        np.add.at(result,np.concatenate(offsets),predict(np.vstack(fields)))
    return result


def solve(bank,mode='learned',*,collect=None):
    """Most constrained first. Keep the physical geometry and text immutable."""
    chosen={}
    pool={j:a for j,a in enumerate(bank) if len(a)}
    while pool:
        def urgency(i):
            a=pool[i]
            # Actual nearby choices matter more than the count of distant ones.
            return (min(12,len(a)),np.count_nonzero(a[:,10]<=a[0,10]+7.),
                    -a[0,10],i)
        k=min(pool,key=urgency)
        a=pool.pop(k)
        if pool:
            loss=_penalty(a,list(pool.values()),mode,collect)
            pick=a[int(np.argmin(a[:,10]+loss))]
        else:pick=a[0]
        chosen[k]=_restore(bank,k,pick)
        if not pool:continue
        stacked=np.vstack(list(pool.values()))
        ok=~conflict(stacked,pick)
        cost=_value(stacked,pick)
        start=0
        for j,b in list(pool.items()):
            end=start+len(b)
            active=ok[start:end]
            if not active.any():
                del pool[j]
            elif not np.array_equal(b[:,10],cost[start:end]):
                sub=b[active]
                sub[:,10]=cost[start:end][active]
                pool[j]=sub[np.argsort(sub[:,10],kind='stable')]
            elif not active.all():
                pool[j]=b[active]
            start=end
    return chosen


def score(bank,chosen):
    """Prefer complete coverage, then short readable paths with few crossings."""
    if not chosen:return len(bank),0.,0,0.
    z=np.array(list(chosen.values()))
    cross=int(np.triu(crossing(z[:,None,:],z[None,:,:]),k=1).sum())
    return (len(bank)-len(chosen),float(z[:,10].sum()+3.2*cross),
            cross,float(np.hypot(z[:,6]-z[:,8],z[:,7]-z[:,9]).sum()))


def _restore(bank,i,pick):
    # The greedy solver stores a temporary crossing penalty in column 10.
    return bank[i][np.flatnonzero((bank[i][:,0]==pick[0])&(bank[i][:,1]==pick[1])&
                                  (bank[i][:,11]==pick[11])&(bank[i][:,6]==pick[6]))[0]]


def refine(bank,placed):
    """Try legal local moves and single swaps. An accepted size never disappears."""
    chosen=dict(placed)
    missing=[i for i,poses in enumerate(bank) if len(poses) and i not in chosen]
    for i in missing:
        keys=list(chosen)
        if not keys:continue
        rest=np.stack(list(chosen.values()))
        a=bank[i]
        occupied=conflict(a[:,None,:],rest[None,:,:])
        free=np.flatnonzero(~occupied.any(axis=1))
        if len(free):
            chosen[i]=a[free[0]]
            continue
        repaired=None
        for ii in np.flatnonzero(occupied.sum(axis=1)==1):
            jj=int(np.argmax(occupied[ii]))
            j=keys[jj]
            x=bank[j]
            b=rest.copy()
            b[jj]=a[ii]
            valid=np.flatnonzero(~conflict(x[:,None,:],b[None,:,:]).any(axis=1))
            if not len(valid):continue
            cost=x[valid,10]+3.2*crossing(x[valid,None,:],b[None,:,:]).sum(axis=1)
            k=int(cost.argmin())
            value=cost[k]+a[ii,10]-rest[jj,10]
            if repaired is None or value<repaired[0]:
                repaired=value,ii,j,valid[k]
            if value<16.:break
        if repaired:
            _,ii,j,jj=repaired
            chosen[j]=bank[j][jj]
            chosen[i]=a[ii]
    if len(chosen)<2:return chosen
    z=np.stack(list(chosen.values()))
    keys=list(chosen)
    crosses=crossing(z[:,None,:],z[None,:,:]).sum(axis=1)
    savings=z[:,10]+3.2*crosses-np.array([bank[i][0,10] for i in keys])
    for n in np.argsort(-savings):
        if savings[n]<.001:break
        i=keys[n]
        poses=bank[i]
        total=chosen[i][10]+3.2*crossing(chosen[i],z).sum()
        a=poses[poses[:,10]<total-.001]
        if not len(a):continue
        peers=z[np.arange(len(z))!=n]
        eligible=~conflict(a[:,None,:],peers[None,:,:]).any(axis=1)
        if not eligible.any():continue
        candidates=a[eligible]
        costs=candidates[:,10]+3.2*crossing(candidates[:,None,:],peers[None,:,:]).sum(axis=1)
        h=int(costs.argmin())
        if costs[h]+.001<total:
            chosen[i]=candidates[h]
            z[n]=candidates[h]
    return chosen


def place(bank,*,assist=True):
    primary=refine(bank,solve(bank,'oracle'))
    first=score(bank,primary)
    # Try a second assignment only for a measurable readability problem.
    if assist and len(primary)>1 and (first[2] or first[0]>sum(not len(p) for p in bank)):
        alt=refine(bank,solve(bank,'learned'))
        second=score(bank,alt)
        if second[0]<first[0] or (second[0]==first[0] and second[2]<=first[2]
                                 and second[1]+.01<first[1]):
            return alt
    return primary
