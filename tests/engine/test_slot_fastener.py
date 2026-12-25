import unittest
from math import sqrt
from dimension_evidence import check
from slot_fastener import _travel,_trial


def job():
    return dict(kind='slot_fastener',id='m',
                shank_slot=dict(ends_mm=[-15,15],width_mm=6.5),
                recess=dict(ends_mm=[-16,16],width_mm=10.5,depth_mm=5),
                head=dict(corners='sharp',height_mm=4,flats_mm=10,flat_deg=0),
                bolt_mm=6,hole_mm=6.4,offsets_mm=[7,-7],positions_mm=[-8,0,8])


class Slot(unittest.TestCase):
    def test_shank_fits_but_head_binds(self):
        j=job()
        r=check(j)
        reach=16+sqrt(5.25**2-25)-5/sqrt(3)
        self.assertAlmostEqual(r['head_centres_mm'][1],reach)
        self.assertAlmostEqual(r['centred_travel_mm'][1],reach-7)
        self.assertAlmostEqual(r['with_play_mm'][1],reach-7+.2)
        self.assertEqual(r['trials'][1]['status'],'centred')
        self.assertEqual(r['trials'][2]['status'],'outside')
        self.assertAlmostEqual(r['trials'][2]['excess_mm'],15-reach-.2)

    def test_measured_corner_and_longitudinal_play(self):
        j=job()
        j['head']['corners']=11.3
        r=check(j)
        limit=16+sqrt(5.25**2-25)-sqrt(5.65**2-25)
        self.assertAlmostEqual(r['head_centres_mm'][1],limit)
        self.assertEqual(r['trials'][2]['status'],'uses_hole_play')
        self.assertAlmostEqual(r['trials'][2]['adjust_mm'][1],limit-15)
        self.assertEqual(r['trials'][2]['adjust_mm'][0],0)
        j['head']['corners']=10.5
        r=check(j)
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['centred_travel_mm'],[-8.25,8.25])

    def test_rotation_and_arc_extremum(self):
        j=job()
        j['head']['flat_deg']=30
        self.assertIn('head_larger_than_slot',check(j)['issues'])
        j['head'].update(flat_deg=75,corners=10.3)
        r=check(j)
        self.assertAlmostEqual(r['head_centres_mm'][1],16.1)
        j['head']['flat_deg']=-45
        self.assertEqual(r,check(j))

    def test_interacting_offsets(self):
        # Two heads require 12 mm, holes 11 mm apart. Only a joint shift fits.
        j=job()
        j['head'].update(flats_mm=6*sqrt(3))
        j.update(hole_mm=7,offsets_mm=[2,13],positions_mm=[0])
        r=check(j)
        self.assertIsNone(r['centred_travel_mm'])
        self.assertAlmostEqual(r['min_centre_pitch_mm'],12)
        a,b=r['trials'][0]['centres_mm']
        self.assertAlmostEqual(a,1.5)
        self.assertAlmostEqual(b,13.5)
        j.update(hole_mm=6.9)
        self.assertIn('no_common_placement',check(j)['issues'])

    def test_insufficient_support_depth_and_invalid_centres(self):
        j=job()
        j['recess']['depth_mm']=3
        self.assertIn('head_projects_below_recess',check(j)['issues'])
        j['recess']['depth_mm']=4
        j['head'].update(flats_mm=6.3)
        self.assertIn('check_head_retention',check(j)['issues'])
        for k,v in [('offsets_mm',[1,4]),('positions_mm',[]),('bolt_mm',-2)]:
            with self.assertRaises(ValueError):check(dict(j,**{k:v}))
        j['head']['corners']=9
        with self.assertRaises(ValueError):check(j)

    def test_no_hidden_use_of_extreme_placements(self):
        for gap in (4,8,9,10,12,16):
            for holes in ([0,10,18],[0,11,25],[1,8,20,29]):
                for play in (0,.5,2):
                    rng=_travel(-4,26,holes,gap,play)
                    for t in range(-7,14):
                        p=_trial(t,-4,26,holes,gap,play)
                        self.assertEqual(p is not None,bool(rng and rng[0]<=t<=rng[1]))
                        if p:
                            self.assertTrue(all(b-a>=gap for a,b in zip(p,p[1:])))
                            self.assertTrue(all(abs(c-d-t)<=play for c,d in zip(p,holes)))
                            self.assertTrue(-4<=p[0] and p[-1]<=26)
