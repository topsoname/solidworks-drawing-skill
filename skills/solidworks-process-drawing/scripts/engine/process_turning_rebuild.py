"""Revolve a verified repair into a caller-owned, empty work part.

No file management, changes to source parts or dimension writing here.
The caller supplies an isolated SOLIDWORKS session and fresh empty document.
"""
from math import dist,isclose,pi

from process_chain import require
from process_turning_scope import assessment


def _recipe(data):
    review=assessment(data)
    require(not review['complete'] and 'restoration' in review,'本次实测没有唯一可补回的外圆')
    return review['restoration']


def _plane(model,recipe,call):
    """Prefer the next radial axis. Both the axis and origin must lie on the plane."""
    k=recipe['axis']
    origin=recipe['origin']
    planes=[]
    f=call(model.FirstFeature)
    while f:
        if call(f.GetTypeName2)=='RefPlane':
            tr=call(call(f.GetSpecificFeature2).Transform.ArrayData)
            for h in (1,2):
                radial=(k+h)%3
                normal=3-k-radial
                if (abs(origin[normal])<1.e-8 and abs(abs(tr[6+normal])-1.)<1.e-9 and
                        sum(map(abs,tr[9:12]))<1.e-9):
                    planes.append((h,f,radial))
        f=call(f.GetNextFeature)
    require(planes,'零件模板没有包含实际回转轴的原点基准面')
    candidates=[p for p in planes if p[0]==min(t[0] for t in planes)]
    require(len(candidates)==1,'有多个重合的截面基准面')
    return candidates[0][1:]


def _sketch(recipe,radial,tr):
    k=recipe['axis']
    require(len(tr)>=13 and abs(tr[12]-1)<1.e-9,'草图坐标系比例错误')
    def point(p):
        a=[v*.001 for v in recipe['origin']]
        a[k]=p[0]*.001
        a[radial]+=p[1]*.001
        v=tuple(sum(a[j]*tr[3*j+i] for j in range(3))+tr[9+i] for i in range(3))
        require(abs(v[2])<1.e-10,'回转轮廓离开草图平面')
        return (v[0],v[1],0.)
    rows=recipe['wire']
    ends=[item['start'][0] for item in rows]+[rows[-1]['stop'][0]]
    axis=(point([min(ends)-5,0]),point([max(ends)+5,0]))
    strokes=[]
    for row in rows:
        p,q=point(row['start']),point(row['stop'])
        arc=None
        if row['center']:
            c=point(row['center'])
            cross=(p[0]-c[0])*(q[1]-c[1])-(p[1]-c[1])*(q[0]-c[0])
            require(cross and abs(dist(c,p)-dist(c,q))<1.e-9,'实际圆角中心或方向不符')
            arc=(c,1 if cross>0 else -1)
        strokes.append((p,q,arc))
    a,b=rows[0]['start'],rows[-1]['stop']
    if a!=b:
        require(not recipe['through'] and not a[1] and not b[1],'截面未在轴线上闭合')
        strokes.append((point(b),point(a),None))
    return axis,strokes


def rebuild_empty(model,data,*,call):
    """Only for an approved rework in a new, unsaved solid part."""
    recipe=_recipe(data)
    require(call(model.GetType)==1 and not call(model.GetPathName) and
            not model.GetBodies2(-1,False) and not call(model.SketchManager.ActiveSketch),
            '需要新建的空白工作零件')
    plane,radial=_plane(model,recipe,call)
    require(plane.Select2(False,0),'未选到回转轴截面')
    sk=model.SketchManager
    sk.InsertSketch(True)
    prior=sk.AddToDB
    try:
        axis,strokes=_sketch(recipe,radial,sk.ActiveSketch.ModelToSketchTransform.ArrayData)
        sk.AddToDB=True
        line=sk.CreateCenterLine(*axis[0],*axis[1])
        require(line is not None,'回转中心线未创建')
        for a,b,arc in strokes:
            if arc:
                obj=sk.CreateArc(*arc[0],*a,*b,arc[1])
            else:
                obj=sk.CreateLine(*a,*b)
            require(obj is not None,'回转截面有缺边')
    finally:
        sk.AddToDB=prior
        sk.InsertSketch(True)
    wire=model.FeatureByPositionReverse(0)
    require(call(wire.GetTypeName2)=='ProfileFeature','没有有效的截面草图')
    model.ClearSelection2(True)
    require(wire.Select2(False,0),'未选到截面草图')
    select=call(model.SelectionManager.CreateSelectData)
    select.Mark=4
    require(line.Select4(True,select),'未选到回转轴线')
    feature=model.FeatureManager.FeatureRevolve2(True,True,False,False,False,False,
                      0,0,2*pi,0.,False,False,0.,0.,0,0.,0.,True,True,True)
    require(feature is not None,'回转特征创建失败')
    feature.Name='粗车回转体'
    wire.Name='粗车轴截面'
    model.ClearSelection2(True)
    require(model.ForceRebuild3(False) and not model.Extension.NeedsRebuild2,'回转体重建失败')
    parts=model.GetBodies2(0,False) or ()
    require(len(parts)==1 and isclose(parts[0].GetMassProperties(1.)[3]*1.e9,
            recipe['volume_mm3'],rel_tol=1.e-8,abs_tol=.0001),'回转实体体积不符')
    return dict(approved=False,released=False,requires_new_gap=True,
                patches=recipe['patches'],added_mm3=recipe['added_mm3'])


def check_new_body(data,report,gap):
    """Require a new scan of the work copy, with the original product and setup."""
    from process_turning_restore import verify
    from process_rough_contour import trace
    recipe=_recipe(data)
    require(gap['stage_digest']!=data['gap']['stage_digest'] and
            all(gap[k]==data['gap'][k] for k in ('transform','finished_digest','finished_config',
                                                 'minimum_mm','stage','units')),
            '请用原成品、原余量和同一对位独立复测已另存的新工作模型')
    match=verify(recipe,trace(report))
    result=assessment(dict(profile=report,gap=gap,route=data['route']))
    if result['complete']:
        match['requires_new_gap']=False
    result.update(reconstruction=match)
    return result
