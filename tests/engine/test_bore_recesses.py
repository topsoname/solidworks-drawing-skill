from unittest import TestCase
from bore_recesses import collect,recognize,nested,suggestions,native_rings


class Shoulders(TestCase):
    def test_an_interior_enlargement_is_not_a_counterbore(self):
        def layers(ds):return [dict(face=i,diameter=d) for i,d in enumerate(ds)]
        self.assertEqual(nested(layers([14,10,8])),[])
        self.assertEqual(nested(layers([14,8,10])),[])
        self.assertEqual(nested(layers([10,15,12,18,13])),[1,3])

    def test_a_partial_adjoining_circle_does_not_establish_an_annulus(self):
        from math import tau
        from types import SimpleNamespace as NS
        def edge(i,r):
            return NS(GetCurve=NS(CircleParams=[0,0,0,0,0,1,r]),
                      GetCurveParams3=NS(UMinValue=0,UMaxValue=tau),i=i)
        plane=NS(GetEdges=[edge(2,.005),edge(4,.007)])
        def scan():
            return native_rings(1,plane,lambda e:[1,e.i],None,
                                lambda o,k,_:getattr(o,k),list)
        self.assertEqual([v['diameter'] for v in scan()],[10,14])
        plane.GetEdges[1].GetCurveParams3.UMaxValue=tau-.01
        self.assertIsNone(scan())


try:
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir,gp_Ax1,gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
except ImportError:pass
else:
    from step_preflight import solid_geometry,assess
    def sample(conical=True,offset=0.,angle=0.,recess=True):
        s=BRepPrimAPI_MakeBox(gp_Pnt(-21,-21,0),gp_Pnt(21,21,40)).Shape()
        def axis(z,x=0.):return gp_Ax2(gp_Pnt(x,0,z),gp_Dir(0,0,1))
        tools=[BRepPrimAPI_MakeCylinder(axis(-1),4.5,42),
               BRepPrimAPI_MakeCylinder(axis(-1,offset),7.,15.)]
        if conical:tools.append(BRepPrimAPI_MakeCone(axis(16),5.5,4.5,9.))
        if recess:tools.append(BRepPrimAPI_MakeCylinder(axis(14),9.,2.))
        for tool in tools:
            op=BRepAlgoAPI_Cut(s,tool.Shape())
            op.SimplifyResult()
            s=op.Shape()
        if angle:
            t=gp_Trsf()
            t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(1,2,0)),angle)
            s=BRepBuilderAPI_Transform(s,t,True).Shape()
        return solid_geometry(s,'mm',1.)

    class Captured(TestCase):
        def test_two_real_shoulders_independent_of_larger_exit_or_taper(self):
            for angle in (0.,.55,2.7):
                scan=sample(angle=angle)
                r=assess(scan,details=True)
                self.assertEqual(r['internal_recess_count'],1)
                slot,=r['geometry']['internal_recesses']
                self.assertAlmostEqual(slot['diameter'],18)
                self.assertAlmostEqual(slot['width_mm'],2)
                self.assertEqual(sorted([round(x['opening_diameter'],3) for x in slot['sides']]),[11,14])
                hints=list(suggestions([slot],{f['j']:'F'+str(f['j']) for f in scan['faces']}))
                self.assertEqual(hints[0]['wall'],'F'+str(slot['wall']))
                self.assertNotIn('thread_depth',slot)
                self.assertNotIn('process',slot)

        def test_shoulder_dimension_keeps_groove_width_and_omits_exit_depth(self):
            from turret_physical_bores import build_holes
            from turret_sections import section_source
            from bore_actions import match_profiles
            from association_guard import AssociationError
            ph=build_holes(sample(conical=False))
            h,=ph['solid_profiles']
            action=dict(kind='solid_bore',face=h['entry']['face'],mode='counterbore',
                        depth_origin='shoulder')
            with self.assertRaises(AssociationError):
                list(match_profiles([h],[action],int))
            _,actual,_=next(match_profiles([h],[dict(action,mode='plain')],int))
            a,b,c=section_source(actual)['stages']
            self.assertEqual(b['depth']-b['start'],2.)
            self.assertEqual([r['diameter'] for r in (a,b,c)],[14.,18.,9.])
            self.assertIsNone(c['depth'])

        def test_eccentric_or_no_groove(self):
            for q in (sample(offset=.75),sample(conical=False,recess=False)):
                self.assertNotIn('internal_recess_count',assess(q))

        def test_never_reuse_stale_shoulder_data(self):
            scan=sample(conical=False)
            ff={f['j']:f for f in scan['faces']}
            s,=recognize(ff,scan['bores'])
            plane=s['sides'][0]['shoulder']
            ff[plane]['code'][1]-=.25
            self.assertFalse(recognize(ff,scan['bores']))
            collect(scan['faces'],scan['bores'],lambda j:None)
            self.assertNotIn('recess_rims',ff[s['wall']])
