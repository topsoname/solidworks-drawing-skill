"""Train and compare a tiny occupancy predictor on original drawing exercises.

No CAD, files from a real drawing or network access are used. Only public API
field shapes and paper-space geometry. Run from the repository root.
"""
import argparse
import math
import os
from pathlib import Path
import sys
import time

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np

ENGINE=Path(__file__).resolve().parents[1]/'skills'/'solidworks-drawing'/'scripts'/'engine'
sys.path.insert(0,str(ENGINE))
import leader_space as rank

TRAIN=('row','flange','stair')
DEV=('pitch','bevel')
TEST=('fork','twin','arc')
CLIP=(8.,8.,312.,232.)


def exercise(rng,kind):
    """Make distinct feature families. Radii below are on the sheet."""
    points=[]
    geo={}
    kept=[]
    plans=[]
    def line(x,y,u,v):
        i=len(geo)
        geo[i]=[i,'l',x,y,u,v,0.,0.,[x,y,0.],[u,v,0.]]
    def polygon(pts):
        for a,b in zip(pts,pts[1:]+pts[:1]):line(*a,*b)
    def circle(x,y,r):
        i=len(geo)
        geo[i]=[i,'c',x,y,r*2.,360.,0.,[x+r,y,0.],[x+r,y,0.],[x,y,0.]]
    def at(x,y,rad=None):
        r=rng.uniform(1.4,4.3) if rad is None else rad
        if any(math.hypot(x-x1,y-y1)<r+r1+.9 for x1,y1,r1 in points):return
        points.append((x,y,r))
        circle(x,y,r)
        if rng.random()<.22:circle(x,y,r*.64)
    def ring(x,y,r,n,a=0,span=math.tau):
        s=rng.uniform(1.6,min(3.8,.31*r*span/n))
        for i in range(n):
            ang=a+span*i/n
            at(x+r*math.cos(ang),y+r*math.sin(ang),s)
    cx=rng.uniform(125,195)
    cy=rng.uniform(95,145)
    w=rng.uniform(47,78)
    h=rng.uniform(30,59)
    l,r,x,y=cx-w,cx+w,cy-h,cy+h
    if kind=='row':
        polygon([(l,x),(r,x),(r,y),(l,y)])
        for k in (-.76,0.,.76):
            for t in np.linspace(-.82,.82,int(rng.integers(4,10))):
                at(cx+t*w,cy+k*h)
        line(l,x+10,r,x+10)
    elif kind=='flange':
        radius=min(w,h+13.)
        for q in (.30,.55,1.):circle(cx,cy,radius*q)
        ring(cx,cy,.76*radius,int(rng.integers(8,16)),rng.uniform(-1.,1.))
    elif kind=='stair':
        polygon([(l,x),(r,x),(r,y-16),(cx+10,y-16),(cx+10,y),(l,y)])
        line(l,cy-10,r,cy-10)
        for i in range(24):at(rng.uniform(l+7,r-7),rng.uniform(x+6,y-23))
        for i in range(6):at(rng.uniform(l+7,cx-1),y-8)
    elif kind=='pitch':
        polygon([(l,x),(r,x),(r,y),(l,y)])
        for y0 in (cy-.65*h,cy+.65*h):
            ring(cx,y0,w*.28,7,.13)
        for k in (-.79,.79):
            for p in (-.55,0.,.55):at(cx+k*w,cy+p*h)
    elif kind=='bevel':
        polygon([(l,cy),(cx,x),(r,cy),(cx,y)])
        for j in range(7):
            xx=(j-3)*.26
            for yy in (0.,-.17,.17):at(cx+xx*w,cy+yy*h)
        line(cx,x,cx,y)
    elif kind=='fork':
        polygon([(l,x),(r,x),(r,y),(cx+13,y),(cx+13,cy-12),
                 (cx-13,cy-12),(cx-13,y),(l,y)])
        for k in (-1,1):
            for yy in np.linspace(x+8.,y-8.,5):
                at(cx+k*w*.77,yy)
                at(cx+k*w*.49,yy+2.)
        for xx in (cx-13,cx,cx+13):at(xx,x+8.)
    elif kind=='twin':
        polygon([(l,x),(r,x),(r,y),(l,y)])
        for k in (-1,1):
            a=cx+k*w*.48
            circle(a,cy,w*.22)
            ring(a,cy,w*.34,int(rng.integers(6,11)),.21+k*.28)
        line(l,x+8.,r,x+8.)
    elif kind=='arc':
        rad=min(h+12.,w)
        circle(cx,cy,rad)
        circle(cx,cy,rad*.33)
        ring(cx,cy,rad*.78,12,.2,math.pi*1.52)
        for p in (-.28,.12,.52):
            at(cx+p*rad,cy-rad*.57)
        line(cx,cy+.33*rad,cx,y+8.)
    else:raise ValueError(kind)
    for x0,y0,r0 in points:
        if rng.random()<.15:continue
        n=int(rng.integers(4,13))
        rows=['M'+'0'*n] if rng.random()<.53 else ['M'+'0'*n,'Ø'+'0'*(n-1)]
        plans.append([dict(view='F',rows=rows,center=(x0,y0),value=2*r0)])
    for j in range(int(rng.integers(0,15))):
        x0=rng.uniform(l-28,r+28)
        y0=rng.uniform(x-25,y+25)
        kept.append((x0-7,y0-3,x0+7,y0+3))
    return plans,{'F':dict(scale=1.,outline=(l-3,x-3,r+3,y+3))},{'F':geo},CLIP,kept


def one(i):
    split,k,n,seed=i
    rng=np.random.default_rng(seed)
    data=exercise(rng,k)
    row={}
    t=time.perf_counter()
    bank=rank.options(*data)
    row['ms']=1000*(time.perf_counter()-t)
    if split=='train':
        log=[]
        rank.solve(bank,'oracle',collect=log)
        if not log:return None
        return np.vstack([f for f,_ in log]),np.concatenate([y for _,y in log])
    results={}
    for mode in ('local','fixed','learned','oracle','refined','both'):
        t=time.perf_counter()
        chosen=(rank.place(bank,assist=mode=='both') if mode in ('refined','both') else rank.solve(bank,mode))
        elapsed=(time.perf_counter()-t)*1000.
        results[mode]=evaluate(bank,chosen,elapsed)
    return k,row['ms'],len(bank),results


def evaluate(bank,chosen,elapsed):
    cost=0.
    length=0.
    crosses=0
    for k,a in chosen.items():
        cost+=a[10]
        length+=math.hypot(a[8]-a[6],a[9]-a[7])
    if chosen:
        z=np.stack(list(chosen.values()))
        assert not np.triu(rank.conflict(z[:,None,:],z[None,:,:]),k=1).any()
        crosses=int(np.triu(rank.crossing(z[:,None,:],z[None,:,:]),k=1).sum())
    cost+=3.2*crosses
    missed=len(bank)-len(chosen)
    return np.array((missed,crosses,length,cost+rank.MAX_LOSS*missed,elapsed))

def train(x,y):
    rng=np.random.default_rng(75237)
    n=x.shape[1]
    hidden=32
    params=[rng.normal(0.,.34,(n,hidden)),np.zeros(hidden),rng.normal(0.,.16,hidden),np.array(1.)]
    m=[np.zeros_like(p) for p in params]
    v=[np.zeros_like(p) for p in params]
    tick=0
    for epoch in range(28):
        order=rng.permutation(len(y))
        lr=.008*(.22 if epoch>=22 else 1.)
        for j in range(0,len(y),768):
            idx=order[j:j+768]
            u,target=x[idx],y[idx]
            w,b,z,c=params
            h=np.maximum(u@w+b,0.)
            err=h@z+c-target
            dp=np.clip(err,-9.,9.)/len(idx)
            dh=dp[:,None]*z*(h>0.)
            grad=[u.T@dh,dh.sum(axis=0),h.T@dp,dp.sum()]
            tick+=1
            for t,(p,g) in enumerate(zip(params,grad)):
                m[t]=.9*m[t]+.1*g
                v[t]=.999*v[t]+.001*g*g
                p-=lr*math.sqrt(1-.999**tick)/(1-.9**tick)*m[t]/(np.sqrt(v[t])+1.e-8)
    return params


def export(path,params,count):
    import pprint
    source='"""Synthetic placement model. Regenerate with tools/learn_leaders.py train.\n'
    source+=f'Training split only, {count} conflict examples. No part or product data.\n"""\n'
    for key,p in zip(('W1','B1','W2','B2'),params):
        values=p.round(7).tolist()
        source+='\n'+key+' = '+pprint.pformat(values,width=110,compact=True)+'\n'
    path.write_text(source,encoding='utf-8',newline='\n')


def main():
    from concurrent.futures import ProcessPoolExecutor
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('split',choices=['train','dev','test'])
    cli.add_argument('--output',type=Path,default=ENGINE/'leader_weights.py')
    cli.add_argument('--per-kind',type=int)
    cli.add_argument('--workers',type=int,default=min(os.cpu_count() or 1,6))
    args=cli.parse_args()
    split=args.split
    kinds,default,seed={'train':(TRAIN,500,35721),'dev':(DEV,120,84617),
                        'test':(TEST,240,970234)}[split]
    n=args.per_kind or default
    jobs=[(split,k,i,[seed,t,i]) for t,k in enumerate(kinds) for i in range(n)]
    start=time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        result=list(pool.map(one,jobs,chunksize=8))
    if split=='train':
        x=np.vstack([v[0] for v in result if v])
        y=np.concatenate([v[1] for v in result if v])
        print('training',len(jobs),'scenes',len(y),'opportunity costs',flush=True)
        params=train(x,y)
        export(args.output,params,len(y))
    else:
        for k in [*kinds,'all']:
            rows=[r for r in result if r[0]==k or k=='all']
            print(k,len(rows),'layouts',sum(r[2] for r in rows),'callouts')
            for mode in rows[0][-1]:
                a=np.stack([r[-1][mode] for r in rows])
                print(mode,'miss, cross, length mm, cost',np.round(a.sum(axis=0)[:4],1).tolist(),
                      'avg ms',round(a[:,-1].mean()+np.mean([r[1] for r in rows]),2))
    print('runtime s',round(time.perf_counter()-start,2))


if __name__=='__main__':main()
