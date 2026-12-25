from pathlib import Path
import re,json,math,os
from collections import defaultdict
from math import sin,cos,dist
from functools import lru_cache
import numpy as np
import cv2

class NativeSheet:
    """Calibrate using the native frame, then find foreground components. Rows are SW sheet mm."""
    def __init__(self,picture,frame,threshold=174):
        self.image=cv2.imdecode(np.fromfile(str(picture),dtype=np.uint8),cv2.IMREAD_GRAYSCALE)
        if self.image is None:raise ValueError('无法读取原生显示')
        h,w=self.image.shape
        pixels=self.image<threshold
        ys=np.where(pixels.sum(1)>.51*w)[0]
        xs=np.where(pixels.sum(0)>.62*h)[0]
        if not len(xs) or not len(ys):raise ValueError('未找到图框')
        a,b,c,d=frame
        l,r=xs[xs<xs[0]+6].mean(),xs[xs>xs[-1]-6].mean()
        top,base=ys[ys<ys[0]+6].mean(),ys[ys>ys[-1]-6].mean()
        sx,sy=(r-l)/(c-a),(base-top)/(d-b)
        if abs(sx-sy)>.006*sx or sx<7:raise ValueError('原生显示比例或清晰度不足')
        self.proj=sx,sy,l-a*sx,base+b*sy
        self.threshold=threshold
    def tile(self,text,pad=1.1):
        # Nearest-neighbour warp is for inspection only. Connectivity is measured in the original pixels.
        val,x,y,z,h,a=text
        width=sum(.582 if ord(c)<128 or c in '×°·.±' else 1.164 for c in val)*h
        sx,sy,ox,oy=self.proj
        s=sin(a);c=cos(a)
        origin=np.array([x*sx+ox,oy-y*sy])
        vectors=np.array([[sx*c,-sx*s],[-sy*s,-sy*c]])
        edge=np.array([[-pad,-pad],[-pad,h+pad],[width+pad,h+pad],[width+pad,-pad]])
        limits=edge@vectors.T+origin
        x1,y1=np.floor(limits.min(axis=0)).astype(int)
        x2,y2=np.ceil(limits.max(axis=0)).astype(int)
        if min(x1,y1)<0 or x2>self.image.shape[1]or y2>self.image.shape[0]:raise ValueError('文字超出显示')
        mask=(self.image[y1:y2,x1:x2]<self.threshold).astype(np.uint8)
        return mask,origin-[x1,y1],vectors
    def components(self,text,pad=1.1):
        m,origin,vectors=self.tile(text,pad)
        n,labels,stats,_=cv2.connectedComponentsWithStats(m,connectivity=8)
        inv=np.linalg.inv(vectors)
        out=[]
        for j,(ll,top,w,h,area)in enumerate(stats[1:],1):
            if area<2:continue
            yy,xx=np.where(labels[top:top+h,ll:ll+w]==j)
            points=(np.column_stack([xx+ll,yy+top])-origin)@inv.T
            low=points.min(axis=0);hi=points.max(axis=0)
            out.append((tuple(low)+tuple(hi),points))
        return out
    def examine(self,text,kind=4):
        val,x,y,z,h,a=text
        if '<' in val or not re.search('[0-9A-Za-z]',val):return []
        shapes=self.components(text)
        used=set();items=[]
        dx=0.0
        for i,ch in enumerate(val):
            em=(.582 if ord(ch)<128 or ch in '×°·.±' else 1.164)
            if ch not in '.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                dx+=em;continue
            dot=ch=='.'
            target=(dx+(.15 if dot else em*.5),(.24 if dot else .59)+(.13 if kind==6 else 0))
            options=[]
            for j,(box,pts)in enumerate(shapes):
                if j in used:continue
                l,b,r,t=[v/h for v in box];w,hh=r-l,t-b
                delta=dist(target,((l+r)*.5,(b+t)*.5))
                if delta>.32:continue
                if dot:
                    if not (.04<w<.26 and .04<hh<.26):continue
                elif not (.17<w<.59 and .56<hh<.96):continue
                options.append((delta,j))
            if not options:
                items.append((i,ch,'contact_or_uncertain'))
            else:
                cost,j=min(options);used.add(j)
                items.append((i,ch,'isolated'))
            dx+=em
        return items
    def check(self,rows):
        checked=0;issues=[]
        for k,rr in rows.items():
            for r in rr:
                for t in r.get('text',()):
                    work=self.examine(t,r['t'])
                    checked+=len(work)
                    uncertain=[a[0] for a in work if a[2]!='isolated']
                    if uncertain:issues.append([k,r['n'],r['t'],t[0],uncertain])
        return dict(count=checked,inspect=issues)
