"""Synthetic pairs with known answers. No source-model data or CAD dependencies."""
from copy import deepcopy
from math import cos, sin
import unittest

from process_gap_native import _map_faces
from process_surface_gap import (face_stamp, inverse_point, mapped, parallel_bound,
                                 surface_gap, _check_transform, _on)


TR=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.]


def plane(j,x):
    return dict(j=j,code=[4001,100.,[x,-6.,-6.,x,6.,6.]],props=[1,0,0],rev=False,
                plane=[1.,0.,0.,x,0.,0.])


def cylinder(j,y=0.,r=6.,a=0.,b=8.,sign=1):
    points=[[x,y+r,0.] for x in (a,b)][::sign]
    props=[0.,y,0.,1000*sign,0.,0.,r]
    return dict(j=j,code=[4002,165.,[a,y-r,-r,b,y+r,r]],props=props[:],
                exact=props[:],rev=False,
                extrema=[dict(point=p,residual=0.) for p in points],
                rims=[dict(center=[x,y,0.],normal=[1.,0.,0.],sweep=360,radius=r) for x in (a,b)])


def sample():
    names=dict(stage_config='rough',finished_config='product',stage_digest='a'*64,
               finished_digest='b'*64)
    align=TR[:]
    stage=[plane(0,0),cylinder(1,b=8.)]
    finished=[plane(0,1),cylinder(1,y=1.,r=1.,a=1.,b=7.,sign=-1)]
    results=[]
    for i,j,y in [(0,0,0.),(0,1,6.),(1,0,2.)]:
        results.append(dict(ok=True,f=i,r=j,model=[1.,y,0.],rough=[0.,y,0.],d=1.,checks=[0.,0.]))
    results.append(dict(ok=False,f=1,r=1))
    obs=dict(**names,transform=align[:],stage=stage,finished=finished,results=results)
    mass=[[240.,265.],[96.,265.]]
    cov=dict(**names,contained=True,transform=align[:],components=1,finished=96.,
             common=96.,delta=0.,stage_faces=2,finished_faces=2,before=mass,after=deepcopy(mass),
             stage_stamp=face_stamp(stage),finished_stamp=face_stamp(finished))
    return dict(**names,stage='rough_turning',units='mm',transform=align,minimum_mm=1.,
                observed=obs,coverage=cov)


class GapTests(unittest.TestCase):
    def test_missing_axis_witness_has_stronger_geometric_bound(self):
        r=surface_gap(sample())
        self.assertEqual((4,3,1),(r['total'],r['measured'],r['excluded_by_bound']))
        self.assertAlmostEqual(3.999,r['minimum_proved_bound'])
        self.assertEqual(1.,r['minimum_gap_mm'])
        self.assertTrue(r['nominal_only'] and r['complete'] and r['meets'])
        self.assertFalse(r['approved'] or r['released'])

    def test_bound_uses_trimmed_extrema_instead_of_face_boxes(self):
        a=cylinder(1,y=6.,r=2.,a=15.,b=30.,sign=-1)
        b=cylinder(2,r=5.,a=3.,b=9.)
        a['code'][2]=[0.]*6
        b['code'][2]=[900.]*6
        self.assertAlmostEqual(5.999,parallel_bound(a,b,TR)['lower'])
        del a['extrema']
        self.assertEqual(0.,parallel_bound(a,b,TR)['lower'])

    def test_skew_axes_are_not_cylindrical_bounds(self):
        a,b=cylinder(1),cylinder(2)
        a['exact'][3:6]=[0.,1000.,0.]
        self.assertIsNone(parallel_bound(a,b,TR))
        self.assertIsNone(parallel_bound(a,plane(3,0.),TR))

    def test_true_gap_at_risk_cannot_be_hidden_by_a_larger_measured_pair(self):
        q=sample()
        f=cylinder(1,y=4.5,r=1.,a=1.,b=7.)
        q['observed']['finished'][1]=f
        q['coverage']['finished_stamp']=face_stamp(q['observed']['finished'])
        q['observed']['results'][2].update(model=[1.,5.5,0.],rough=[0.,5.5,0.])
        r=surface_gap(q)
        self.assertIsNone(r['meets'])
        self.assertIsNone(r['minimum_gap_mm'])
        self.assertEqual('unresolved_lower_bound',r['checkpoints'][0]['kind'])

    def test_reject_bad_registration_or_unproven_inclusion(self):
        def bad(*keys):
            q=sample()
            d=q
            for k in keys[:-2]:
                d=d[k]
            d[keys[-2]]=keys[-1]
            with self.assertRaises(ValueError):
                surface_gap(q)
        bad('coverage','components',2)
        bad('coverage','finished_config','different')
        bad('coverage','common',95.)
        bad('coverage','before',0,0,241.)
        bad('observed','stage_digest','b'*64)
        bad('observed','stage',1,'exact',6,8.)
        bad('observed','finished',1,'extrema',0,'residual',.2)
        bad('observed','stage',0,'plane',3,.1)
        bad('coverage','finished_faces',1)
        bad('transform',9,.02)
        bad('units','m')
        bad('minimum_mm',True)
        bad('minimum_mm',float('nan'))

    def test_missing_duplicate_and_changed_face_index(self):
        for which in ('missing','duplicate','foreign','renamed'):
            q=sample()
            rows=q['observed']['results']
            if which=='missing':
                rows.pop()
            if which=='duplicate':
                rows[1]=rows[2]
            if which=='foreign':
                rows[2]['r']=9
            if which=='renamed':
                q['observed']['stage'][1]['j']=41
            with self.assertRaises(ValueError):
                surface_gap(q)

    def test_bad_witness_is_not_a_measured_gap(self):
        for key,value in [('d',1.05),('checks',[0.,.002]),('model',[-1.,0.,0.]),('ok',False)]:
            q=sample()
            q['observed']['results'][0][key]=value
            r=surface_gap(q)
            self.assertEqual('hold',r['status'])
            self.assertIsNone(r['minimum_gap_mm'])
            self.assertEqual('invalid_witness',r['checkpoints'][0]['kind'])

    def test_shortfall_does_not_round_away(self):
        q=sample()
        q['minimum_mm']=1.0000004
        r=surface_gap(q)
        self.assertTrue(r['complete'])
        self.assertFalse(r['meets'])
        self.assertEqual('hold',r['status'])
        self.assertEqual('stock_shortfall',r['checkpoints'][0]['kind'])

    def test_rotation_translation_units_and_reversal(self):
        c,s=cos(.72),sin(.72)
        tr=[c,s,0.,-s,c,0.,0.,0.,1.,.006,-.004,.01]
        _check_transform(tr)
        p=[4.,5.,3.]
        coords=mapped(p,tr)
        self.assertAlmostEqual(13.,coords[-1])
        for x,y in zip(p,inverse_point(coords,tr)):
            self.assertAlmostEqual(x,y)
        for i in (0,8):
            bad=tr[:]
            bad[i]*=-1
            with self.assertRaises(ValueError):
                _check_transform(bad)
        tr=TR[:]
        tr[9]=.01
        self.assertAlmostEqual(4.999,parallel_bound(cylinder(1,a=1.,b=5.),
                                                   cylinder(2,a=0.,b=3.),tr)['lower'])

    def test_support_residuals_on_arcs_and_cones(self):
        f=dict(code=[4005],props=[1.,0.,0.,1000.,0.,0.,8.,2.])
        self.assertTrue(_on(f,[1.,6.,0.]))
        self.assertFalse(_on(f,[1.,8.,0.]))
        f=dict(code=[4003],props=[0.,0.,0.,0.,1000.,0.,8.,785.3981633974483])
        self.assertTrue(_on(f,[0.,3.,5.]))
        self.assertFalse(_on(f,[0.,3.,11.]))

    def test_relink_by_true_rings_after_copy_and_transform(self):
        tr=TR[:]
        tr[9]=.01
        x,y=cylinder(0),cylinder(1,a=8.,b=13.)
        p,q=cylinder(0,a=18.,b=23.),cylinder(1,a=10.,b=18.)
        p['rims'].reverse()
        self.assertEqual({0:1,1:0},_map_faces([x,y],[p,q],tr))
        with self.assertRaises(ValueError):
            _map_faces([x,y],[q,q],tr)
        q['rims'][0]['radius']+=1.
        with self.assertRaises(ValueError):
            _map_faces([x,y],[p,q],tr)
