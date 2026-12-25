from importlib.util import find_spec
from math import sin,cos,radians
from pathlib import Path
from unittest import TestCase,skipUnless
from unittest.mock import patch

import check_stack
from rotary_clearance import inspect_solids


def job(**opts):
    return dict(dict(id='arm',kind='rotary_clearance',rotating=['pin'],
                     fixed=['block'],origin=[0,0,0],axis=[0,0,1]),**opts)


def pin(x,y,z=0,r=1,length=4):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,z),gp_Dir(0,0,1)),r,length).Solid()


def data(angle,station=0,r=1):
    v=radians(angle)
    return dict(pin=pin(20,0,r=r),block=pin(20*cos(v),20*sin(v),station,r=r))


def pair(r):
    return r['trials']['as_placed']['pairs'][0]


@skipUnless(find_spec('OCP'),'read-only STEP kernel optional')
class Sweep(TestCase):
    def test_hidden_mid_arc_and_reversed_offset(self):
        # Starts and ends free. Contact exists between coarse quadrant angles.
        r=inspect_solids(job(axial_trials_mm={'in':{},'out':{'pin':4.1},
            'both':{'pin':7,'block':7}}),data(63,r=.3))
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['clear_trials'],['out'])
        a,=r['trials']['in']['pairs']
        self.assertEqual(a['status'],'interference')
        self.assertLess(abs(a['at_deg']-63),2)
        self.assertGreater(a['common_mm3'],0)
        self.assertEqual(r['trials']['both']['pairs'],[a])
        self.assertEqual(r['trials']['out']['pairs'][0]['samples'],0)

    def test_disjoint_annular_path_without_free_axes(self):
        # A filled swept cylinder touches the central post. The real orbit does not.
        r=inspect_solids(job(),dict(pin=pin(20,0),block=pin(0,0)))
        self.assertEqual(pair(r)['status'],'clear')
        self.assertGreater(pair(r)['samples'],0)
        self.assertLessEqual(pair(r)['lower_bound_mm'],18)

    def test_radial_bound_clears_rigid_rotation_and_loads_once(self):
        files=dict(pin='outer.step',block='inner.step')
        with patch('step_preflight.read_solid',side_effect=[(pin(20,0),),(pin(-50,0),)]) as f:
            r=check_stack.solve(dict(sweep=job(),models=files),Path('.'))
        self.assertEqual(f.call_count,2)
        self.assertTrue(pair(r)['envelope'])
        self.assertLessEqual(pair(r)['lower_bound_mm'],28)
        self.assertGreater(pair(r)['lower_bound_mm'],25)

    def test_oriented_range_and_shift_together(self):
        a=data(90,-5)
        r=inspect_solids(job(axis=[0,0,-2],travel_deg=[180,360],
                            axial_trials_mm={'p':{'pin':5}}),a)
        b=r['trials']['p']['pairs'][0]
        self.assertEqual((b['status'],b['at_deg']),('interference',270))
        c=inspect_solids(job(axis=[0,0,-2],travel_deg=[0,150],
                             axial_trials_mm={'p':{'pin':5}}),a)
        self.assertEqual(c['clear_trials'],['p'])

    def test_zero_gap_tangent_and_budget_do_not_pass(self):
        q=inspect_solids(job(),data(180,4))
        self.assertIn('no_clear_sweep',q['issues'])
        self.assertEqual(pair(q)['status'],'review')
        u=inspect_solids(job(max_samples=3),data(58))
        self.assertIn('sweep_unresolved:as_placed',u['issues'])
        p=inspect_solids(job(min_gap_mm=1),data(180,4.75))
        self.assertEqual(pair(p)['status'],'gap_short')

    def test_enclosed_solid_is_an_interference(self):
        r=inspect_solids(job(),dict(pin=pin(20,0),block=pin(-20,0,-2,r=8,length=10)))
        self.assertEqual(pair(r)['status'],'interference')

    def test_invalid_inputs(self):
        for spec in (job(axis=[0,0,0]),job(fixed=['pin']),job(unknown=True),
                     job(travel_deg=[30,20]),job(axial_trials_mm={'unused':{'x':3}}),
                     job(axial_trials_mm={'q':{'block':False}}),job(min_gap_mm=-2),
                     job(max_samples=True),job(fixed=['block','block'])):
            self.assertRaises(ValueError,inspect_solids,spec,data(90))
