from math import hypot,sqrt
from xml.etree import ElementTree
from unittest import TestCase
from dimension_evidence import check
from rivet_study import head_profile
import draw_rivets


def job(**attrs):
    return dict(dict(id='pair',kind='rivet_study',profile='lab_rivets',
                     diameter_mm=20,thickness_mm=10,joint='lap',head='snap',
                     rows=1,pattern='single'),**attrs)


class Rivets(TestCase):
    def test_snap_cap_touches_both_edges_and_crown(self):
        a=check(job())
        r=a['head']['radius_mm']
        self.assertAlmostEqual(hypot(r-14,16),r)
        self.assertEqual((a['margin_mm'],a['outer_span_mm']),(30,60))
        self.assertEqual(a['plates_mm'],[10,10])
        self.assertTrue(a['study_only'])
        self.assertFalse(a['issues'])

    def test_chain_and_butt_are_independent(self):
        x=check(job(pattern='chain',rows=2,joint='single_strap'))
        self.assertEqual(x['plates_mm'],[11.25,10])
        self.assertEqual(x['outer_span_mm'],216)
        self.assertEqual(x['axes_mm'],[(-78,0),(-30,0),(30,0),(78,0)])
        self.assertEqual(x['row_pitch_mm'],48)
        self.assertEqual(x['nearest_mm'],48)
        self.assertEqual(x['section_centers_mm'],x['axes_mm'])

    def test_zigzag_half_pitch_one_plane_or_offset(self):
        x=job(pattern='zigzag',rows=2,joint='double_strap',head='round_sunk')
        a=check(x)
        self.assertEqual(a['plates_mm'],[7.5,10,7.5])
        self.assertEqual(a['axes_mm'],[(-66,30),(-30,0),(30,0),(66,30)])
        self.assertAlmostEqual(a['nearest_mm'],hypot(36,30))
        self.assertEqual(a['section_centers_mm'],a['axes_mm'])
        x['through_column']=2
        b=check(x)
        self.assertEqual(b['section_centers_mm'],[(-30,0),(30,0)])
        self.assertEqual(b['behind_centers_mm'],[(-66,30),(66,30)])
        self.assertFalse(b['issues'])
        self.assertRaises(ValueError,check,dict(x,through_column=4))

    def test_unsuitable_recess_or_crowded_cut_not_rendered(self):
        self.assertIn('recess_consumes_outer_plate',
                      check(job(head='flush',thickness_mm=4))['issues'])
        x=job(head='high_button',pattern='zigzag',rows=2)
        svg,r=draw_rivets.render(x)
        self.assertIsNone(svg)
        self.assertEqual(r['issues'],['review_offset_cut_at_heads'])
        self.assertFalse(check(dict(x,through_column=0))['issues'])
        self.assertIn('head_over_bevel',check(job(bevel_deg=70))['issues'])

    def test_calculated_diameter_no_early_rounding(self):
        j=job(thickness_mm=12,diameter_rule='6sqrt_t')
        self.assertRaises(ValueError,check,j)
        del j['diameter_mm']
        r=check(j)
        self.assertAlmostEqual(r['pitch_mm'],18*sqrt(12))
        a=check(dict(j,compare=dict(pitch_mm=dict(value=62.35,step=.01),width_mm=33)))
        self.assertEqual(a['issues'],['rivet_dimension:width_mm'])
        self.assertEqual(a['head'],r['head'])

    def test_pan_tangent_and_unknown_corner(self):
        self.assertRaises(ValueError,head_profile,'pan',16)
        p=head_profile('pan',16,5)
        a,b=p['tangent_x_mm'],p['tangent_z_mm']
        self.assertAlmostEqual(hypot(a-p['width_mm']/2+5,b-p['straight_mm']),5)
        self.assertAlmostEqual(hypot(a,b-p['rise_mm']+p['radius_mm']),p['radius_mm'])

    def test_eight_profiles_have_valid_study_views(self):
        for name in ('snap','flat','pan','cone','round_sunk','flush','high_button','truss'):
            spec=job(head=name,bevel_deg=10)
            if name=='pan':spec['edge_radius_mm']=6
            svg,row=draw_rivets.render(spec)
            self.assertEqual(row['issues'],[])
            image=ElementTree.fromstring(svg)
            self.assertTrue(image.tag.endswith('svg'))
            self.assertIn('FIRST ANGLE',svg)
        self.assertIn('rivet_profile_unknown',check(job(profile='unknown'))['issues'])
