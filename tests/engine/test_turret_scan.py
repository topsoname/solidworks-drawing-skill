"""仅用合成面、轮廓和 COM 替身测试扫描与重投影。"""
from copy import copy
from math import radians, pi
from types import SimpleNamespace as Obj
import unittest

import turret_scan as scan

def call(x):
    return x() if type(x).__name__=='method' else x


def vector(x, d=4):
    return [round(v*1000,d) for v in x] if x is not None else []


def meters(values):
    return tuple(x/1000 for x in values)


class ExtremaTests(unittest.TestCase):
    def test_trimmed_extrema_replace_approximate_bounds(self):
        dims=[-.003,.0065,.006,0.,.01,.009]
        seen=[]
        def hit(x,y,z,ox,oy,oz):
            v=(x,y,z)
            seen.append(v)
            result=[99.,99.,99.]
            for i,t in enumerate(v):
                if t:result[i]=dims[i+3*(t>0)]
            return True,*result
        a=Obj(CreateSheetBody=Obj(GetExtremePoint=hit),GetBox=[0.]*6)
        self.assertEqual(scan.face_bounds(a),dims)
        a.GetBox=[.00018]*6
        self.assertEqual(scan.face_bounds(a),dims)
        self.assertEqual(len(seen),12)
        self.assertEqual(set(seen),set(scan._EXTREMA))

    def test_no_fallback_when_measurement_fails_or_is_nonfinite(self):
        for body in (None,Obj(GetExtremePoint=lambda *args:(False,0.,0.,0.)),
                     Obj(GetExtremePoint=lambda *args:(True,float('nan'),0.,0.))):
            with self.assertRaises(ValueError):
                scan.face_bounds(Obj(CreateSheetBody=body,GetBox=[0.]*6))

    def test_early_bound_three_inputs(self):
        def extent(x,y,z):return True,x,y,z
        self.assertEqual(scan.face_bounds(Obj(CreateSheetBody=lambda:Obj(GetExtremePoint=extent))),
                         [-1.,-1.,-1.,1.,1.,1.])


class Face:
    def __init__(self, row):
        kind, area, box = row['code']
        self._box = meters(box)
        self.box_reads = 0
        self.GetArea = area/1.e6
        self.GetFeature = Obj(Name=row['ft'], GetMaterialPropertyValues=None)
        self.MaterialPropertyValues = tuple(x/255 for x in row['fc']) if row['fc'] else None
        self.FaceInSurfaceSense = row['rev']
        self.surf = Obj(Identity=kind)
        if kind == 4001:
            self.Normal = tuple(row['props'])
        elif kind in scan._SURFACE_PARAMS:
            setattr(self.surf,scan._SURFACE_PARAMS[kind],meters(row['props']))
        self.GetEdges = None

    def GetBox(self):
        self.box_reads += 1
        return self._box

    def GetSurface(self):
        return self.surf


class Part:
    def __init__(self,source,features,wizards):
        self.ConfigurationManager = Obj(ActiveConfiguration=Obj(Name='default'))
        self.GetPathName = 'part.SLDPRT'
        self.faces = [Face(row) for row in source]
        definitions = {w['feature']:w for w in wizards}
        self.FirstFeature = None
        for name, kind in reversed(features):
            f = Obj(Name=name,GetTypeName2=kind,GetNextFeature=self.FirstFeature)
            w = definitions.get(name)
            if w:
                f.GetDefinition = Obj(**{k:v/1000 if type(v) is float else v for k,v in w.items()})
                f.GetFaces = [self.faces[j] for j in w['codes']]
            self.FirstFeature = f
        self.bodies = (Obj(GetFaces=self.faces),)

    def GetBodies2(self, mode, hidden):
        return self.bodies

    def edge(self, ids):
        return Obj(GetTwoAdjacentFaces2=[self.faces[z] if z>=0 else None for z in ids],
                   GetCurveParams3=None)


class View:
    def __init__(self, part, meta, geo, adj):
        self.calls = 0
        self.ReferencedConfiguration = part.ConfigurationManager.ActiveConfiguration.Name
        self.GetReferencedModelName = part.GetPathName
        self.ModelToViewTransform = Obj(ArrayData=meta['mat'])
        self.ScaleDecimal = meta['scale']
        self.GetName2 = meta['name']
        self.GetOutline = meters(meta['outline'])
        self.Type = meta['type']
        self.GetVisibleComponents = [Obj()]
        self.entities = []
        ar = meta['mat']
        def unproject(xyz):
            delta = [(x/1000-ar[9+i])/ar[12] for i,x in enumerate(xyz)]
            return tuple(sum(delta[j]*ar[3*i+j] for j in range(3)) for i in range(3))
        for i in range(max(adj)+1):
            e = part.edge(adj[i])
            self.entities.append(e)
            if i not in geo:
                continue
            g = geo[i]
            if g[1] == 'c':
                e.GetCurve = Obj(Identity=3002, CircleParams=(*meters(g[9]),0.,0.,1.,g[4]/2000))
                e.GetCurveParams3 = Obj(StartPoint=unproject(g[7]), EndPoint=unproject(g[8]),
                                        UMaxValue=radians(g[5]), UMinValue=0.)
            else:
                e.GetCurve = Obj(Identity=3001)
                e.GetCurveParams3 = Obj(StartPoint=meters(g[8]), EndPoint=meters(g[9]))

    def GetVisibleEntities2(self, component, kind):
        self.calls += 1
        if component is not self.GetVisibleComponents[0] or kind != 1:
            raise ValueError('调用应只要求可见边')
        return self.entities


def synthetic_faces():
    """Two plane faces with one internal cylindrical wall, all dimensions in mm."""
    rows = []
    for i,z in enumerate((14.,0.)):
        rows.append(dict(j=i,ft='plate',fc=[255]*3,ftc=None,rev=False,
                    code=[4001,1855.,[-25.,-19.,z,25.,19.,z]],props=[0,0,1-2*i]))
    rows.append(dict(j=2,ft='pilot',fc=None,ftc=None,rev=True,
                code=[4002,round(pi*5*14,5),[-2.5,-2.5,0.,2.5,2.5,14.]],
                props=[0.,0.,14.,0.,0.,1000.,2.5]))
    return rows


class ScanTests(unittest.TestCase):
    def test_generated_hole_and_three_scales(self):
        ff = synthetic_faces()
        features = [['plate','Boss'],['pilot','HoleWzd']]
        wi = [dict(feature='pilot',type='HoleWzd',codes=[2],HoleDiameter=5.,
                   EndCondition=1,HoleDepth=14.)]
        part = Part(ff,features,wi)
        bores = {'2':[[2,0],[1,2]]}
        part.faces[2].GetEdges = [part.edge(pair) for pair in bores['2']]
        model = scan.scan_model(part,call,vector)
        self.assertEqual(model.faces,ff)
        self.assertEqual(model.features,features)
        self.assertEqual(model.wizards,wi)
        self.assertEqual(model.bores,bores)
        self.assertEqual(model.span,[50.,38.,14.])
        self.assertEqual(model.config,'default')
        g,a,meta = {},{},{}
        for k,s in enumerate((.5,1.,1.5)):
            x,y=60.+150*k,150.
            pt=[x+2.5*s,y,14.*s]
            g[k]={0:[0,'c',x,y,5.,360.,14*s,pt,pt,[0.,0.,14.]],
                  1:[1,'l',x-25*s,y+19*s,x+25*s,y+19*s,14*s,14*s,
                     [-25.,19.,14.],[25.,19.,14.]]}
            a[k]={0:[0,2],1:[0,-1]}
            meta[k]=dict(name='V'+str(k),scale=s,outline=[x-25*s,y-19*s,x+25*s,y+19*s],
                         type=7,mat=[1,0,0,0,1,0,0,0,1,x/1000,y/1000,0,s])

        views = {k:View(part,meta[k],g[k],a[k])for k in g}
        result = scan.scan_views(views,model,call,vector)
        for k, v in views.items():
            self.assertEqual(v.calls,1)
            self.assertEqual(set(result.G[k]),set(g[k]))
            self.assertEqual(set(result.A[k]),set(a[k]))
            self.assertEqual(result.views[k]['scale'],meta[k]['scale'])
            for j,r in result.G[k].items():
                self.assertIs(result.E[k][j],v.entities[j])
                self.assertEqual(r[:2],g[k][j][:2])
                for actual, expected in zip(r[2:7],g[k][j][2:7]):
                    self.assertAlmostEqual(actual,expected,places=3)
        self.assertTrue(all(face.box_reads == 1 for face in part.faces))
        self.assertEqual(model.statistics['face_match'],0)
    def test_repeated_signature_never_overwrites_owner(self):
        row = synthetic_faces()[2]
        part = Part([row,row],[],[])
        a,b = part.faces
        part.bodies = (Obj(GetFaces=[a]),Obj(GetFaces=[b]))
        m = scan.scan_model(part,call,vector)
        self.assertEqual([r['j'] for r in m.faces],[0,1])
        self.assertEqual((m.matchf(a),m.matchf(b)),(0,1))
        self.assertEqual(m.matchf(copy(a)),-5)
        self.assertEqual(m.matchf(None),-1)
        self.assertEqual(m.adj(Obj(GetTwoAdjacentFaces2=[a,b])),[0,1])

    def test_wrapper_identity_and_geometry_fallback(self):
        row = synthetic_faces()[2]
        part = Part([row],[],[])
        part.faces[0]._oleobj_ = object()
        model = scan.scan_model(part,call,vector)
        a = copy(part.faces[0])
        self.assertEqual(model.matchf(a),0)
        self.assertEqual(a.box_reads,1)
        b = Face(row)
        self.assertEqual(model.matchf(b),0)
        self.assertEqual(model.matchf(b),0)
        self.assertEqual(b.box_reads,1)
        e = Obj(GetTwoAdjacentFaces2=[a,b])
        self.assertEqual(model.adj(e),model.adj(e))
        self.assertEqual(model.statistics['edge_object'],1)

    def test_reject_stale_model_and_configuration(self):
        part = Part([synthetic_faces()[2]],[],[])
        model = scan.scan_model(part,call,vector)
        v = Obj(ReferencedConfiguration='old', GetReferencedModelName=part.GetPathName)
        with self.assertRaisesRegex(ValueError,'配置'):
            scan.scan_views({'front':v},model,call,vector)
        v.ReferencedConfiguration = model.config
        v.GetReferencedModelName = 'wrong.SLDPRT'
        with self.assertRaisesRegex(ValueError,'其他零件'):
            scan.scan_views({'front':v},model,call,vector)
