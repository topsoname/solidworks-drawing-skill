"""Generated surfaces and analytic sections. No vendor files or example keys."""
from math import cos, sin, tau
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from bore_actions import readback,requested_sections
from imported_edges import classify,evidence
from shop_actions import prepare,preflight
from test_bore_actions import CANVAS, model, proof
from test_solid_bores import part
from turret_physical_bores import build_holes
from turret_scan import _optional, straight_section


def identity(x):
    return x


def parameter_edge(sample,cofaces=(),code=3006):
    cp=NS(StartPoint=sample(0,0)[:3],EndPoint=sample(1,0)[:3],UMinValue=0.,UMaxValue=1.)
    return NS(GetCoEdges=[NS(GetLoop=NS(GetFace=f))for f in cofaces],
              GetCurve=NS(Identity=code,Evaluate2=sample),GetCurveParams3=cp)


def ring(z,turns=1.,bulge=0.):
    def sample(t,n):
        a=tau*turns*t
        return [.004*cos(a),.004*sin(a),z+bulge*sin(a)]
    return parameter_edge(sample)


def seam(cofaces=(2,2),x=.004,bow=0.,code=3006):
    def sample(t,n):
        return [x+bow*t*(1-t),0,.022*t,bow*(1-2*t),0,.022]
    return parameter_edge(sample,cofaces,code)


def example(extra=(),top=None,side=False):
    p=part([(4,22,0,0,1)],[(22,1,1500),(0,-1,1500)])
    if side:p['faces'][0]['props']=[1,0,0]
    edges=[top or ring(.022),ring(0),*extra]
    pairs=[[2,0],[1,2]]+[[2,-1] for _ in extra]
    final,p['bores']['2']=classify(2,p['faces'],edges,pairs,identity,identity,_optional)
    return p,final


class ImportedWalls(unittest.TestCase):
    def test_confirmed_seam_and_full_rims(self):
        for code in (3001,3006):
            p,edges=example([seam(code=code)])
            self.assertEqual(len(edges),2)
            self.assertEqual(p['bores']['2'],[[2,0],[1,2]])
            h,=build_holes(p)['solid_profiles']
            self.assertEqual(h['kind'],'through')
            self.assertTrue(h['section_diameter'])
            self.assertIsNone(h['depth_mm'])
            e=edges[0]
            g=evidence(7,e.GetCurve,e.GetCurveParams3,[2,0],p['faces'],
                       lambda v:[1000*u for u in v],identity,identity)
            self.assertEqual(g[:7],[7,'c',0.,0.,8.,360.,22.])
            self.assertEqual(g[-1],'section_only')

    def test_missing_neighbour_does_not_prove_seam(self):
        for e in (seam([]),seam([2]),seam([2,0]),seam(x=.006),seam(bow=.0001)):
            p,edges=example([e])
            self.assertEqual(len(edges),3)
            self.assertNotIn('section_diameter',p['faces'][2])
            self.assertFalse(any(h['kind']=='through' for h in build_holes(p)['solid_profiles']))

    def test_not_a_complete_rim(self):
        for edge in (ring(.022,.5),ring(.022,2),ring(.022,bulge=.0001),ring(.021)):
            p,edges=example(top=edge)
            self.assertNotIn('section_diameter',p['faces'][2])
        p,_=example(side=True)
        self.assertNotIn('section_diameter',p['faces'][2])

    def test_straight_generators_can_be_reversed_but_not_bowed(self):
        e=seam()
        cp=e.GetCurveParams3
        cp.StartPoint,cp.EndPoint=cp.EndPoint,cp.StartPoint
        cp.UMinValue,cp.UMaxValue=1.,0.
        self.assertTrue(straight_section(e.GetCurve,cp,identity))
        self.assertFalse(straight_section(seam(bow=.0002).GetCurve,cp,identity))

    def test_section_only_is_never_a_direct_diameter(self):
        scan,h,d,op=model()
        d.G['F'][11].append('section_only')
        with self.assertRaises(AssociationError):
            prepare(d,scan,[op],limits=CANVAS,profiles=[h])
        h['section_diameter']=True
        ph=dict(solid_profiles=[h])
        self.assertEqual(requested_sections(scan,ph,dict(config='one',targets=dict(actions=[op]))),[h])
        a,=prepare(d,scan,[op],limits=CANVAS,profiles=[h])
        self.assertEqual((a['view'],a['axis'],a['value'],a['proof']['role']),('a','v',8.,'diameter'))
        self.assertEqual(preflight(d,scan,[a]),{0:a['ids']})
        row=proof(a,d)
        links=[dict(a['proof'],binding=('a',1))]
        readback({('a',1):row},links,[h])
        row['targets'][1][1][2][1]+=.1
        with self.assertRaises(AssociationError):
            readback({('a',1):row},links,[h])
        del d.G['a'][1]
        with self.assertRaises(AssociationError):
            prepare(d,scan,[op],limits=CANVAS,profiles=[h])


if __name__=='__main__':
    unittest.main()
