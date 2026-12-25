"""Different turned blanks. No reference parts or persisted face ordinals."""
from math import pi, sqrt
from random import Random
from unittest import TestCase
from process_facets import _faces
from process_meridian import _rings, Edge
from process_rough_contour import minimum_wall, separation, trace
from rough_profile_cases import solid, twin, blind, sleeve


class NativeProfile(TestCase):
    def test_no_imaginary_axis_edge_on_a_solid_rod(self):
        stock=solid([(0,0),(0,7),(12,7),(12,0)])
        value=trace(stock)
        self.assertFalse(value['through'] or value['has_internal'])
        self.assertEqual(len(value['profile']),3)
        self.assertEqual(value['max_diameter'],14)
        self.assertAlmostEqual(value['volume_mm3'],pi*49*12)
        self.assertEqual(value['axial_limits'],[0,12])
        ids=_faces(stock['faces'])
        with self.assertRaises(ValueError):
            _rings(stock['section_rings'],{ids[f['j']]:f for f in stock['faces']})

    def test_twin_shoulder(self):
        profile=trace(twin())
        self.assertFalse(profile['through'])
        self.assertEqual([s['span'] for s in profile['segments']],[14,14,42])
        self.assertEqual([s['straight_length'] for s in profile['segments']],[12,14,40])
        self.assertAlmostEqual(separation(profile,2,6),14+2*7+pi,places=6)
        self.assertGreater(separation(profile,0,8),70)
        self.assertEqual(profile['max_diameter'],58)

    def test_stepped_bore_with_entry_chamfer_and_root(self):
        value=trace(sleeve())
        self.assertTrue(value['has_internal'] and value['through'])
        _,recess,bore=value['segments']
        self.assertEqual(bore['function'],'main_bore')
        self.assertEqual(bore['diameter'],20)
        self.assertEqual(recess['mouth'],36)
        self.assertEqual(recess['depth'],8)
        self.assertEqual(recess['straight_length'],4)
        self.assertEqual(recess['diameter'],28)
        self.assertAlmostEqual(separation(value,7,0),19)

    def test_solid_blind_end(self):
        profile=trace(blind())
        self.assertFalse(profile['through'])
        self.assertTrue(profile['has_internal'])
        item,=[s for s in profile['segments'] if s['side']=='inner']
        self.assertEqual((item['function'],item['mouth'],item['depth'],item['straight_length']),
                         ('end_recess',0,11,9))
        self.assertAlmostEqual(profile['minimum_radial_wall']['thickness'],4)

    def test_back_to_back_different_blind_depths(self):
        profile=trace(solid([(6,0),(6,6),(1,6),(1,14),(20,14),(20,7),(12,7),(12,0)]))
        self.assertFalse(profile['through'])
        self.assertEqual([(v['mouth'],v['depth'],v['diameter']) for v in profile['segments']
                          if v['side']=='inner'],[(1,5,12),(20,8,14)])

    def test_rotations_translations_and_permutations(self):
        rnd=Random(52)
        for factory in (sleeve,blind,twin):
            base=trace(factory())
            for axis in range(3):
                for _ in range(7):
                    shift=[rnd.randrange(-57,69) for i in range(3)]
                    sample=factory(axis=axis,offset=shift)
                    rnd.shuffle(sample['faces'])
                    rnd.shuffle(sample['section_rings']['edges'])
                    for edge in sample['section_rings']['edges']:
                        if rnd.randrange(2):
                            edge['supports'].reverse()
                    result=trace(sample)
                    self.assertEqual(result['axis'],axis)
                    self.assertEqual(result['axial_limits'],[v+shift[axis] for v in base['axial_limits']])
                    self.assertAlmostEqual(result['area_mm2'],base['area_mm2'],places=6)
                    self.assertEqual([v['span'] for v in result['segments']],
                                     [v['span'] for v in base['segments']])
                    self.assertEqual(result['through'],base['through'])

    def test_analytical_minimum_inside_quadrant(self):
        inner=Edge('bore',(0,10),(4,14))
        outer=Edge('root',(0,16),(4,20),(0,20))
        result=minimum_wall([inner],[outer])
        self.assertAlmostEqual(result['station'],sqrt(8),places=5)
        self.assertAlmostEqual(result['thickness'],10-sqrt(32),places=5)
        with self.assertRaises(ValueError):
            minimum_wall([Edge('bore',(0,15),(4,19))],[outer])

    def test_two_curved_walls(self):
        inner=Edge('a',(0,10),(4,14),(4,10))
        outer=Edge('b',(0,16),(4,20),(0,20))
        result=minimum_wall([inner],[outer])
        self.assertEqual(result['station'],2)
        self.assertAlmostEqual(result['thickness'],10-2*sqrt(12),places=5)

    def test_reject_untrusted_physical_geometry(self):
        for what in ('area_mm2','volume_mm3'):
            report=blind()
            report['section_rings'][what]*=1.0001
            with self.assertRaises(ValueError):
                trace(report)
        for key,val in [('sweep',359.99),('circumference_mm',1),('diameter',1),
                        ('normal',[.2,.1,0]),('center',[11,.004,0]),('faces','other')]:
            report=blind()
            report['section_rings']['edges'][0][key]=val
            with self.assertRaises(ValueError,msg=key):
                trace(report)

    def test_missing_or_wrong_adjacency(self):
        report=blind()
        rows=report['section_rings']['edges']
        rows[0]['supports'],rows[1]['supports']=rows[1]['supports'],rows[0]['supports']
        rows[0]['faces'],rows[1]['faces']=rows[1]['faces'],rows[0]['faces']
        with self.assertRaises(ValueError):
            trace(report)
        report=sleeve()
        report['section_rings']['edges'].pop()
        with self.assertRaises(ValueError):
            trace(report)

    def test_tangent_and_normal_checks(self):
        invalid=solid([(0,0),(0,20),(12,20),(14,22),(14,29),(25,29),(25,0)],
                      {2:(14,20)})
        with self.assertRaises(ValueError):
            trace(invalid)
        sample=blind()
        sample['solid_count']=True
        with self.assertRaises(ValueError):
            trace(sample)

    def test_degenerate_plane_has_no_exterior(self):
        with self.assertRaises(ValueError):
            trace(solid([(0,0),(0,10),(0,12),(0,0)]))
