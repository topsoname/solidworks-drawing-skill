"""Width is independent of the location relative to the nominal size."""
import unittest
from copy import deepcopy
from math import inf, nan

from dimension_evidence import check
from fit_standard import assess, limits, _CLEAR, STANDARD, complete
from fit_inverse import _zones


def verify(**kw):
    data=dict(id='seat',kind='fit_grade',nominal=25)
    data.update(kw)
    return check(data)


class WidthAndPosition(unittest.TestCase):
    def test_one_width_many_zones(self):
        for pair,code in [([0,.021],'H7'),([-.021,0],'h7'),([.04,.061],'E7'),([-.181,-.16],'b7')]:
            r=verify(grade='IT7',limits=pair)
            self.assertEqual(r['width_um'],21)
            self.assertEqual(r['issues'],[])
            self.assertNotIn('zone',r)
            r=verify(grade='IT7',limits=pair,designation=code)
            self.assertEqual(r['issues'],[])
            self.assertEqual('calculated_from' in r['zone'],code=='b7')
        r=verify(grade='IT7',sizes=[24.979,25],designation='H7')
        self.assertEqual(r['issues'],['limits_mismatch'])
        r=verify(grade='IT8',limits=[0,.021],designation='H7')
        self.assertEqual(r['issues'],['grade_designation_conflict','width_mismatch'])
        self.assertEqual(verify(grade='IT7',limits=[0,.02101])['issues'],['width_mismatch'])
        self.assertIsNone(verify(limits=[0,.023])['width_grade'])

    def test_boundaries_units_and_half_microns(self):
        for n,g,w in [(.2,'IT01',.3),(3,'IT0',.5),(10,'IT2',1.5),
                      (30.001,'IT12',250),(120,'IT13',540),(500,'IT1',8),
                      (500.001,'IT1',9),(2000,'IT17',15000),(3150,'IT18',33000)]:
            row=verify(nominal=n,grade=g,limits=[0,w/1000])
            self.assertEqual(row['expected_width_um'],w)
            self.assertEqual(row['width_grade'],g)
            self.assertEqual(row['issues'],[])
        self.assertEqual(verify(designation='JS7',sizes=[24.9895,25.0105])['issues'],[])

    def test_sanity_all_table_rows(self):
        from fit_grade import _range
        for n in range(1,3151):
            lo,hi,row=_range(n)
            self.assertTrue(lo<n<=hi)
            self.assertEqual(len(row),20 if n<=500 else 18)
            self.assertEqual(list(row.values()),sorted(set(row.values())))

    def test_explicit_new_positions_do_not_extend_inverse_search(self):
        for n,code,pair in [(8,'cd6',[-.065,-.056]),(40,'C8',[.120,.159]),
                            (40.1,'C8',[.130,.169]),(45,'EF8',[.035,.074]),
                            (50,'fg7',[-.040,-.015]),(155,'B9',[.28,.38]),
                            (500,'a9',[-1.805,-1.65])]:
            self.assertEqual(limits(n,code),pair)
        for h,rows in zip([True,False],_zones(23)):
            self.assertFalse(any(code.rstrip('0123456789').lower() in _CLEAR for code,_,_ in rows))
        self.assertEqual(assess(24,'CD7/h6')['clearance'],[.085,.119])
        for n,c in [(8,'CD6'),(7,'FG8'),(3,'B8'),(25,'c8')]:
            data=assess(n,c)
            self.assertNotIn('calculated_from',data.get('hole') or data['shaft'])
        self.assertEqual(assess(12,'EF6')['hole']['calculated_from'],'GB/T 1800.1-2020')

    def test_every_clearance_step(self):
        for letter,(stops,v) in _CLEAR.items():
            self.assertEqual(len(stops),len(v))
            for n,q in zip(stops,v):
                code=letter.upper()+'7'
                a,b=limits(n,code)
                self.assertEqual(limits(n,letter+'7'),[-b,-a])
                self.assertEqual(a,q/1000)
                row=assess(n,code)
                self.assertEqual(row['through'],n)
                self.assertEqual(limits((row['over']+n)/2,code),[a,b])

    def test_small_step_ambiguity_is_not_rounded_away(self):
        r=dict(standard=STANDARD,pair=dict(nominal=40,hole=dict(fit='C8'),shaft=dict(fit='h6')))
        prev=deepcopy(r)
        with self.assertRaises(ValueError):complete(r,40.0001)
        self.assertEqual(r,prev)
        self.assertEqual(complete(r,40)['pair']['hole']['limits'],[.12,.159])

    def test_difference_between_band_position_and_systematic_width_error(self):
        values={'symmetric':dict(sizes=[59.905,60.095]),
                'right_width_error':dict(limits=[0.,.19])}
        r=verify(nominal=60,designation='js6',alternatives=values,readings=[60])
        self.assertEqual(r['common_width_factor'],10)
        self.assertEqual(r['issues'],['no_matching_limits'])
        self.assertEqual(r['alternatives']['symmetric']['deviation_factor'],10)
        self.assertNotIn('deviation_factor',r['alternatives']['right_width_error'])
        self.assertTrue(r['readings_held'])
        self.assertNotIn('readings',r)
        values['correct']=dict(limits=[-.0095,.0095])
        values['offset']=dict(limits=[-.019,0.])
        r=verify(nominal=60,designation='js6',alternatives=values)
        self.assertEqual(r['matches'],['correct'])
        self.assertNotIn('common_width_factor',r)
        self.assertFalse(r['issues'])
        g=verify(nominal=60,grade='IT6',alternatives=values)
        self.assertEqual(g['issues'],['multiple_matching_limits'])
        self.assertEqual(g['matches'],['correct','offset'])
        self.assertEqual(g['compared'],'width')
        self.assertNotIn('deviation_factor',g['alternatives']['symmetric'])

    def test_separate_decimal_place_from_position_and_reading(self):
        for factor in (.001,.01,.1,10,100,1000):
            r=verify(limits=[0,round(.021*factor,8)],designation='H7')
            self.assertEqual(r['deviation_factor'],factor)
        r=verify(limits=[-.21,0],designation='H7')
        self.assertEqual(r['width_factor'],10)
        self.assertNotIn('deviation_factor',r)
        self.assertNotIn('width_factor',verify(limits=[0,.210001],designation='H7'))
        r=verify(sizes=[24.955,24.985],readings=[24.954,24.955,24.960,24.985,24.986])
        self.assertEqual([x['relation'] for x in r['readings']],['below']+3*['inside']+['above'])
        self.assertEqual([x['offset_mm'] for x in r['readings']],[-.001,0,0,0,.001])
        self.assertEqual([x['boundary'] for x in r['readings']],[False,True,False,True,False])
        source=dict(standard=STANDARD,fit='H7',limits=[0,.21])
        copy=deepcopy(source)
        with self.assertRaisesRegex(ValueError,'10 倍'):complete(source,25)
        self.assertEqual(source,copy)
        for kw in (dict(readings=[20]),dict(limits=[0,.021],readings=[True]),
                   dict(alternatives={'k':{},'l':{}}),dict(sizes=[25,26],alternatives={})):
            with self.assertRaises(ValueError):verify(grade='IT7',**kw)

    def test_reject_unknown_scope_and_mixed_signals(self):
        for d in [dict(nominal=500.001,grade='IT01'),dict(nominal=0,grade='IT7'),
                  dict(nominal=3150.1,grade='IT7'),dict(grade=7),dict(grade='IT07'),
                  dict(limits=[0,True]),dict(sizes=[-1,2]),dict(nominal=inf,grade='IT1'),
                  dict(limits=[nan,.2]),dict(sizes=[23,24],limits=[-2,-1]),{},
                  dict(designation='H7/h6'),dict(designation='Cd7'),dict(designation='ZD7'),
                  dict(designation='EF7',nominal=50.01)]:
            with self.subTest(d=d),self.assertRaises(ValueError):verify(**d)
