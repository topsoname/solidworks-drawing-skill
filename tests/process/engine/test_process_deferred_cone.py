"""Geometric controls for a deferred feature. All cases here are synthetic."""
from copy import deepcopy
from math import dist, hypot
import unittest

from process_deferred_cone import _basis, _cone, _stock, deferred_cone
from process_meridian import Edge
from process_rough_contour import trace
from process_surface_gap import face_stamp
from rough_profile_cases import solid


def trial(reverse=False, *, cylinder=False):
    rough=solid([(0,0),(0,12),(30,12),(30,0)])
    end_radius=10. if cylinder else 8.8
    design=solid([(3,0),(3,10),(27,end_radius),(27,0)])
    names=dict(stage_config='s',stage_digest='a'*64,finished_config='p',finished_digest='b'*64)
    rough.update(config='s',model_digest='a'*64)
    tr=[-1.,0.,0.,0.,-1.,0.,0.,0.,1.,.03,0.,0.] if reverse else [1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.]
    recorded=[]
    mass=[]
    for report in (rough,design):
        rows=deepcopy(report['faces'])
        recorded.append(rows)
        rings=report['section_rings']
        mass.append([rings['volume_mm3'],rings['area_mm2']])
        for i,f in enumerate(rows):
            r=rings['edges']
            edges=[[0],[0,1],[1]][i]
            f['rims']=[dict(center=r[k]['center'],normal=[1.,0.,0.],radius=r[k]['diameter']/2,
                            sweep=360.) for k in edges]
            if i!=1:
                f['plane']=[*f['props'],*r[edges[0]]['center']]
            else:
                f['exact']=f['props'][:]
                ends=[[p['center'][0],p['diameter']/2,0.] for p in r]
                if f['props'][3]<0:ends.reverse()
                f['extrema']=[dict(point=x,residual=0.) for x in ends]
    a,b=recorded
    results=[]
    for i in range(3):
        for j in range(3):
            end=2-j if reverse else j
            v=end if i==1 else i
            x,r=(3.,10.) if v in (0,1) else (27.,end_radius)
            before=[x,r,0.]
            if end==1:
                after=[x,12.,0.]
            else:
                after=[0. if end==0 else 30.,r,0.]
            results.append(dict(f=i,r=j,ok=True,model=before,rough=after,
                                checks=[0.,0.],d=dist(before,after)))
    obs=dict(**names,stage=a,finished=b,transform=tr,results=results)
    coverage=dict(**names,transform=tr,components=1,finished=mass[1][0],contained=True,
                  common=mass[1][0],delta=0.,before=mass,after=deepcopy(mass),
                  stage_faces=3,finished_faces=3,stage_stamp=face_stamp(a),finished_stamp=face_stamp(b))
    gap=dict(**names,stage='rough_turning',units='mm',minimum_mm=2.,transform=tr,coverage=coverage,observed=obs)
    return dict(gap=gap,profile=rough,deferred=dict(side='outer',span_mm=30.,
                diameter_mm=24.,diameter_ratio=[1,10]))


class ConeTests(unittest.TestCase):
    def test_shifted_smaller_final_part(self):
        one=deferred_cone(trial())
        self.assertEqual([3.,27.],one['product_interval_mm'])
        self.assertEqual([20.,17.6],one['cone_diameters_mm'])
        self.assertEqual([0.,30.],one['station_interval_mm'])
        self.assertEqual(2.,one['radial_minimum_mm'])
        self.assertEqual(3.,one['station_mm'])
        self.assertEqual('review_only',one['status'])
        self.assertFalse(one['approved'] or one['released'])
        self.assertTrue(one['nominal_only'])

    def test_reversed_registration_and_different_scan_order(self):
        q=trial(True)
        faces=q['gap']['observed']['stage']
        for f in faces:f['j']+=20
        for w in q['gap']['observed']['results']:w['r']+=20
        q['gap']['coverage']['stage_stamp']=face_stamp(faces)
        r=deferred_cone(q)
        self.assertEqual(27.,r['station_mm'])
        self.assertEqual([17.6,20.],r['cone_diameters_mm'])
        self.assertEqual(2.,r['radial_minimum_mm'])

    def test_short_stock_not_a_nominal_pass(self):
        q=trial()
        q['gap']['minimum_mm']=2.01
        r=deferred_cone(q)
        self.assertEqual('hold',r['status'])
        self.assertEqual({'stock_shortfall','insufficient_radial_envelope'},
                         {p['kind'] for p in r['checkpoints']})

    def test_not_a_chamfer_or_an_unrelated_taper(self):
        for k,v in [('side','inner'),('span_mm',31.),('diameter_ratio',[2,1]),('start_mm',1.),
                    ('diameter_mm',22.),('diameter_ratio',[True,10])]:
            q=trial()
            q['deferred'][k]=v
            with self.assertRaises(ValueError):
                deferred_cone(q)
        q=trial()
        obs=q['gap']['observed']
        other=deepcopy(obs['finished'][1])
        obs['finished'].append(other)
        profile=trace(q['profile'])
        ratio,segment=_basis(q['deferred'],profile)
        with self.assertRaises(ValueError):
            _cone(obs,profile,'outer',ratio,segment)
        other['exact'][1]=5.
        self.assertEqual(1,_cone(obs,profile,'outer',ratio,segment)[0]['j'])

    def test_wrong_revision_and_changed_radius(self):
        q=trial()
        q['profile']['config']='wrong'
        with self.assertRaises(ValueError):
            deferred_cone(q)
        q=trial()
        q['gap']['observed']['stage'][1]['rims'][0]['radius']+=.4
        q['gap']['coverage']['stage_stamp']=face_stamp(q['gap']['observed']['stage'])
        with self.assertRaises(ValueError):
            deferred_cone(q)

    def test_stationary_point_in_corner_has_less_stock_than_cylinder(self):
        from fractions import Fraction as F
        q=solid([(0,0),(0,20),(8,20),(8,14),(10,12),(35,12),(35,0)],{3:(10,14)})
        profile=trace(q)
        seg=profile['segments'][1]
        trials,limit=_stock(profile,seg,Edge('cone',(6,10),(32,F(87,10))),'outer')
        self.assertEqual(27.,seg['span'])
        self.assertEqual(25.,seg['straight_length'])
        self.assertEqual(3,len(trials))
        self.assertEqual(4005,limit['kind'])
        self.assertAlmostEqual(10-.1/hypot(1,.05),limit['station_mm'],places=10)
        self.assertAlmostEqual(4.2-2*hypot(1,.05),limit['radial_mm'],places=10)
        self.assertLess(limit['radial_mm'],trials[-1]['radial_mm'])

    def test_inner_bore_material_side_and_incomplete_profile(self):
        q=solid([(0,6),(0,20),(40,20),(40,6),(0,6)])
        profile=trace(q)
        seg=next(v for v in profile['segments'] if v['side']=='inner')
        _,limit=_stock(profile,seg,Edge('cone',(3,11),(36,8)),'inner')
        self.assertEqual(2.,limit['radial_mm'])
        self.assertEqual(36.,limit['station_mm'])
        with self.assertRaises(ValueError):
            _stock(profile,seg,Edge('cone',(3,11),(42,8)),'inner')

    def test_retained_taper_rejected(self):
        q=solid([(0,0),(0,12),(20,12),(30,11),(30,0)])
        profile=trace(q)
        with self.assertRaises(ValueError):
            _stock(profile,profile['segments'][0],Edge('cone',(5,8),(25,6)),'outer')
        with self.assertRaises(ValueError):
            _stock(profile,profile['segments'][0],Edge('cone',(5,8),(25,7)),'outer')

    def test_explicit_break_is_distinct_from_deferred_taper(self):
        q=solid([(0,0),(0,12),(20,12),(22,10),(22,0)])
        profile=trace(q)
        seg=profile['segments'][0]
        cone=Edge('cone',(5,8),(21,6))
        _,good=_stock(profile,seg,cone,'outer',end_chamfers={'stop':2.})
        self.assertGreater(good['radial_mm'],0)
        for bad in ({'start':2.},{'stop':1.},{'stop':False},{}):
            with self.assertRaises(ValueError):
                _stock(profile,seg,cone,'outer',end_chamfers=bad)
