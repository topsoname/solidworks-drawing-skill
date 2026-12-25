"""Inspect the paper area of an unannotated native SaveBMP, without redrawing it."""
from math import ceil, cos, floor, hypot, sin
from pathlib import Path
from struct import unpack_from

from process_chain import require


def _pixels(path,threshold):
    import numpy as np
    p=Path(path)
    with p.open('rb') as stream:
        head=stream.read(54)
    require(len(head)==54 and head[:2]==b'BM','需原生 BMP 画面')
    start=unpack_from('<I',head,10)[0]
    w,h,planes,bits,compression=unpack_from('<iiHHI',head,18)
    require(planes==1 and bits in (24,32) and compression==0 and start>=54 and
            0<w<=16384 and 0<abs(h)<=16384 and w*abs(h)<=52_000_000,'不支持的图面格式或图像大小')
    stride=((w*bits+31)//32)*4
    require(p.stat().st_size>=start+abs(h)*stride,'原生图像不完整')
    b=np.memmap(p,dtype=np.uint8,mode='r',offset=start,shape=(abs(h),stride))
    v=b[:,:w*(bits//8)].reshape(abs(h),w,bits//8)
    ink=(v[:,:,1]<threshold)
    return ink[::-1] if h>0 else ink


def _extent(counts):
    import numpy as np
    # Look along the outermost long runs. The usable frame may occupy only
    # half the captured client area. A long overall dimension can be inside.
    indices=np.flatnonzero(counts>=.94*counts.max())
    require(len(indices)>=2,'原生预览缺少图框')
    gaps=np.flatnonzero(np.diff(indices)>1)
    require(len(gaps)>0,'图框边界不足')
    return float(np.mean(indices[:gaps[0]+1])),float(np.mean(indices[gaps[-1]+1:]))


def _frame(ink):
    a,b=_extent(ink.sum(axis=0))
    c,d=_extent(ink.sum(axis=1))
    l,r,t,u=map(round,(a,b,c,d))
    borders=[ink[t:u+1,l],ink[t:u+1,r],ink[t,l:r+1],ink[u,l:r+1]]
    require(all(v.mean()>.97 for v in borders),'实测图框缺边或有其他图形干扰')
    return a,b,c,d


class Paper:
    """Map true millimetres to native pixels. Occupancy is measured at the source resolution."""
    def __init__(self,ink,frame,usable,annotations=()):
        import numpy as np
        h,w=ink.shape
        left,bottom,right,top=frame
        require(right>left and top>bottom and left<=usable[0]<usable[2]<=right and
                bottom<=usable[1]<usable[3]<=top,'图框与可用区域不符')
        a,b,c,d=_frame(ink)
        self.scale=(b-a)/(right-left)
        require(self.scale>=4 and abs(d-c-self.scale*(top-bottom))<2.,'图纸图框比例或分辨率不足')
        self.left=a-self.scale*left
        self.bottom=d+self.scale*bottom
        self.bounds=usable
        self.size=(w,h)
        self.mask=memoryview(np.ascontiguousarray(ink,dtype='uint8'))
        table=np.zeros((h+1,w+1),dtype=np.int32)
        np.cumsum(ink,axis=0,dtype=np.int32,out=table[1:,1:])
        np.cumsum(table[1:,1:],axis=1,dtype=np.int32,out=table[1:,1:])
        self.table=memoryview(table)
        self.marks=[]
        for row in annotations:
            dd=row['dd']
            for chars,height,(x,y),angle in dd['display']:
                advance=height*(1.1 if '<' in chars else .582*len(chars))
                u,v=cos(angle),sin(angle)
                ends=[(x+u*s-v*h,y+v*s+u*h) for s in (0.,advance) for h in (0.,height)]
                self.marks.append((min(p[0] for p in ends)-.16,min(p[1] for p in ends)-.16,
                                   max(p[0] for p in ends)+.16,max(p[1] for p in ends)+.16))
            for ar in dd['arrows']:
                a,b=[v*1000 for v in ar[:2]]
                u,v=ar[3:5]
                length,t=ar[6]*1000,ar[7]*500
                # For a native filled arrow (including a flipped one), the
                # direction is from the tip to its base. A dot has no stem.
                x,y=a+u*length,b+v*length
                if len(ar)>8 and ar[8]!=1:
                    x,y=a,b
                    u=v=1.
                self.marks.append((min(a,x)-abs(v)*t-.08,min(b,y)-abs(u)*t-.08,
                                   max(a,x)+abs(v)*t+.08,max(b,y)+abs(u)*t+.08))

    @classmethod
    def open(cls,path,frame,usable,annotations=(),*,threshold=176):
        return cls(_pixels(path,threshold),frame,usable,annotations)

    def inside(self,box,extra=0.):
        a,b,c,d=self.bounds
        return box[0]>=a+extra and box[1]>=b+extra and box[2]<=c-extra and box[3]<=d-extra

    def _window(self,box,extra=0.):
        if not self.inside(box,extra):
            return None
        s=self.scale
        x0=floor(self.left+(box[0]-extra)*s)
        x1=ceil(self.left+(box[2]+extra)*s)+1
        y0=floor(self.bottom-(box[3]+extra)*s)
        y1=ceil(self.bottom-(box[1]-extra)*s)+1
        if x0<0 or y0<0 or x1>self.size[0] or y1>self.size[1]:
            return None
        return x0,y0,x1,y1

    def count(self,box,extra=0.):
        window=self._window(box,extra)
        if window is None:
            return 10**9
        x0,y0,x1,y1=window
        t=self.table
        return t[y1,x1]+t[y0,x0]-t[y1,x0]-t[y0,x1]

    def blocking_corner(self,box,extra):
        """Origin limits to clear one real ink pixel by moving right or upward."""
        window=self._window(box,extra)
        if window is None:
            return (float('inf'),float('inf'))
        x0,y0,x1,y1=window
        t=self.table
        if t[y1,x1]+t[y0,x0]==t[y1,x0]+t[y0,x1]:
            return None
        # Rightmost occupied column, then its highest ink pixel. Both bounds
        # must come from the same pixel to avoid skipping narrow white pockets.
        left,right=x0,x1
        while right-left>1:
            m=(left+right)//2
            if t[y1,x1]+t[y0,m]>t[y1,m]+t[y0,x1]:
                left=m
            else:
                right=m
        top,bottom=y0,y1
        while bottom-top>1:
            m=(top+bottom)//2
            if t[m,left+1]+t[y0,left]>t[m,left]+t[y0,left+1]:
                bottom=m
            else:
                top=m
        x=extra+(left+1-self.left)/self.scale
        y=extra+(self.bottom+1-top)/self.scale
        # Inverse transforms can land one binary rounding step inside the pixel.
        if floor(self.left+(x-extra)*self.scale)<=left:
            x+=1.e-10
        if ceil(self.bottom-(y-extra)*self.scale)>=top:
            y+=1.e-10
        return x,y

    def travel(self,a,b,*,ignore=.55,arrow=0.):
        """Measure crossing runs, never score a white gap as a letter hit."""
        x,y=a
        u,v=b
        length=hypot(x-u,y-v)
        if length<=ignore:
            return (0,0)
        s=self.scale
        steps=ceil(length*s*1.4)
        sx,sy=(u-x)/steps,(v-y)/steps
        near=[r for r in self.marks if r[0]<=max(x,u) and r[2]>=min(x,u)
              and r[1]<=max(y,v) and r[3]>=min(y,v)]
        mask=self.mask
        count=covered=0
        last=-10
        for j in range(ceil(steps*ignore/length),steps+1):
            px,py=x+j*sx,y+j*sy
            col,row=round(self.left+s*px),round(self.bottom-s*py)
            if not (0<=col<self.size[0] and 0<=row<self.size[1]):
                return None
            if not mask[row,col]:
                continue
            if j*length/steps<arrow or any(l<=px<=r and d<=py<=t for l,d,r,t in near):
                return None
            if j>last+2:
                count+=1
            last=j
            covered+=1
        return count,covered/(s*1.4)
