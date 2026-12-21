"""程序生成的虚构训练件。尺寸仅用于测试，无原始图纸或真实设备数据。"""
from math import cos, sin, radians, dist
from pathlib import Path
from drawing_delivery import ensure
from turret_delivery import TEMPLATES
from turret_scan import scan_model

WIDTH, HEIGHT, THICKNESS = 184., 148., 48.
RADIUS, PITCH = 23., 86.
HOLES = [(round(PITCH/2*cos(radians(a)),6),round(PITCH/2*sin(radians(a)),6))
         for a in (12,84,156,228,300)]


def simple_hole(doc,x,y,z,diameter,api):
    """用原生简单孔演示通孔，无需安装 Toolbox。"""
    doc.ClearSelection2(True)
    def select():
        ensure(doc.Extension.SelectByID2('', 'FACE', x/1000,y/1000,z/1000,False,0,api.nul,0),
               '无法选取示例件钻孔的起算面')
    select()
    # SelectByID2 会受像素取整影响。选面之后显式写回模型空间定位点。
    doc.SelectionManager.SetSelectionPoint2(1,-1,x/1000,y/1000,z/1000)
    feat=doc.FeatureManager.SimpleHole2(diameter/1000,True,False,False,1,0,.06,.01,
             False,False,False,False,0.,0.,False,False,False,False,True,True,False,False,False)
    ensure(feat is not None,'示例件无法建立通孔，请核对本机模板')
    doc.ClearSelection2(True)
    return str(feat.GetTypeName2)


def generate(path,api):
    dest=Path(path).resolve()
    ensure(dest.suffix.lower()=='.sldprt' and not dest.exists(),'示例零件不会覆盖已有文件')
    sw=api.sw
    m=sw.NewDocument(str(TEMPLATES.part_template),0,0.,0.)
    ensure(m is not None and not m.GetPathName,'示例零件新建失败')
    try:
        plane=next(f for f in api.feat(m) if f.GetTypeName2=='RefPlane')
        ensure(plane.Select2(False,0),'首个基准平面未选中')
        sk=m.SketchManager
        sk.InsertSketch(True)
        sk.CreateCenterRectangle(0.,0.,0.,WIDTH/2000,HEIGHT/2000,0.)
        sk.CreateCircleByRadius(0.,0.,0.,RADIUS/1000)
        sk.InsertSketch(True)
        solid=m.FeatureManager.FeatureExtrusion2(True,False,False,0,0,THICKNESS/1000,.01,
              False,False,False,False,0.,0.,False,False,False,False,True,True,True,0,0.,False)
        ensure(solid is not None, '示例件拉伸失败')
        m.ClearSelection2(True)
        bodies=m.GetBodies2(0,False)
        ensure(bodies and len(bodies)==1,'需要一个实体')
        for f in api.call(bodies[0].GetFaces):
            if api.call(f.GetSurface).Identity==4002 or (f.Normal and abs(f.Normal[2])>.999):
                f.MaterialPropertyValues=api.vec([.85,.85,.85,1.,.7,.3,.3,0.,0.])
        kinds=[simple_hole(m,x,y,THICKNESS,6.6,api) for x,y in HOLES]
        ensure(m.ForceRebuild3(False) and not m.Extension.NeedsRebuild2,'示例件重建失败')
        data=scan_model(m,api.call,api.vector)
        ensure(len(data.wizards)==len(HOLES),'示例孔特征数量不符')
        cylinders=[f for f in data.faces if f['code'][0]==4002]
        for xy in HOLES:
            matching=[f for f in cylinders if dist(xy,f['props'][:2])<.01 and 2.8<f['props'][6]<4.1
                      and abs((f['code'][2][5]-f['code'][2][2])-THICKNESS)<.01]
            ensure(len(matching)==1,'示例孔心或壁厚与设定位置不符')
        err,warn=api.v(),api.v()
        dest.parent.mkdir(exist_ok=True,parents=True)
        ok=m.Extension.SaveAs(str(dest),0,1,api.nul,err,warn)
        ensure(ok and not err.value and not warn.value and dest.is_file(),'示例件保存失败')
        return dict(path=str(dest),feature_types=kinds,openings=len(HOLES),pitch_mm=PITCH)
    finally:
        sw.CloseDoc(m.GetTitle)
