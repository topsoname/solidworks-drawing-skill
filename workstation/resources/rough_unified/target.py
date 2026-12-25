from drawingsw import *
import turret_sw_centers as centers
from math import dist
from contextlib import contextmanager
import shutil,time

if str(rev) not in sys.path:sys.path.append(str(rev))
import surface_process as sf
def xyz(k,p):
    if len(p)==3:return tuple(p)
    ensure(k not in ('M','P'),'plate contour needs the actual 3D edge endpoints')
    return (*p,0.)
def eq3(a,b):return dist(a,b)<.0007
def get_item(c,k,row):
    g=c.data.G[k]
    if row[0]=='a':
        _,ctr,r,ang=row
        ok=[i for i,b in g.items() if b[1]=='c' and abs(b[4]-r*2)<.0005 and abs(b[5]-ang)<.002 and eq3(b[9],ctr)]
    else:
        _,p,q=row;u,v=xyz(k,p),xyz(k,q)
        ok=[i for i,b in g.items() if b[1]=='l' and
            ((eq3(b[8],u) and eq3(b[9],v)) or (eq3(b[8],v) and eq3(b[9],u)))]
    ensure(len(ok)==1,f'{k} not unique {row} {ok}')
    i=ok[0];edge=c.data.E[k][i];m=c.b.V[k]
    actual=sorted(c.scan.adj(edge))
    ensure(actual==sorted(c.data.A[k][i]),'adjacent changed')
    if k=='S':
        ensure(actual==[-2,-2] and c.data.views[k]['type']==2,'not a cutting edge')
    else:ensure(len(actual)==2 and min(actual)>=0,'not solid edge')
    def project(v):
        return guard.project(m,[a/1000 for a in v])
    if row[0]=='a':
        ensure(eq3(project(ctr),[g[i][2],g[i][3],g[i][6]]),'arc projection mismatch')
    else:
        ensure(eq3(project(g[i][8]),[g[i][2],g[i][3],g[i][6]]) and
               eq3(project(g[i][9]),[g[i][4],g[i][5],g[i][7]]),'line projection mismatch')
    return i
def ln(x,y,u,v):return ('l',(x,y),(u,v))
def arc(x,y,r,ang=90,z=0):return ('a',(x,y,z),r,ang)
def walls(x,u,y):return [ln(x,y,u,y),ln(x,-y,u,-y)]
def cut(x,y1,y2):return ln(x,y1,x,y2)

def chamfer(dm):
    a,b=v(c.VT_R8,0.),v(c.VT_R8,0.)
    success=dm.GetSystemChamferValues(a,b)
    return [success,a.value,b.value]
def ddinfo(a):
    dd=call(a.GetDisplayData)
    if not dd:return {}
    return dict(font=attempt(lambda:[a.GetTextFormat(0).TypeFaceName,a.GetTextFormat(0).CharHeight*1000]), 
        display=[[dd.GetTextAtIndex(i),round(dd.GetTextHeightAtIndex(i)*1000.,4),vector(dd.GetTextPositionAtIndex(i))[:2],round(dd.GetTextAngleAtIndex(i),5)] for i in range(dd.GetTextCount)],
        segs=[vector(dd.GetLineAtIndex3(i)[4:10]) for i in range(dd.GetLineCount)],
        arrows=[list(dd.GetArrowHeadAtIndex2(i)) for i in range(dd.GetArrowHeadCount)])
def font(a,h):
    f=a.GetTextFormat(0);f.CharHeight=h*.001;f.TypeFaceName='仿宋'
    return a.SetTextFormat(0,False,f)

def anninfo(a):
    res=dict(t=a.GetType,name=a.GetName,position=vector(a.GetPosition),dangling=bool(a.IsDangling),
        count=a.GetAttachedEntityCount3,styles=list(a.GetAttachedEntityTypes or ()),
        text=attempt(lambda:text(a)),lines=a.GetLeaderCount,
        tips=[vector(a.GetLeaderPointsAtIndex(i)) for i in range(a.GetLeaderCount)])
    if res['t']==4:
        di=a.GetSpecificAnnotation
        dim=di.GetDimension2(0)
        res.update(type=di.Type2,value=round(dim.SystemValue*1000,7),prefix=di.GetText(1),suffix=di.GetText(2),
                   override=di.GetOverride,arrow=di.ArrowSide,prec=di.GetPrimaryPrecision2,center=di.CenterText)
    if res['t']==7:res['angle']=a.GetSpecificAnnotation.GetAngle
    if res['t']==4 and res['type']==10:res['chamfer']=attempt(lambda:chamfer(dim))
    if res['t']==4 and res['type']==5:res['extension']=di.ArcExtensionLineOrOppositeSide
    if res['t'] in (4,6,7):res['dd']=attempt(lambda:ddinfo(a))
    return res

class Author:
    def __init__(self,c,s,folder):
        self.c=c
        self.m=c.b.m
        self.vs=c.b.V
        self.s=s
        self.n=s.get('n')
        self.folder=folder
        self.batch=DrawingBatch(c.b,c.api,adjacent=c.data.A,faces=c.scan.faces)
        self.rows={}
        self.fail=[]
        self.specs=[]
    @contextmanager
    def job(self,name):
        ensure(name not in self.rows,'duplicate plan '+name)
        self.rows[name]={}
        self.r=self.rows[name]
        try:
            yield
        except Exception as er:
            self.r['error']=traceback.format_exc()[-1470:]
            self.fail.append(name)
        finally:
            self.m.ClearSelection2(True)
            store(self.folder/'log.json',self.rows)
    def pick(self,k,refs):
        self.m.ClearSelection2(True)
        v=self.vs[k]
        ensure(self.m.ActivateView(v.GetName2),'active view')
        indices=[get_item(self.c,k,r) for r in refs]
        edges=[self.batch.verify_edge(k,i) for i in indices]
        self.r.update(view=k,refs=refs,ids=indices)
        return v,edges
    def D(self,name,typ,val,xy,refs,*,k='S',prefix='',suffix='',pts=(),placement=None):
        with self.job(name):
            self.r.update(dim=typ,value=val,xy=xy,prefix=prefix,suffix=suffix)
            vw,edges=self.pick(k,refs)
            for i,e in enumerate(edges):
                guard.select(self.m,vw,e,bool(i),pts[i] if pts else None)
            x,y=xy
            op={'h':'AddHorizontalDimension2','v':'AddVerticalDimension2','r':'AddRadialDimension2','c':'AddChamferDim','d':'AddDiameterDimension2'}[typ]
            di=getattr(self.m,op)(x/1000,y/1000,0.)
            self.m.ClearSelection2(True)
            ensure(di is not None,'no '+op)
            a=di.GetAnnotation;dm=di.GetDimension2(0)
            self.r['first']=anninfo(a)
            if typ in 'hv' and any(r[0]=='a' for r in refs):
                guard.center_endpoints(a,dm,edges,[r[0]=='a' for r in refs])
            if prefix and prefix not in di.GetText(1):
                di.SetText(1,prefix+di.GetText(1))
            if suffix:di.SetText(2,di.GetText(2)+suffix)
            self.r['fontOK']=font(a,3.5)
            if typ=='r' and k=='S':
                di.ArcExtensionLineOrOppositeSide=False
                di.ArrowSide=1
                a.SetPosition2((x+.08)/1000,y/1000,0.)
                a.SetPosition2(x/1000,y/1000,0.)
            if typ=='c':
                a.SetPosition2(x/1000,y/1000,0.)
            if placement:
                placement(self,di)
            self.r['after']=anninfo(a)
            ensure(not di.GetOverride and not di.IsHoleCallout,'override')
            if typ=='c':
                ok,u,w=chamfer(dm)
                ensure(ok and dist(sorted([u,w]),[val/1000,pi/4])<.0000005 and text(a),'native chamfer')
            else:ensure(abs(dm.SystemValue*1000-val)<.0006,'raw dimension')
            guard.confirm(vw,a,edges)
            self.r['ann']=a.GetName
            self.specs.append(dict(key=name,k=k,kind=4,refs=refs,value=val,axis=typ,name=a.GetName,prefix=prefix,suffix=suffix))
    def dia(self,d,x,u,px,y):
        self.D('D'+str(d),'v',d,(px,y),walls(x,u,d/2),prefix='<MOD-DIAM>')
    def CM(self,name,k,refs,extend=True,connections=0):
        with self.job(name):
            vw,edges=self.pick(k,refs)
            obj=centers.mark_group(self.m,vw,edges,2 if len(edges)==1 else 3,connections=connections,
                         size=.0035/vw.ScaleDecimal,gap=.0007/vw.ScaleDecimal,extensions=extend)
            a=centers.attached(obj,edges,13)
            self.r['ann']=a.GetName
            self.r['capture']=centers.capture(a,call)
            self.specs.append(dict(key=name,k=k,kind=13,refs=refs,name=a.GetName))
    def CL(self,name,k,refs):
        with self.job(name):
            vw,edges=self.pick(k,refs)
            obj=centers.center_line(self.m,vw,edges)
            a=obj.GetAnnotation
            self.r['first']=anninfo(a)
            self.r['capture']=centers.capture(a,call)
            centers.attached(obj,edges,15)
            self.r['ann']=a.GetName
            self.specs.append(dict(key=name,k=k,kind=15,refs=refs,name=a.GetName))
            sk=vw.GetCenterLineSketch
            if sk:self.r['segments']=attempt(lambda:[centers.segment_data(dict(self.c.data.views[k],angle=vw.Angle,loc=vector(vw.Position)),seg) for seg in sk.GetSketchSegments or ()])
    def rough(self,name,k,ref,xy,angle=None):
        with self.job(name):
            x,y=xy
            if ref:
                vw,edges=self.pick(k,[ref])
                guard.select(self.m,vw,edges[0],False,xy)
                prepared=sf.prepare(self.m.Extension,None,dict(removal='prohibited'))
            else:
                self.m.ClearSelection2(True)
                self.m.ActivateView('')
                prepared=sf.prepare(self.m.Extension,6.3,{})
            sym=sf.insert(self.m.Extension,0,x,y,prepared)
            self.m.ClearSelection2(True)
            a=sym.GetAnnotation
            self.r['first']=anninfo(a)
            if angle is not None and abs(angle-sym.GetAngle)>.00001:
                sym.SetAngle(angle)
            a.SetPosition2(x*.001,y*.001,0.)
            self.r['after']=anninfo(a)
            self.r['ann']=a.GetName
            if ref:
                guard.confirm(vw,a,edges)
                self.specs.append(dict(key=name,k=k,kind=7,refs=[ref],name=a.GetName))
    def note(self,name,t,xy,height=3.5,k=None,ref=None,at=None):
        with self.job(name):
            x,y=xy
            self.m.ClearSelection2(True)
            self.m.ActivateView('')
            if ref:
                v,edges=self.pick(k,[ref])
                guard.select(self.m,v,edges[0],False,at)
            n=self.m.InsertNote(t)
            self.m.ClearSelection2(True)
            ensure(n,'native note')
            a=n.GetAnnotation
            tf=a.GetTextFormat(0)
            tf.CharHeight=height/1000;tf.WidthFactor=1.
            a.SetTextFormat(0,False,tf)
            a.SetPosition2(x/1000,y/1000,0.)
            self.r['after']=anninfo(a)
            self.r['ann']=a.GetName
            if ref:
                guard.confirm(v,a,edges,leader=True)
                self.specs.append(dict(key=name,k=k,kind=6,refs=[ref],name=a.GetName))
