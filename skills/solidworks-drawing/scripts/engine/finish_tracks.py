"""One native finish mark must visibly reach each of its separated faces."""
from sheet_layout import crosses,inside


def _range(line,n):
    return sorted((line[1-n],line[3-n]))


def _same(line,n,c):
    return len(line)==4 and max(abs(line[i]-c) for i in (n,n+2))<=.012


def reaches(mark,g,h,n):
    """Prove connectivity using the direct symbol's own display primitives.

    For a proposed placement (no read-back yet), the extension runs to the
    closest point of its actual attachment. A native snapshot has process
    fields and must supply the visible line on a separated target.
    """
    if n is None or g[1]!='l' or h[1]!='l' or mark.get('leader'):return False
    c=g[n+2]
    if not _same(h[2:6],n,c):return False
    low,high=_range(g[2:6],n)
    a,b=_range(h[2:6],n)
    pos=mark['p']
    if abs(pos[n]-c)>.012:return False
    if 'line' not in mark and 'process' not in mark:
        low=min(low,pos[1-n])
        high=max(high,pos[1-n])
    else:
        t=pos[1-n]
        segments=[_range(s,n) for s in mark.get('line',()) if _same(s,n,c)]
        for _ in range(len(segments)):
            prev=low,high
            for p,q in segments:
                if q>=low-.012 and p<=high+.012:low,high=min(low,p),max(high,q)
            if prev==(low,high):break
        if not low-.012<=t<=high+.012:return False
    return a<=high+.012 and b>=low-.012


def span(options,geo,track,k,edge,site,layout):
    """Place on a real far edge so the extension bridges all intervening gaps."""
    if 'point' in site:return
    group=track(k,edge)
    if group is None:return
    _,n,c=group
    rows=[row for row in options if track(row[2],row[3])==group]
    if not rows:return
    # Multiple equally plausible edges of one face need depth adjudication.
    if len({r[1] for r in rows})!=len(rows):return
    along=site['xy'][1-n]
    def extent(row):
        return _range(geo[k][row[3]][2:6],n)
    low=min(extent(o)[0] for o in rows)
    high=max(extent(o)[1] for o in rows)
    if low<along<high:return
    left=along<=low
    far=(max if left else min)(rows,key=lambda o:extent(o)[0 if left else 1])
    anchor=geo[k][far[3]]
    trial={'p':site['xy']}
    if not all(reaches(trial,anchor,geo[k][o[3]],n) for o in rows):return
    target=extent(far)[0 if left else 1]
    ray=(c,along,c,target) if not n else (along,c,target,c)
    names={(k,o[3]) for o in rows}
    if any(inside(ray,b) for _,b in layout.rects):return
    for key,role,line in layout.near(ray):
        if key in names:continue
        if crosses(ray,line):return
        if _same(line,n,c):
            a,b=_range(line,n)
            if min(b,max(along,target))-max(a,min(along,target))>.05:
                # A pre-existing dimension witness may be reused along this
                # same plane, never an unrelated contour or a different view.
                if role!='w' or key[0]!=k:return
    return far,ray


def receipt(k,a,root,ids,identify,geo,view):
    """Keep model endpoints and the actual reached intervals, not edge indices."""
    from turret_surfaces import _axis
    if len(ids)<=1:return
    item=dict(view=view,name=a['n'])
    if len(a.get('leader',()))>1:
        item['tips']=[p[-3:-1] for p in a['leader']]
        return item
    if type(root)!=int or root not in geo or a.get('leader'):return
    g=geo[root]
    n=_axis(g)
    if n is None:return
    segments={}
    for j,h in geo.items():
        if not reaches(a,g,h,n):continue
        f=identify(k,j)
        if f in ids:segments.setdefault(f,[]).append(h[2:6])
    if set(segments)!=set(ids):return
    item.update(axis=n,edge=g[2:6],points=g[8:10],segments=list(segments.values()))
    return item


def verify(proof,receipts):
    """Use the existing post-rebuild native proof; no extra CAD session."""
    from math import dist
    from association_guard import require
    if not receipts:return
    marks={(r['view'],r['name']):r for r in proof['records'] if r['kind']==7}
    for rec in receipts:
        name=rec['view'],rec['name']
        tip=marks.get(name)
        require(tip is not None,'共用粗糙度在原视图中缺失')
        if 'tips' in rec:
            pending=list(tip.get('tips',()))
            require(len(pending)==len(rec['tips'])==len(tip['targets']),'分叉粗糙度数量发生变化')
            for p in rec['tips']:
                near=[q for q in pending if dist(p,q)<.05]
                require(len(near)==1,'分叉粗糙度落点偏移或重合')
                pending.remove(near[0])
            continue
        targets=tip['targets']
        require(not tip.get('leaders') and len(targets)==1 and targets[0][0]=='edge',
                '共线粗糙度转成了引线或改变了关联')
        geom=targets[0][1]
        p,q=rec['points']
        require(geom[0] in ('line','curve'),'共线粗糙度的附着轮廓不符')
        a,b=geom[1:3] if geom[0]=='line' else geom[2:4]
        require(min(max(dist(a,p),dist(b,q)),max(dist(a,q),dist(b,p)))<.002,
                '共线粗糙度不再附着原端点和深度的模型边')
        snapshot=dict(p=tip['position'],line=[[*s,*t] for s,t in tip.get('lines',())])
        g=[0,'l',*rec['edge']]
        for choices in rec['segments']:
            require(any(reaches(snapshot,g,[0,'l',*h],rec['axis']) for h in choices),
                    '共用粗糙度的显示线未延伸至全部加工面')
