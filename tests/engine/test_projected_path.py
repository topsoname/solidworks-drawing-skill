import unittest
from dimension_evidence import check


def example():
    # Two 3-4-5 right triangles fold in different planes.
    return dict(id='sum',kind='projected_path',measure_print=True,order=['A','B','C'],
                axis=[[0,0],[10,0]],points={
        'A':dict(front=[0,0],plan=[0,0]),
        'B':dict(front=[3,4],plan=[3,0]),'C':dict(front=[6,4],plan=[6,-4])},
        coordinate_error=.000001,paper_mm_per_unit=1.,scale='1:2500',output_unit='m')


class BrokenLine(unittest.TestCase):
    def test_sum_true_lengths_before_rounding_and_conversion(self):
        e=example()
        r=check(e)
        self.assertEqual(r['paper_true_segments_mm'],[5.,5.])
        self.assertEqual(r['exercise_value'],25.)
        self.assertFalse(r['issues'])
        self.assertEqual(check(dict(e,scale='2 cm ∶ 50 m'))['exercise_value'],25.)
        self.assertEqual(check(dict(e,scale='2mm:5m',output_unit='cm'))['exercise_value'],2500.)

    def test_incomplete_and_unsupported_units(self):
        info=check(dict(example(),scale='1:800cm'))
        self.assertNotIn('exercise_value',info)
        self.assertIn('incomplete_scale_units',info['issues'])
        self.assertEqual([v['length']for v in info['readings']],[8.,80.])
        self.assertEqual(info['readings'][1]['ratio'],[1,8000])
        self.assertEqual(check(dict(example(),scale='1mm:800cm'))['exercise_value'],80.)
        for args in (dict(scale='1:0'),dict(scale='1:300m²'),dict(answer=8),
                     dict(measure_print=False),dict(order=['C','A']),dict(output_unit='m²')):
            with self.assertRaises(ValueError):check(dict(example(),**args))

    def test_paper_precision_and_path_continuity(self):
        r=check(dict(example(),coordinate_error=.015))
        self.assertNotIn('exercise_value',r)
        self.assertIn('print_rounding_uncertain',r['issues'])
        obj=example()
        obj['points']['B']['plan'][0]+=1
        self.assertEqual(check(obj)['readings'],[])
        obj=example()
        obj['points']['B']['plan'][0]=3
        obj['points']['B']['front'][1]=.0000001
        self.assertAlmostEqual(check(obj)['paper_true_segments_mm'][0],3.)
        self.assertIn('unresolved_station',check(dict(obj,coordinate_error=1))['issues'])
