"""Independent work dimensions and setup values have different feasible sets."""
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_chain import chain


def trial(**kw):
    args=dict(terms=[['u',1],['stock',-1]],solve='u',
              ranges={'stock':['12.3','12.5']},target=['4.1','4.4'],machining={})
    return chain(dict(args,**kw))


class WorkDimension(TestCase):
    def test_single_point_does_not_set_a_manufacturing_tolerance(self):
        data=trial(target=['4.1','4.3'])
        self.assertEqual(data['permitted'],['16.6','16.6'])
        self.assertTrue(data['feasible'])
        self.assertEqual(data['status'],'hold')
        self.assertEqual(data['machining']['code'],'single_value')
        self.assertFalse(data['machining']['usable'])

    def test_plain_inverse_distinguishes_point_and_collapsed_grid(self):
        raw=dict(terms=[['a',1],['b',-1]],solve='a',ranges={'b':[7.55,7.75]})
        closed=chain(dict(raw,target=[1.25,1.45]))
        self.assertTrue(closed['feasible'])
        self.assertEqual(closed['component_width'],'0')
        self.assertEqual(closed['width_notice']['code'],'single_value')
        snapped=chain(dict(raw,target=[1.24,1.46],increment='.1'))
        self.assertEqual((snapped['component_width'],snapped['display_width']),('0.02','0'))
        self.assertEqual(snapped['width_notice']['code'],'display_collapsed')
        self.assertTrue(snapped['feasible'])
        spread=chain(dict(raw,terms=[['a',-2],['b',-1]],target=[1.24,1.46]))
        self.assertEqual(spread['component_width'],'0.01')
        self.assertNotIn('width_notice',spread)
        self.assertNotIn('width_notice',trial(target=['4.1','4.3']))

    def test_different_limits_in_the_worked_source(self):
        evidence=dict(basis='worked source',target=['3.9','4.2'],component=['16.4','16.5'],
                      closed=['3.9','4.2'],meets_target=True)
        data=trial(target=['4.1','4.3'],reported=evidence)
        self.assertFalse(data['feasible'])
        self.assertFalse(data['reported']['givens_match'])
        self.assertEqual(data['reported']['lower_margin'],'-0.2')
        self.assertTrue(data['reported']['as_printed']['decision_matches'])
        self.assertEqual(data['machining']['code'],'single_value')

    def test_width_without_process_assumptions(self):
        result=trial()
        self.assertEqual(result['machining']['status'],'width_only')
        self.assertIsNone(result['machining']['usable'])
        self.assertEqual(result['machining']['available_width'],'0.1')

    def test_setting_can_be_unique_even_with_positive_spread(self):
        data=trial(machining=dict(error=['-0.06','0.04'],step='0.02',basis='test setup'))['machining']
        self.assertEqual(data['settings'],['16.66','16.66'])
        self.assertEqual(data['settings'],data['on_scale'])
        self.assertEqual(data['realized'],['16.6','16.7'])
        self.assertTrue(data['usable'])

    def test_display_resolution_is_not_the_machine_increment(self):
        args=dict(target=['4.08','4.32'])
        data=trial(**args,increment='.1')
        self.assertEqual(data['machining']['code'],'display_collapsed')
        useful=trial(**args,machining=dict(error=['-.01','.01'],step='.1'))
        self.assertEqual(useful['machining']['on_scale'],['16.6','16.6'])
        self.assertEqual(useful['machining']['realized'],['16.59','16.61'])
        gap=trial(**args,machining=dict(error=['-.01','.01'],step='.1',origin='.05'))
        self.assertEqual(gap['machining']['code'],'no_setting')

    def test_width_and_grid_failures_have_different_causes(self):
        short=trial(machining=dict(minimum_width='.11'))
        self.assertEqual(short['machining']['width_margin'],'-0.01')
        self.assertEqual(short['machining']['code'],'spread_too_large')
        exact=trial(machining=dict(minimum_width='.1'))
        self.assertEqual(exact['machining']['status'],'width_sufficient')
        empty=trial(target=['4.1','4.15'])
        self.assertEqual(empty['machining']['code'],'no_interval')
        gap=trial(target=['4.11','4.34'],increment='.1')
        self.assertEqual(gap['machining']['code'],'no_display_pair')

    def test_inverse_coefficient_affects_component_width(self):
        result=trial(terms=[['u',-2],['stock',1]])
        self.assertEqual(result['machining']['markable_width'],'0.05')
        self.assertEqual(result['machining']['markable'],['4.05','4.1'])
        lower,upper=map(Fraction,result['machining']['markable'])
        self.assertEqual(Fraction('12.3')-2*upper,Fraction('4.1'))
        self.assertEqual(Fraction('12.5')-2*lower,Fraction('4.4'))

    def test_signed_work_steps_by_enumeration(self):
        # Work directly in tenths in the independent oracle. Test both sides
        # of zero, asymmetric error, non-unit inverse and shifted dial zero.
        for coeff,shift,pitch,(a,b) in product((-2,-1,1,2),(-2,0,1),(1,3,4),[(-2,1),(0,3),(-1,6)]):
            options=[q for q in range(-35,36) if (q-shift)%pitch==0 and
                     all(-7<=coeff*(q+e)+r<=9 for e in (a,b) for r in (3,6))]
            row=trial(terms=[['u',coeff],['stock',1]],ranges={'stock':[.3,.6]},
                      target=[-.7,.9],machining=dict(error=[a/10,b/10],step=pitch/10,origin=shift/10))
            work=row['machining']
            self.assertEqual(bool(options),work['usable'])
            if options:
                self.assertEqual([Fraction(x)*10 for x in work['on_scale']],[min(options),max(options)])

    def test_invalid_or_mixed_instructions(self):
        for bad in (dict(error=[0,0]),dict(minimum_width=-1),dict(unknown=0),
                    dict(step=1),dict(error=[0,1],origin=1),
                    dict(error=[0,1],minimum_width=.2),dict(basis='')):
            with self.assertRaises(ValueError):
                trial(machining=bad)
        with self.assertRaises(ValueError):
            chain(dict(ranges={'u':[1,2]},terms=[['u',1]],machining={}))
