"""SOLIDWORKS 原生显示的字形和引线复核。矩形只作初筛，连续笔画才算接触。"""
from __future__ import annotations
from dataclasses import dataclass
from math import sin,cos,ceil,dist
from collections import defaultdict
from pathlib import Path
import re
import cv2
import numpy as np
from annotation_ink import NativeSheet

def table_digits(sheet,text):
    """The table uses a proportional font. Check separate strokes at the real cell baseline."""
    word=text[0].split('完全贯穿')[0].split('贯穿')[0].rstrip()
    if '<' in word or not re.search('[0-9A-Z+]',word):return []
    if not re.fullmatch(r'[0-9A-Z+ .-]+',word):return []
    h=text[4]
    shapes=sheet.components(text,pad=max(2.1,len(word)*h*.23))
    opts=[]
    for box,pts in shapes:
        l,b,r,t=[v/h for v in box];w,hh=r-l,t-b
        if l<-.075 or b<.14 or t>1.45:continue
        if .055<=w<=.28 and .04<=hh<=.26 and b<.54:typ='.'
        elif .12<=w<=1.18 and .72<=hh<=1.16 and t>1.:typ='main'
        elif .36<=w<=.89 and .33<=hh<=.87:typ='+'
        elif .16<=w<=.59 and .015<=hh<=.18 and b>=.47:typ='-'
        else:continue
        opts.append((l,r,typ))
    opts.sort()
    pos=0.;out=[];seen=set()
    for j,ch in enumerate(word):
        scale={' ':.345,'M':1.13,'1':.74,'X':.84,'Y':.84,'A':.93,'D':.99,
               'B':.88,'C':.92,'E':.79,'F':.69,'G':.99,'H':.92,
               '-':.47,'.':.346,'+':.8}.get(ch,.74)
        typ=ch if ch in '.+-' else 'main'
        if ch!=' ':
            scores=[(abs((l+r)/2-(pos+scale*.5)),k) for k,(l,r,tp)in enumerate(opts) if typ==tp and k not in seen]
            if scores and min(scores)[0]<.43:
                cost,k=min(scores);seen.add(k)
                out.append((j,ch,'isolated'))
            else:out.append((j,ch,'contact_or_uncertain'))
        pos+=scale
    return out

def review(sheet,display,table=()):
    """Read actual view display data. This includes section end letters missing from the note collection."""
    rows={k:[{'t':4,'n':str(j),'text':[t]}for j,t in enumerate(arr)]for k,arr in display.items()}
    res=sheet.check(rows)
    res['in_views']=res['count']
    res['in_table']=0
    for n,t in enumerate(table):
        matches=table_digits(sheet,t)
        res['in_table']+=len(matches)
        errors=[i for i,c,s in matches if s!='isolated']
        if errors:res['inspect'].append(['table',str(n),14,t[0],errors])
    res['count']+=res['in_table']
    return res

@dataclass(frozen=True)
class Ink:
    """Coordinates of ink pixel centres in paper mm and per-pixel support radius."""
    xy: np.ndarray
    radius: float
    def bounds(self,gap=0.):
        p=self.radius+gap
        return (*tuple(self.xy.min(axis=0)-p),*tuple(self.xy.max(axis=0)+p))
    def moved(self,dx,dy):
        return Ink(self.xy+[dx,dy],self.radius)
    def turned(self,x,y,a):
        c,s=cos(a),sin(a)
        return Ink(self.xy@np.array([[c,s],[-s,c]])+[x,y],self.radius)
    def contact_line(self,line,thickness=.18,pad=.0):
        a=np.asarray(line[:2]);v=np.asarray(line[2:4])-a
        w=self.xy-a
        t=np.clip((w@v)/max(float(v@v),1e-16),0,1)
        return bool(np.min(np.sum((w-t[:,None]*v)**2,axis=1))<=(self.radius+.5*thickness+pad)**2)
    def contact(self,other,pad=.0):
        l,b,r,t=self.bounds(pad)
        L,B,R,T=other.bounds()
        if min(r,R)<max(l,L)or min(t,T)<max(b,B):return False
        d=(self.radius+other.radius+pad)**2
        pts=other.xy
        for k in range(0,len(pts),96):
            delta=self.xy[:,None,:]-pts[None,k:k+96,:]
            if np.min(np.sum(delta*delta,axis=2))<=d:return True
        return False

def extract(sheet,text,*,all_foreground=False):
    """Use a verified native text run. Never learn the shape of a stroke fused to a neighbour."""
    val,x,y,z,h,a=text
    if not all_foreground:
        if not re.fullmatch('[0-9A-Z.]+',val):return None
        ok=sheet.examine(text)
        if not ok or any(stat!='isolated' for _,_,stat in ok):return None
    blocks=[]
    for box,p in sheet.components(text,pad=1.2):
        l,b,r,t=box
        if l<-.06*h or r>(.582*len(val)+.095)*h or b<-.025*h or t>1.24*h:continue
        if not all_foreground and not(.56*h<t-b<.96*h or .04*h<t-b<.26*h):continue
        blocks.append(p)
    if not blocks or (not all_foreground and len(blocks)!=len(val)):return None
    return Ink(np.vstack(blocks),.70711/min(sheet.proj[:2]))

def station(ink,axis,segments,others=(),*,interval=(-5.,5.),pitch=.1,margin=.08):
    """Closest clear candidate along the real host line, keeping link, angle, display size and height unchanged."""
    l,r=interval
    if pitch<=0 or l>r:raise ValueError('移动范围错误')
    a=np.asarray(axis,dtype=float)
    if np.linalg.norm(a)<1e-9:raise ValueError('无位移方向')
    a/=np.linalg.norm(a)
    shifts=sorted(set([float(l),float(r)]+[i*pitch for i in range(ceil(l/pitch),int(np.floor(r/pitch))+1)]),key=lambda x:(abs(x),x))
    for gap in [margin,0.]:
        for delta in shifts:
            mask=ink.moved(*(a*delta))
            if any(mask.contact_line(line[:4],line[4]if len(line)>4 else .18,gap)for line in segments):continue
            if any(mask.contact(other,gap)for other in others):continue
            return round(delta,5)
    return None
