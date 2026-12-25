"""Improve nearby, unrelated dimension readings, without reflowing a dimension chain.
Paper mm. A close pair is an opportunity, never a failure or a reason to drop a size.
"""
import math, re
from pathlib import Path


def _ink(page,t):
    from native_readability import extract
    if not re.fullmatch(r'[0-9A-Z.\-]+', t[0]):
        return None
    seen=page.examine(t)
    if not seen or any(q[-1]!='isolated' for q in seen):return None
    item=extract(page,t,all_foreground='-' in t[0])
    if item is not None:return item.turned(t[1],t[2],t[5])


def _open(page,old,base,vec,shift,margin):
    """A candidate must fit in the actual paper. Only the old lettering and its tail move."""
    import cv2
    import numpy as np
    sx,sy,x0,y0=page.proj
    def pix(points):
        return np.rint(np.asarray(points)*[sx,-sy]+[x0,y0]).astype('int32')
    a,b,c,d=base[:4]
    edge=pix([[a,b],[c,d]])
    original=pix(old.xy)
    raster=pix(old.xy+shift)
    trail=pix(np.asarray([[a,b],[c,d]])+shift)
    turn=pix([[a,b],[a+shift[0],b+shift[1]]])
    occupied=np.vstack([raster,trail,turn,edge,original])
    pad=math.ceil(max(sx,sy)*margin)+4
    l,u=occupied.min(axis=0)-pad
    r,v=occupied.max(axis=0)+pad+1
    if l<0 or u<0 or r>page.image.shape[1] or v>page.image.shape[0]:return False
    src=(page.image[u:v,l:r]<page.threshold).astype('uint8')
    src[original[:,1]-u,original[:,0]-l]=0
    cv2.line(src,tuple(edge[0]-[l,u]),tuple(edge[1]-[l,u]),0,max(2,round(sx*.28)))
    cv2.line(src,tuple(edge[0]-[l,u]),tuple(pix([[a-vec[0]*.9,b-vec[1]*.9]])[0]-[l,u]),0,max(2,round(sx*.28)))
    dst=np.zeros_like(src)
    dst[raster[:,1]-u,raster[:,0]-l]=1
    for xy in (trail,turn):
        cv2.line(dst,tuple(xy[0]-[l,u]),tuple(xy[1]-[l,u]),1,max(1,round(sx*.19)))
    return float(cv2.distanceTransform(1-src,cv2.DIST_L2,5)[dst>0].min())>margin*max(sx,sy)


def candidates(page,plan):
    """Only isolated one-line leaders in verified native data. Keep both endpoints of every chain.
    Extend along the original ray, never change its arrow, reference, text or angle.
    """
    from math import dist
    result=[]
    for k,group in plan['rows'].items():
        owners={e['n']:e for e in plan['done'] if e['k']==k}
        axes=[]
        for r in group:
            if owners.get(r['n'],{}).get('kind') not in ('h','v'):continue
            for t in r.get('text',()):
                mask=_ink(page,t)
                if mask is not None:axes.append((r['n'],t,mask))
        for r in group:
            name=r['n'];e=owners.get(name,{})
            if e.get('kind') not in ('c','r','d','hole') or len(r.get('text',()))!=1:continue
            lines=r.get('line',())
            idx=int(e['kind']=='c')
            if len(lines)!=idx+2:continue
            t=r['text'][0];h=t[4]
            ink=_ink(page,t)
            if ink is None:continue
            hit=[(n,z[0])for n,z,b in axes if abs(math.sin(z[5]-t[5]))>.95
                   and ink.contact(b,pad=min(z[4],h)*.26)]
            if not hit:continue
            x,y,p,q=lines[idx][:4];base=lines[idx+1][:4]
            if dist((p,q),base[:2])>.03 and dist((p,q),base[2:])<.03:
                base=base[2:]+base[:2]
            length=dist((x,y),(p,q))
            if length<.01 or dist((p,q),base[:2])>.03:continue
            unit=((p-x)/length,(q-y)/length)
            for i in range(1,int(9*h)+1):
                dx,dy=[round(i*.25*a,4) for a in unit]
                if any(ink.moved(dx,dy).contact(m,pad=.68*min(z[4],h))for _,z,m in axes):continue
                if not _open(page,ink,base,unit,(dx,dy),.28):continue
                orig=r['p'][:2]
                result.append(dict(view=k,name=name,text=t[0],neighbor=hit,from_xy=orig,
                    move=[round(orig[0]+dx,4),round(orig[1]+dy,4)],anchor=[x,y],unit=unit))
                break
    return result


def advise(path):
    import factory_loop as loop
    path=Path(path).resolve()
    job=loop.read(path)
    if not all(job.get(p)for p in ('plan','image','frame')):return []
    from native_readability import NativeSheet
    page=NativeSheet(path.parent/job['image'],job['frame'])
    return candidates(page,loop.read(path.parent/job['plan']))

def adjust(doc,views,points,call,rebuild,read_geometry,expect=None):
    """Call only on a registered working copy. Caller discards the copy on any failed readback."""
    from turret_moves import drag
    from fixture_sheet import require
    if not points:return []
    refs={}
    for item in points:
        k,n=item['view'],item['name']
        note,=[z for z in views[k].GetAnnotations if z.GetName==n and z.GetType==4]
        require(not note.IsDangling and math.dist(item['from_xy'],[x*1000 for x in note.GetPosition[:2]])<.02,
                '标注已变动，须按当前状态重新采集')
        if expect is not None:require(expect[k][n]==note,'原生尺寸已被替换')
        refs.setdefault(k,{})[n]=note
    moves=[dict(view=item['view'],name=item['name'],xy=item['move']) for item in points]
    pin=drag(doc,views,moves,call,expected=refs)
    rebuild(doc)
    for item in points:
        k,n=item['view'],item['name']
        note=refs[k][n]
        row=read_geometry(k,note)
        require(not row['ref'] and not row.get('over') and math.dist(row['p'][:2],item['move'])<.04,
                '排版后关联或位置变化')
        require(len(row['text'])==1 and item['text']==row['text'][0][0],'读数改变')
        line=row['line'][-2]
        a,b=line[:2];c,d=line[2:4]
        size=math.hypot(c-a,d-b)
        require(size>0 and math.dist([a,b],item['anchor'])<.03 and
                math.dist([(c-a)/size,(d-b)/size],item['unit'])<.002,'原引线方向或落点已变动')
    return pin
