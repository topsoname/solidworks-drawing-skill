"""Map displayed SW text baselines to a native drawing capture at its original resolution."""
from math import cos, sin, isfinite
from annotation_ink import components, native_run
from process_chain import require
from process_sheet_space import _frame, _pixels


def _mm(value):
    return type(value) in (int,float) and isfinite(value)


def _advances(text,ht):
    """Metrics measured on the supported 3.5 and 3 mm FangSong document styles."""
    if text=='<MOD-DIAM>' and ht==3.5:
        return ['Φ'],[3.869931]
    require(text and all(ch in '0123456789.-ABCDEFGHIJKLMNOPQRSTUVWXYZ' or
                         (ch in '×贯穿通孔' and ht==3.5) for ch in text),
            '有尚未校准的复合符号或文字')
    advance=ht*(.58194 if ht==3.5 else .55149)
    return list(text),[advance*(2 if ch in '×贯穿通孔' else 1) for ch in text]


def _missing(pixels,size,edges):
    """Locate a missing or joined glyph. A through-line in white space is harmless."""
    count=[0]*(len(edges)-1)
    w,h=size
    for region in components(pixels):
        x,y=zip(*region)
        if len(x)<2 or min(x)*min(y)==0 or max(x)==w-1 or max(y)==h-1:
            continue
        c=sum(x)/len(x)
        for i,(a,b) in enumerate(zip(edges,edges[1:])):
            if a<=c<b:
                count[i]+=1
    return [i for i,n in enumerate(count) if n!=1]


def _separate(points,size,edges,letters,em):
    """An isolated dash inside a blank must not be mistaken for a dot or a digit."""
    w,h=size
    used=[]
    regions={}
    for region in components(points):
        xx,yy=zip(*region)
        box=left,top,right,bottom=min(xx),min(yy),max(xx),max(yy)
        if left==0 or top==0 or right==w-1 or bottom==h-1:
            used.extend(region)
            continue
        mid=sum(xx)/len(xx)
        slot=next((i for i,(a,b) in enumerate(zip(edges,edges[1:])) if a<=mid<b),None)
        if slot is None:
            continue
        width=right-left+1
        height=bottom-top+1
        if letters[slot]=='.':
            match=(max(width,height)<=max(3,.22*em) and 2*min(width,height)>=max(width,height)
                   and .52*h<bottom<.85*h)
        elif letters[slot]=='-':
            match=height<=max(3,.18*em) and width>.28*em and .24*h<top<.58*h
        else:
            match=height>.50*em and width>.17*em
        if match:
            regions[box]=region
            used.extend(region)
    return used,regions


def _ideographs(points,size,edges,letters,em):
    """Keep detached lower strokes of the calibrated through-hole legends.

    A single tick in the surrounding white space is not a letter. Conversely a
    joined stroke that reaches a crop edge belongs to the crossing line, so
    the character must then fail its independent component and extent checks.
    """
    wanted = {i:[] for i,c in enumerate(letters) if c in '贯穿通孔'}
    if not wanted:
        return points,{},[]
    w,h = size
    ordinary = []
    for region in components(points):
        xx,yy = zip(*region)
        if min(xx)==0 or min(yy)==0 or max(xx)==w-1 or max(yy)==h-1:
            ordinary.extend(region)
            continue
        middle = sum(xx)/len(xx)
        index = next((i for i in wanted if edges[i]<=middle<edges[i+1]),None)
        if index is None:
            ordinary.extend(region)
        elif len(region)>1:
            wanted[index].append(region)
    parts,bad = {},[]
    for i,pieces in wanted.items():
        ch = letters[i]
        mark = {p for group in pieces for p in group}
        count = {'贯':3,'穿':1,'通':3,'孔':2}[ch]
        if not mark or len(pieces)!=count:
            bad.append(i)
            continue
        xx,yy = zip(*mark)
        box = (min(xx),min(yy),max(xx),max(yy))
        a,b = edges[i:i+2]
        if not (a-1<=box[0] and box[2]<=b+1 and .63*em<box[2]-box[0]<1.17*em
                and .79*em<box[3]-box[1]<1.19*em):
            bad.append(i)
            continue
        if ch=='贯':
            # The left and right feet lie below the central component.
            tops = [p for p in pieces if min(y for x,y in p)<.28*em]
            feet = sorted((min(x for x,y in p),max(y for x,y in p)) for p in pieces if p not in tops)
            if (len(tops)!=1 or len(feet)!=2 or not feet[0][0]<(a+b)/2<=feet[1][0]+.13*em or
                    any(y<.68*h for x,y in feet)):
                bad.append(i)
                continue
        parts[i] = (box,mark)
    return ordinary,parts,bad


class NativeInk:
    def __init__(self,path,frame,sheet_mm):
        left,bottom,right,top=frame
        w,h=sheet_mm
        require(all(_mm(q) for q in (*frame,w,h)) and
                0<=left<right<=w+.001 and 0<=bottom<top<=h+.001,'须采用本图纸格式的实测图框')
        self.pixels=_pixels(path,176)
        a,b,c,d=_frame(self.pixels)
        self.s=(b-a)/(right-left)
        require(self.s>=6 and abs(d-c-self.s*(top-bottom))<2.,
                '图框比例有误或原生图像分辨率不足以分辨小数点')
        self.x=a-self.s*left
        self.y=d+self.s*bottom
        self.used={}
        self.peers={}
        self.runs=[]
        self.issues=[]

    def scan(self,source,display):
        import numpy as np
        text,ht,pt,angle=display
        require(_mm(ht) and ht in (3.,3.5) and _mm(angle) and len(pt)==2 and
                all(_mm(x) for x in pt),'文字基线、角度或字高无效')
        u,v=round(cos(angle)),round(sin(angle))
        require(abs(cos(angle)-u)+abs(sin(angle)-v)<.0001,'倾斜字需在原生视图中核对')
        letters,widths=_advances(text,ht)
        pad=.45
        edges=[float(x)for x in np.cumsum([pad]+widths)*self.s]
        w,h=round(edges[-1]+self.s*pad),round((ht+1.72)*self.s)
        require(w<=max(self.pixels.shape)+2*h,'标注显示宽度超出图纸')
        x0=round(self.x+(pt[0]-u*pad-v*(ht+.72))*self.s)
        y0=round(self.y-(pt[1]-v*pad+u*(ht+.72))*self.s)
        y,x=np.ogrid[:h,:w]
        tx=x0+u*x+v*y
        ty=y0-v*x+u*y
        require(tx.min()>=0 and ty.min()>=0 and tx.max()<self.pixels.shape[1]
                and ty.max()<self.pixels.shape[0],'标注在原生图像中不完整')
        sy,sx=np.where(self.pixels[ty,tx])
        points=list(zip(sx.tolist(),sy.tolist()))
        out=dict(source,text=text,point_mm=pt,angle=angle,height_mm=ht,
                 crop_px=[int(tx.min()),int(ty.min()),int(tx.max()),int(ty.max())],
                 glyphs=[])
        self.runs.append(out)
        points,parts,missed=_ideographs(points,(w,h),edges,letters,ht*self.s)
        if missed:
            self.issues.append(dict(out,reason='贯穿说明笔画有缺失、相连或越界',kind='joined_or_missing',
                affected=[dict(index=i+1,char=letters[i])for i in missed]))
            return
        points,regions=_separate(points,(w,h),edges,letters,ht*self.s)
        try:
            ranges=[(a,b) for i,(a,b) in enumerate(zip(edges,edges[1:])) if i not in parts]
            result=native_run(points,(w,h),ranges)
            for i,(box,mask) in parts.items():
                result['ink'].insert(i,list(box))
                regions[box]=mask
        except ValueError as e:
            missing=[i for i in _missing(points,(w,h),edges) if i not in parts]
            self.issues.append(dict(out,reason=str(e),kind='joined_or_missing',
                affected=[dict(index=i+1,char=letters[i])for i in missing]))
            return
        for i,(ch,box) in enumerate(zip(letters,result['ink'],strict=True)):
            mark=frozenset((x0+u*x+v*y,y0-v*x+u*y) for x,y in regions[tuple(box)])
            xx,yy=zip(*mark)
            glyph=dict(index=i+1,char=ch,box_px=[min(xx),min(yy),max(xx),max(yy)])
            out['glyphs'].append(glyph)
            upright=frozenset((x-box[0],y-box[1]) for x,y in regions[tuple(box)])
            ref=dict(source,text=text,**glyph)
            self.peers.setdefault((ht,ch),[]).append((ref,upright))
            if mark in self.used:
                self.issues.append(dict(source,kind='shared_ink',text=text,**glyph,
                         other=self.used[mark],reason='两条标注占用了同一组字形像素'))
            self.used[mark]=dict(source,index=i+1,char=ch)
        out['border_components']=len(result['lines'])

    def compare(self):
        """Compare repeated glyphs after translation and upright rotation.

        A short stroke joined to a letter need not reach the edge of its crop.
        Subpixel shifts can add an edge pixel or move a plotted diameter stroke.
        """
        checked=0
        for (_,letter),items in self.peers.items():
            if len(items)<2:
                continue
            checked+=len(items)
            shapes=set(mask for _,mask in items)
            if len(shapes)==1:
                continue
            halo={m:{(x+i,y+j)for x,y in m for i in (-1,0,1)for j in (-1,0,1)}for m in shapes}

            def alike(a,b):
                if a==b:
                    return True
                if letter not in ('Φ','-') and len(a^b)>max(2,.02*max(len(a),len(b))):
                    return False
                return a<=halo[b] and b<=halo[a]

            support={m:sum(alike(m,q) for _,q in items) for m in shapes}
            peak=max(support.values())
            if peak==len(items):
                continue
            winners=[m for m,n in support.items() if n==peak]
            outliers=[ref for ref,m in items if not any(alike(m,q)for q in winners)]
            if not outliers or peak*2<=len(items):
                self.issues.append(dict(kind='different_strokes',char=letter,
                        locations=[ref for ref,m in items],
                        reason='同字号字形不一致，需对照原生显示'))
            else:
                self.issues.extend(dict(ref,kind='changed_stroke',peers=peak,
                        reason='与同图其他同字号字形的实际笔画不同') for ref in outliers)
        return checked
