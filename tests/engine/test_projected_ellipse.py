"""Inclined bores in a side view, visibility on both rims and across section bands."""
from math import cos,sin,hypot,sqrt,pi,tau,radians,degrees,acos,dist
from unittest import TestCase
from projection_intervals import compare
from projected_ellipse import point,parse,record,range_x,ordinates
from section_linework import _clip,_bundle
from projection_choices import _resolve
from oblique_bores import inspect,resolve_contacts
from step_sight import AXES


class EllipseTests(TestCase):
    def setUp(self):
        self.tab=dict(id='bore',center=[12,13],semi_major=9,semi_minor=4.5,rotation_deg=30)
        self.full=parse(self.tab)

    def test_parameter_is_not_polar_angle(self):
        p=point(self.full,pi/4)
        self.assertAlmostEqual(dist(p,(12,13)),hypot(9,4.5)/sqrt(2))
        self.assertTrue(any(abs(y-p[1])<1e-8 for y in ordinates(self.full,p[0])))
        low,high=min(range_x(self.full)),max(range_x(self.full))
        self.assertAlmostEqual(high-low,2*hypot(9*cos(pi/6),4.5*sin(pi/6)))
        # An axis flipped by 180 degrees must shift the arc parameter along with it.
        s=parse(dict(self.tab,start_deg=186,sweep_deg=30,rotation_deg=210))
        self.assertEqual(compare([dict(self.tab,start_deg=6,sweep_deg=30)],[s])[0]['status'],'agrees')
        same=dict(self.tab,start_deg=186,sweep_deg=30,rotation_deg=210)
        self.assertAlmostEqual(compare([same],[s])[0]['runs'][0]['start_deg'],186.)
        self.assertEqual(compare([dict(self.tab,start_deg=186,sweep_deg=30)],[s])[0]['actual'],'missing')

    def test_visible_over_hidden_at_the_parametric_seam(self):
        base=dict(self.full,visible=False)
        seg=parse(dict(self.tab,start_deg=350,sweep_deg=24))
        row=compare([self.tab],[base,seg])[0]
        self.assertEqual([r['state'] for r in row['runs']],['visible','hidden','visible'])
        self.assertEqual([round(r['sweep_deg'],5)for r in row['runs']],[14,336,10])
        self.assertEqual(compare([dict(self.tab,rotation_deg=30.1)],[base])[0]['actual'],'missing')
        self.assertEqual(compare([dict(self.tab,semi_minor=4.4)],[base])[0]['actual'],'missing')
        self.assertEqual(compare([dict(id='c',center=[12,13],radius=9)],[base])[0]['actual'],'missing')
        self.assertEqual(compare([self.tab],[],other_curves=1)[0]['status'],'unresolved')

    def test_half_projection_and_complement(self):
        cuts=list(_clip(self.full,(1,13,float('inf'))))
        self.assertAlmostEqual(sum(q['sweep_rad'] for q in cuts),pi)
        for edge in cuts:
            self.assertGreater(point(edge,edge['start_rad']+edge['sweep_rad']/2)[1],13.)
        spec=dict(drawn=[dict(id=str(i),**record(q))for i,q in enumerate(cuts)],complete=True)
        a=_bundle([self.full],spec,[self.full],0)
        self.assertFalse(a['remove'])
        self.assertEqual(a['add'],a['missing_beyond'])
        self.assertAlmostEqual(sum(w['sweep_deg'] for w in a['add']),180.)
        # Add the missing fragments once. A second pass must not create anything.
        spec['drawn'].extend(dict(z,id='fixed'+str(i)) for i,z in enumerate(a['add']))
        b=_bundle([self.full],spec,[self.full],0)
        self.assertFalse(b['remove'] or b['add'])

    def test_do_not_match_invalid_ellipses_to_a_circle(self):
        for opts in (dict(radius=3),dict(semi_minor=0),dict(semi_minor=10),
                     dict(semi_minor=9),dict(sweep_deg=361),dict(rotation_deg=float('nan'))):
            with self.assertRaises(ValueError):compare([dict(self.tab,**opts)],[])
        with self.assertRaises(ValueError):compare([dict(id='absent',semi_major=12)],[])

    def test_only_an_observation_can_select(self):
        shapes={'R':dict(plate=([self.full],0),plain=([],0))}
        spec={'R':dict(hidden=True)}
        first=_resolve(shapes,spec,1.5)
        self.assertEqual(first['state'],'inspect')
        self.assertIn('semi_major',first['inspect'][0]['trace'])
        spec['R']['checks']=[dict(self.tab,expect='visible')]
        self.assertEqual(_resolve(shapes,spec,1.5)['selected'],'plate')

    def test_tangent_contact_is_not_a_short_open_arc(self):
        size=10.
        ang=1./sqrt(2)
        def bore(length):
            return dict(wall=9,axis=(0.,ang,ang),radius=size,length=length,ends=[
                dict(plane=2,center=[0.,0.,0.]),dict(plane=3,center=[0.,length*ang,length*ang])])
        def rims():
            e=dict(center=(0.,0.),semi_major=size,semi_minor=size*ang,rotation_rad=0.,
                   start_rad=0.,sweep_rad=tau,visible=False)
            return [e,dict(e,center=(0.,2*size*ang),visible=True),
                    dict(e,visible=True,start_rad=pi/2-.0000001,sweep_rad=.0000002)]
        for length in (20.-1.e-7,20.+1.e-7):
            edges=rims()
            self.assertFalse(resolve_contacts([bore(length)],AXES['U'],edges))
            self.assertTrue(edges[-1]['visible'])
        edges=rims()
        self.assertTrue(resolve_contacts([bore(20.)],AXES['U'],edges))
        self.assertFalse(edges[-1]['visible'])
        self.assertFalse(resolve_contacts([bore(20.)],AXES['U'],edges))
        row,=inspect([bore(20.)],AXES['U'],edges)
        self.assertEqual((row['relation'],row['far']['state']),('tangent','hidden'))
        edges=rims()
        edges[-1]['start_rad']=1.
        self.assertFalse(resolve_contacts([bore(20.)],AXES['U'],edges))


try:
    from OCP.gp import gp_Pnt,gp_Ax1,gp_Ax2,gp_Dir,gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from step_preflight import solid_geometry
except ImportError:
    pass
else:
    class InclinedPlate(TestCase):
        def plate(self,tilt,thickness,spin=0,blind=False):
            block=BRepPrimAPI_MakeBox(gp_Pnt(-38.,-32.,0.),gp_Pnt(38.,32.,thickness)).Shape()
            axis=gp_Ax2(gp_Pnt(0.,0.,2. if blind else -1.),gp_Dir(0.,0.,1.))
            drill=BRepPrimAPI_MakeCylinder(axis,11.,thickness+3.).Shape()
            body=BRepAlgoAPI_Cut(block,drill).Shape()
            for direction,angle in [((0.,1.,0.),tilt),((0.,0.,1.),spin)]:
                if not angle:continue
                xf=gp_Trsf()
                xf.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(*direction)),radians(angle))
                body=BRepBuilderAPI_Transform(body,xf,True).Shape()
            return body

        def test_visible_aperture_changes_with_tilt_and_depth(self):
            for t,h,spin in [(28.,17.,33.),(45.,22.,0.),(55.,32.,-75.),(65.,6.,108.)]:
                body=self.plate(t,h,spin)
                result=solid_geometry(body,'mm',1.,views={'U':{},'D':{}})
                for label,v in result['projection'].items():
                    row,=v['oblique_bores']
                    self.assertEqual(row['status'],'traced')
                    self.assertEqual(row['near']['state'],'visible')
                    self.assertEqual(v['other_curves'],0)
                    r=11.*cos(radians(t))
                    shift=h*sin(radians(t))
                    expected=degrees(2*acos(min(1.,shift/(2*r)))) if abs(shift-2*r)>1e-7 else 0.
                    self.assertAlmostEqual(row['semi_minor'],r)
                    self.assertAlmostEqual(row['separation'],shift)
                    full=sum(s['sweep_deg'] for s in row['far']['runs'] if s['state']=='visible')
                    self.assertAlmostEqual(full,expected,places=4)

        def test_do_not_promote_blind_bottom_or_edge_on_circle(self):
            for t,blind in ((34.,True),(0.,False),(90.,False)):
                body=self.plate(t,10.,blind=blind)
                r=solid_geometry(body,'mm',1.,views={'U':{}})
                self.assertFalse(r['projection']['U'].get('oblique_bores'))
