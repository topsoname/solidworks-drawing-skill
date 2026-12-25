"""Local projection inside a removed cross section of one solid.

GB/T 4458.6-2002, 7.5 and 7.6 apply to the opening involved. They
do not turn a nearby milled flat into the full uncut round stock.
Only axis-aligned ports or separations with proved parallel cheeks are
handled here. The added curves come from the actual retained half.
"""
from math import dist
from section_planes import Unclear,_objects
from section_linework import _clip,_rims,_unique,_minus,_visible,_E
from projection_saddles import merge,clip


def _limits(edges,i):
    from study_views import _extent
    values=[p[i] for e in edges for p in _extent(e)]
    return min(values),max(values)


def _windows(holes):
    for row in holes:
        a,b=row['span']
        i=0 if abs(a[0]-b[0])>abs(a[1]-b[1]) else 1
        if abs(a[1-i]-b[1-i])>_E or dist(a,b)<_E:
            raise Unclear('斜孔或过短孔段的投影范围需单独复核')
        r=row['radius']
        lo,hi=sorted((a[i],b[i]))
        center=a[1-i]
        frame=dict(mode='axial_opening',bands=[(1-i,center-r,center+r),(i,lo,hi)])
        if 'radii' in row:
            from section_cone import limits
            frame.update(mode='tapered_opening',generators=list(
                limits(i,center,a[i],b[i],row['radii'])))
        yield frame


def _sides(rims,i,z):
    for e in rims:
        if 'a' not in e:continue
        p,q=e['a'],e['b']
        if max(abs(v[i]-z)for v in (p,q))<_E:
            yield sorted((p[1-i],q[1-i]))


def _gaps(regions,windows):
    # For a noncircular opening the cut itself must become disconnected.
    # A pair of grooves on a continuous web does not satisfy that test.
    if len(regions)<2:return
    rims=[list(_rims([r]))for r in regions]
    split=0
    for i in (0,1):
        extents=sorted((*_limits(p,i),j)for j,p in enumerate(rims))
        _,end,k=extents[0]
        for x,y,j in extents[1:]:
            if x>end+_E:
                # An axial bore can also separate the section. Its actual
                # axial interval controls which side of a slot is visible.
                if any(d==i and lo<=end+_E and x<=hi+_E
                       for record in windows for d,lo,hi in [record['bands'][0]]):
                    split+=1
                elif any(min(b,d)-max(a,c)>_E for a,b in _sides(rims[k],i,end)
                         for c,d in _sides(rims[j],i,x)):
                    yield dict(mode='split_opening',bands=[(i,end,x)])
                    split+=1
                else:raise Unclear('断面分离但缺少能指认同一个开口的对向壁')
            if y>end:end,k=y,j
    if not windows and split<len(regions)-1:
        raise Unclear('分离区域互相遮叠，须核实非圆孔的实际边界')
    if not split:raise Unclear('多片断面的分界未能按轴线或对向壁定位')


def _inside(rows,record,cut):
    for band in record['bands']:
        rows=[v for t in rows for v in cut(t,band)]
    if 'generators' in record:
        from section_cone import clip as halfplane
        for plane in record['generators']:
            rows=[v for t in rows for v in halfplane(t,plane,_E)]
    return rows


def project(solid,view,zones,bounds,row,holes,rims):
    from OCP.TopAbs import TopAbs_SOLID
    if len(list(_objects(solid,TopAbs_SOLID)))!=1:
        raise Unclear('移出断面须确认单个实体，不能将零件间隙当作孔')
    if row.get('coincident_faces'):raise Unclear('移出断面与既有平面重合，需先辨明剖切范围')
    windows=list(_windows(holes))
    splits=list(_gaps(row['regions'],windows))
    records=windows+splits
    row['local_projection']=records
    if not records:return rims,[],0,[]
    ink,n,branches,_=_visible(solid,view,zones,bounds)
    extras=_minus(ink,rims,_E)
    beyond=[]
    visible=[]
    for region in records:
        portion=_inside(extras,region,_clip)
        arcs=_inside(branches,region,lambda r,band:clip(r,band,_E))
        if not (portion or arcs) and region['mode']=='split_opening':
            raise Unclear('分离断面后未找到实际可见轮廓，复核观察方向与开口')
        beyond.extend(_minus(portion,beyond,_E))
        visible.extend(arcs)
    return _unique(rims+beyond),beyond,n,list(merge(visible))
