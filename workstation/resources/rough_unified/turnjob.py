from operations import *
from math import atan2,hypot,cos,sin,tan,pi,dist
from contextlib import contextmanager
from process_source import _checked_mass
from drawing_copies import digest

def dims(s,folder):
    return folder/(s['base']+'.SLDPRT'),folder/(s['base']+'.SLDDRW')
def unit(dx,dy):
    l=hypot(dx,dy)
    return dx/l,dy/l
def shape(s):
    pts=s['profile']
    plane=[]
    for i,point in enumerate(pts):
        x,y=point[:2];a,b=pts[i-1][:2];e,f=pts[(i+1)%len(pts)][:2]
        radius=point[2] if len(point)>2 else None
        if radius=='arc':
            plane.append(((a,b),(x,y),((x+a)*.5,b,-1)))
        elif radius:
            u,v=unit(x-a,y-b);w,h=unit(e-x,f-y)
            rot=atan2(u*h-v*w,u*w+v*h);sign=1 if rot>0 else -1
            setback=radius*tan(abs(rot)/2)
            start=x-u*setback,y-v*setback
            end=x+w*setback,y+h*setback
            cx,cy=start[0]-sign*v*radius,start[1]+sign*u*radius
            ensure(abs(dist(end,(cx,cy))-radius)<1e-8,'arc center')
            plane.append((start,end,(cx,cy,sign)))
        else:plane.append(((x,y),(x,y),None))
    seg=[]
    for i,item in enumerate(plane):
        a=plane[i-1][1];b,c,arc=item
        if dist(a,b)>1e-6:seg.append((a,b,None))
        if arc:seg.append((b,c,arc))
    return seg
def vol(s,segs):
    if s['kind']=='下料图':
        # Signed area from the closed polyline and circular-segment corrections.
        area=0.
        for (x,y),(X,Y),arc in segs:
            area+=(x*Y-y*X)/2
            if arc:
                a,b,sign=arc
                theta=atan2(Y-b,X-a)-atan2(y-b,x-a)
                if sign*theta<0:theta+=sign*2*pi
                area+=hypot(x-a,y-b)**2*(theta-sin(theta))/2
        return abs(area)*s['thickness']
    integral=0.
    for (x,y),(X,Y),arc in segs:
        if not arc:
            integral+=(X-x)*(y*y+y*Y+Y*Y)/3
            continue
        a,b,sg=arc
        r=hypot(x-a,y-b)
        t0=atan2(y-b,x-a);t1=atan2(Y-b,X-a)
        if (t1-t0)*sg<0:t1+=2*pi*sg
        ensure(abs(t1-t0)<pi+.0001,'major arc')
        def prim(t):return r*b*b*cos(t)-b*r*r*(t-sin(2*t)/2)+r**3*(cos(t)-cos(t)**3/3)
        integral+=prim(t1)-prim(t0)
    return abs(integral)*pi
def sketch(api,m,s):
    opts=[]
    for f in rr.feat(m):
        if f.GetTypeName2!='RefPlane':continue
        tr=call(f.GetSpecificFeature2).Transform.ArrayData
        if abs(abs(tr[8])-1)<1e-8 and sum(map(abs,tr[9:12]))<1e-9:opts.append(f)
    ensure(len(opts)==1 and opts[0].Select2(False,0),'xy plane')
    sk=m.SketchManager;sk.InsertSketch(True)
    ar=sk.ActiveSketch.ModelToSketchTransform.ArrayData
    ensure(abs(ar[0]-1)+abs(ar[4]-1)<1e-9,'unexpected plane axes')
    def pt(p):return (p[0]/1000.,p[1]/1000.,0.)
    segs=shape(s)
    sk.AddToDB=True
    try:
        if s['kind']!='下料图':
            axis=sk.CreateCenterLine(*pt((-8,0)),*pt((s['length']+8,0)))
            ensure(axis is not None,'axis')
        for a,b,arc in segs:
            obj=sk.CreateLine(*pt(a),*pt(b)) if not arc else sk.CreateArc(*pt(arc[:2]),*pt(a),*pt(b),arc[2])
            ensure(obj is not None,'section path '+repr((a,b)))
    finally:sk.AddToDB=False
    sk.InsertSketch(True)
    wire=m.FeatureByPositionReverse(0);ensure(wire.GetTypeName2=='ProfileFeature','sketch')
    m.ClearSelection2(True);ensure(wire.Select2(False,0),'sketch selection')
    if s['kind']=='下料图':
        f=m.FeatureManager.FeatureExtrusion2(True,False,False,0,0,s['thickness']/1000,.01,
              False,False,False,False,0.,0.,False,False,False,False,True,True,True,0,0.,False)
    else:
        sel=m.SelectionManager.CreateSelectData;sel.Mark=4
        ensure(axis.Select4(True,sel),'axis selection')
        f=m.FeatureManager.FeatureRevolve2(True,True,False,False,False,False,0,0,2*pi,0.,False,False,0.,0.,0,0.,0.,True,True,True)
    ensure(f is not None,'solid')
    f.Name='激光下料' if s['kind']=='下料图' else '粗车回转体'
    wire.Name='下料轮廓' if s['kind']=='下料图' else '粗车轴截面'
    m.ClearSelection2(True)
    ensure(m.ForceRebuild3(False) and not m.Extension.NeedsRebuild2,'model rebuild')
    return vol(s,segs)

@contextmanager
def materials(api):
    old=api.sw.GetUserPreferenceStringValue(28)
    change=str(mat.parent).lower() not in old.lower().split(';')
    try:
        if change:
            ensure(api.sw.SetUserPreferenceStringValue(28,';'.join(p for p in (old,str(mat.parent)) if p)),'material folder')
        yield
    finally:
        if change:api.sw.SetUserPreferenceStringValue(28,old)
        ensure(api.sw.GetUserPreferenceStringValue(28)==old,'restore database folders')
def measure(api,m,s):
    bodies=m.GetBodies2(0,False)
    ensure(len(bodies)==1,'one solid')
    body=bodies[0]
    vi=body.GetMassProperties(1.)[3]
    mass,status=_checked_mass(api,m.Extension,vi)
    ex=vol(s,shape(s))
    actual=vi*1e9
    print('volume and mass',s['key'],actual,ex,mass,status,m.MaterialIdName,flush=True)
    ensure(abs(actual-ex)<max(.0002,ex*1e-8),'section volume mismatch')
    ensure(status=='checked' and abs(mass/(vi*s['rho'])-1)<1e-5,'density mismatch')
    ensure(m.MaterialIdName==mat.stem+'|'+s['metal'],'lost material')
    out=dict(volume=actual,volume_exact=ex,mass=mass,body=body.Name,material=m.MaterialIdName,faces=len(call(body.GetFaces)),
             cfg=m.ConfigurationManager.ActiveConfiguration.Name,properties=props(m))
    return out
def setprops(m,s):
    pr=m.Extension.CustomPropertyManager('')
    for k,w in [('图号',s['key']),('版本',s['version']),('名称',s['title']),('计量单位','件')]:
        if not k in (pr.GetNames or ()):pr.Add3(k,30,w,0)
        elif pr.Get(k)!=w:pr.Set2(k,w)
        ensure(pr.Get(k)==w,'property '+k)
    for k,vv in [('材质','"SW-Material@'+m.GetTitle+'.SLDPRT"'),('重量','"SW-Mass@'+m.GetTitle+'.SLDPRT"'),('图类',s['kind'])]:
        if not k in (pr.GetNames or ()):pr.Add3(k,30,vv,0)
        elif not pr.Get(k) or k=='图类':pr.Set2(k,vv)
        ensure(pr.Get(k),'missing '+k)
def make(api,s,folder):
    p,d=dims(s,folder)
    ensure(not p.exists() and not d.exists(),'existing model '+p.name)
    with materials(api):
        m=api.sw.NewDocument(str(pdt),0,0.,0.)
        ensure(m and not m.GetPathName,'empty part')
        try:
            if cfg.get('part_standard'):
                ensure(m.Extension.LoadDraftingStandard(cfg['part_standard']),'process model properties')
            if cfg.get('part_tab'):
                ext=m.Extension
                label=Path(cfg['part_tab'])
                ext._oleobj_.Invoke(ext._oleobj_.GetIDsOfNames('CustomPropertyBuilderTemplate'),0,c.DISPATCH_PROPERTYPUT,0,False,str(label))
                ensure(Path(ext.CustomPropertyBuilderTemplate(False))==label,'process pt tab')
            sketch(api,m,s)
            m.SetMaterialPropertyName2('',str(mat),s['metal'])
            setprops(m,s)
            ensure(m.ForceRebuild3(False),'material rebuild')
            m.ShowNamedView2('',7);call(m.ViewZoomtofit2)
            info=measure(api,m,s)
            output(m,p)
        finally:api.sw.CloseDoc(m.GetTitle)
    return info
