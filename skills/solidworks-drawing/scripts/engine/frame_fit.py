"""Fit the native roughness sequence inside the existing title block, separately from projection outlines."""
from math import dist
from fixture_sheet import require
def slots(center,width,values,*,height=3.5):
    """Use the full width between the parentheses, including the projecting right-hand stroke."""
    factor=height/3.5
    n=len(values)
    require(n>=1 and width>0,'空标记或范围不明')
    pitch=max(8.3*factor, max((len(str(q))*.582*height+1.95*factor for q in values)))
    envelope=pitch*(n-1)+(3.05+5.93)*factor
    require(envelope+.75<=width,'现有栏宽不足以放下全部粗糙度值')
    return [center-.3*factor+(j-(n-1)/2)*pitch for j in range(n)]

def sheet_marks(m,center,y,vector,ddtext):
    found=[]
    for a in m.GetFirstView.GetAnnotations or ():
        if a.GetType!=7:continue
        pt=vector(a.GetPosition)[:2]
        if abs(pt[0]-center)>14.5 or abs(pt[1]-y)>.08:continue
        text=[str(s).strip()for s in ddtext(a) if str(s).strip()]
        require(len(text)==1,'粗糙度标注读数异常')
        found.append((pt,a,text[0]))
    return sorted(found,key=lambda g:g[0][0])

def spread(m,center,y,values,vector,ddtext,move,*,width=30.):
    found=sheet_marks(m,center,y,vector,ddtext)
    require([e[2]for e in found]==[str(t)for t in values], '原生标记位置不匹配 '+str([(p,t)for p,a,t in found]))
    x=slots(center,width,values)
    diff=0
    for (pos,an,val),want in zip(found,x):
        if abs(pos[0]-want)>.002:
            move(an,want,y)
            require(dist(vector(an.GetPosition)[:2],[want,y])<.005,'原生符号拒绝移动')
            diff+=1
    return diff

def verify(m,center,y,values,vector,ddtext,width=30.):
    found=sheet_marks(m,center,y,vector,ddtext)
    xs=slots(center,width,values)
    require(len(found)==len(xs),'粗糙度数量不符')
    for (pt,an,txt),x,val in zip(found,xs,values):
        require(txt==str(val)and abs(pt[0]-x)<.005,'重建后标记有变化')
    return [[pt,txt]for pt,an,txt in found]

def visible_digits(sheet,rect,expected):
    """At normal sheet scale, each digit and decimal point must occupy a separate component."""
    import numpy as np
    import cv2
    x,y,r,t=rect
    sx,sy,ox,oy=sheet.proj
    patch=sheet.image[round(oy-t*sy):round(oy-y*sy),round(ox+x*sx):round(ox+r*sx)]
    vals=[str(a)for a in expected]
    stats={}
    for threshold in (165,195):
        _,_,a,c=cv2.connectedComponentsWithStats((patch<threshold).astype(np.uint8),connectivity=8)
        digits=dots=symbols=0
        for l,b,w,h,count in a[1:]:
            if count<3:continue
            width,height=w/sx,h/sy
            if .89<=width<=1.98 and 2.36<=height<3.35:digits+=1
            if .24<=width<=.79 and .24<=height<.79:dots+=1
            if 8.25<height<10.7 and 7.5<width<10.6:symbols+=1
        stats[threshold]=[digits,dots,symbols]
        require(digits==sum(q.isdigit()for q in ''.join(vals))and dots==''.join(vals).count('.') and symbols==len(vals),'标题栏标记与数字接触 '+str(stats))
    return stats
