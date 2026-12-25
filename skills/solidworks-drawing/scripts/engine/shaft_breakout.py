"""Native broken-out sections for confirmed radial through holes on solid shafts.

Each profile stays inside a verified clear journal band. As in a full cut,
dimension a pair of real generators. A drawing view can have several breaks.
"""
from collections import defaultdict
from math import dist, isfinite
from association_guard import require
from turret_reproject import dot
from shaft_sections import boundaries

BASE='FULRDB'


def _axis(v):
    a=max(range(3),key=lambda j:abs(v[j]))
    require(abs(abs(v[a])-1)<1.e-7 and all(abs(v[j])<1.e-7 for j in range(3) if j!=a),
            '本局部剖需沿正交模型方向')
    return a,(1 if v[a]>0 else -1)


def _range(box,ax):
    a,s=ax
    return sorted([s*box[a],s*box[a+3]])


def _band(h,ff):
    from shaft_ports import land
    host=h['carrier']
    support=land(ff[host])
    fid=h['entry']['face']
    require(support and h['kind']=='shaft_through' and h['faces']==[fid] and
            support['axis']==h['shaft_axis'] and h.get('through') is True and
            abs(h['offset_mm'])<.0001,'仅支持已经核实、经过轴心的单层横通孔')
    b=h['shaft_axis']
    p=h['entry']['center'][b]
    r=h['entry']['diameter']/2.
    lo,hi=support['interval']
    for j,f in ff.items():
        if j in (host,fid):continue
        box=f['code'][2]
        if box[b+3]<p-r:lo=max(lo,box[b+3])
        elif box[b]>p+r:hi=min(hi,box[b])
        else:require(False,'局部剖会涉及相邻结构，改用独立剖面')
    require(lo<p-r and hi>p+r,'横孔未完整落在轴颈内')
    pad=min((p-r-lo)*.5,(hi-p-r)*.5)
    return (p-r-pad,p+r+pad)


def plan(items,ff,cameras):
    rows=[]
    for h in items:
        first,other=h['entry'],h['other']
        limits=_band(h,ff)
        b=h['shaft_axis']
        t,_=_axis(first['normal'])
        require(t!=b,'孔轴与轴颈方向不符')
        k=3-t-b
        choices=[]
        for name in BASE:
            if name not in cameras or h.get('local_view') not in (None,name):continue
            mat=cameras[name]
            if abs(abs(mat[3*k+2])-1.)>1.e-7:continue
            i=int(abs(mat[3*b+1])>.99)
            if abs(abs(mat[3*b+i])-1.)>1.e-7:continue
            choices.append((-mat[12],BASE.index(name),name,i))
        require(choices,'缺少可同时通过轴颈和横孔轴线的基本视图')
        _,_,name,i=min(choices)
        mat=cameras[name]
        normal=_axis(mat[2:9:3])
        axial=_axis(mat[i:9:3])
        transverse=_axis(mat[1-i:9:3])
        require([axial[0],transverse[0],normal[0]]==[b,t,k],'局部剖方向变化')
        p=first['center'][b]*axial[1]
        x,y=sorted(q['center'][t]*transverse[1] for q in (first,other))
        span=y-x
        c=(x+y)*.5
        r=first['diameter']/2.
        at=first['center'][k]
        depth=max(_range(f['code'][2],normal)[1] for f in ff.values())-normal[1]*at
        require(depth>0 and abs(span-h['section_span'])<.001 and abs(other['center'][k]-at)<.001,
                '局部剖的真实入射深度有误')
        band=dict(kind='transverse',radius=r,station=p,span=[p-r,p+r],
                  extent=[x,y],journal=sorted(axial[1]*v for v in limits))
        (band,path),=boundaries(i,c,[band],overhang=span*.055)
        margin=band['margin']
        require(margin*mat[12]>=.8,'局部剖面在本比例下过窄，改用放大图或常规剖面')
        rows.append(dict(view=name,source=first['face'],path=path,depth=depth,at=at,
                         axial=b,normal=k,cross=t,cut_extent=sorted([first['center'][t],other['center'][t]]),
                         walls=[first['center'][b]-r,first['center'][b]+r],
                         margin=margin,area=margin*span,orientation=list(mat[:9])))
    return rows


def create(host,rows):
    from turret_cosmetics import sketch_mm
    doc=host.doc
    sk=doc.SketchManager
    for name in {r['view'] for r in rows}:
        require(host.views[name].GetBreakOutSectionCount==0,'已有局部剖，先核实当前剖界')
    for rec in rows:
        v=host.views[rec['view']]
        host._activate(v)
        keep=sk.AddToDB
        def xyz(p):
            x,y=sketch_mm(v,p)
            return x*.001,y*.001,0.
        curves=[]
        try:
            sk.AddToDB=True
            for leg in rec['path']:
                start,end=xyz(leg[0]),xyz(leg[-1])
                if len(leg)==2:g=sk.CreateLine(*start,*end)
                else:g=sk.Create3PointArc(*start,*end,*xyz(leg[1]))
                require(g,'原生局部剖边界生成失败')
                curves.append(g)
        finally:sk.AddToDB=keep
        doc.ClearSelection2(True)
        try:
            for g in curves:require(g.Select4(True,host.api['nul']),'局部剖界选取失败')
            require(doc.CreateBreakOutSection(rec['depth']*.001),'原生局部剖生成失败')
        finally:doc.ClearSelection2(True)


def _match(box,area,r,side):
    a,t,k=r['axial'],r['cross'],r['normal']
    wall=r['walls'][side]
    m=r['margin']
    edge=box[a+3] if side==0 else box[a]
    outside=box[a] if side==0 else box[a+3]
    offset=(outside-wall)*(2*side-1)
    return (abs(edge-wall)<.003 and .99*m<offset<1.22*m
            and dist([box[k],box[k+3]],[r['at']]*2)<.003
            and dist([box[t],box[t+3]],r['cut_extent'])<.003
            and abs(area-r['area'])<max(.003,.0001*r['area']))


def verify(views,rows,call):
    grouped=defaultdict(list)
    for r in rows:grouped[r['view']].append(r)
    for name,group in grouped.items():
        v=views[name]
        mat=call(call(v.ModelToViewTransform).ArrayData)
        require(all(dist(r['orientation'],mat[:9])<1.e-6 for r in group),'局部剖视图方向已改变')
        counts=call(v.GetBreakOutSectionCount)
        breaks=list(call(v.GetBreakOutSections) or ())
        require(counts==len(group)==len(breaks),'局部剖特征数量已改变')
        depths=[float(call(call(f.GetDefinition).Depth))*1000 for f in breaks]
        require(dist(sorted(depths),sorted(r['depth'] for r in group))<.003,'实际局部剖深度变化')
        seen=set()
        for hatch in call(v.GetFaceHatches) or ():
            face=call(hatch.Face)
            if not face or not call(call(face.GetSurface).IsPlane):continue
            box=[x*1000 for x in call(face.GetBox)]
            area=call(face.GetArea)*1.e6
            require(len(box)==6 and all(map(isfinite,[*box,area])),'局部剖面信息缺失')
            candidates=[(ix,side) for ix,r in enumerate(group) for side in (0,1) if _match(box,area,r,side)]
            require(len(candidates)==1 and candidates[0] not in seen,'局部剖未正确落在孔壁两侧')
            seen.add(candidates[0])
        require(len(seen)==2*len(group),'缺少应剖开的轴壁或剖切未通过孔轴')
