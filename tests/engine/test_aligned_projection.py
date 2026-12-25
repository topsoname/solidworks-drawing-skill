import unittest
from math import sqrt
from aligned_projection import evaluate
from dimension_evidence import check


def sample():
    return dict(kind='aligned_projection',id='pair',parent='F',view='L',centre=[5,3],section=True,
                legs={'top':dict(point=[-25,43],arrow=[4,3]),'base':dict(point=[5,-47],arrow=[1,0])},
                features={'port':dict(leg='top',point=[-13,27],role='bore'),
                    'brace':dict(leg='base',point=[5,-29],role='longitudinal_rib'),
                    'disk':dict(leg='base',point=[5,-42],role='web'),
                    'back':dict(point=[29,21])})


class Aligned(unittest.TestCase):
    def test_rotate_only_related_geometry(self):
        r=check(sample())
        self.assertTrue(r['usable'])
        self.assertEqual(r['axis'],'y')
        a=r['features']
        self.assertAlmostEqual(a['port']['station_mm'],30)
        self.assertEqual(a['port']['projected_mm'],24)
        self.assertEqual(a['back']['station_mm'],18)
        self.assertTrue(a['back']['background'])
        self.assertEqual(a['brace']['station_mm'],-32)
        self.assertFalse(a['port']['hatched'] or a['brace']['hatched'])
        self.assertTrue(a['disk']['hatched'])
        self.assertAlmostEqual(r['legs']['top']['rotation_deg'],-36.86989764584)

    def test_other_observer_inverts_both_arrows(self):
        j=sample()
        j['view']='R'
        self.assertFalse(check(j)['usable'])
        for leg in j['legs'].values():
            leg['arrow']=[-c for c in leg['arrow']]
        r=check(j)
        self.assertTrue(r['usable'])
        self.assertEqual(r['features']['port']['station_mm'],30)

    def test_reverse_one_arrow_or_skew_it(self):
        j=sample()
        j['legs']['top']['arrow']=[-4,-3]
        r=check(j)
        self.assertIn('legs_on_same_half',r['issues'])
        self.assertIn('check_arrow_sense:top',r['issues'])
        j['legs']['top']['arrow']=[4,2.9]
        self.assertIn('arrow_not_normal:top',check(j)['issues'])

    def test_observation_does_not_set_station(self):
        j=sample()
        j['features']['port']['shown_mm']=24
        j['features']['brace']['hatched']=True
        self.assertEqual(check(j)['issues'],['station:port','lining:brace'])
        j['features']['port']['point']=[-12,26]
        self.assertIn('feature_off_leg:port',check(j)['issues'])

    def test_turn_an_arm_with_offset_edge(self):
        j=sample()
        j.update(section=False,view='U',legs=dict(link=dict(point=[35,-27])),
                 features=dict(eye=dict(leg='link',point=[25,-17]),
                               edge=dict(leg='link',point=[27,-15]),
                               static=dict(point=[-7,-8])))
        r=check(j)
        self.assertEqual(r['axis'],'x')
        self.assertEqual(r['legs']['link']['rotation_deg'],45.)
        self.assertAlmostEqual(r['features']['eye']['station_mm'],20*sqrt(2))
        self.assertAlmostEqual(r['features']['edge']['station_mm'],20*sqrt(2))
        self.assertEqual(r['features']['static']['station_mm'],-12)
        j['legs']['link']['point']=[5,17]
        self.assertIn('select_turn_side:link',check(j)['issues'])
        with self.assertRaises(ValueError):evaluate(dict(j,view='B'))
