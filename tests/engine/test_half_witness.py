from unittest import TestCase

from dimension_evidence import check


def feature():
    return dict(id='slot',kind='witness_chain',direction=[1,0],epsilon=.1,
        stations={'a':[5,0],'b':[16,0],'m':[39,0],'c':[61,0],'d':[75,0]},
        links=[dict(key='body',value=63,known=['a','d']),
               dict(key='ledge',value=9.5,tips=[[5,13],[16,13]],limits=[-.1,.2])],
        half_view=dict(center='m',pairs=[['d','a'],['b','c']]),
        tips=[[[16,32],[20,31.4],[20,32.6]]],tail=[42,32])


class HalfView(TestCase):
    def test_full_width_from_two_sides_of_a_confirmed_shoulder(self):
        for direction in [[1,0],[-1,0]]:
            item=dict(feature(),direction=direction)
            r=check(item)
            self.assertEqual(r['issues'],[])
            self.assertEqual(r['terms'],dict(body=1,ledge=-2))
            self.assertEqual(r['expected'],44)
            self.assertTrue(r['nominal_only'])
            self.assertNotIn('path_mm',r)
            self.assertEqual(r['attachments']['?']['opposite'],'c')
            self.assertEqual(check(dict(item,compare=22))['issues'],['reference_conflict'])

    def test_center_location_is_not_a_full_dimension(self):
        obj=feature()
        del obj['tail']
        r=check(dict(obj,tips=[[16,8],[39,8]]))
        self.assertEqual(r['expected'],22)
        self.assertEqual(r['terms'],dict(body=.5,ledge=-1))

    def test_one_arrow_as_a_known_link_and_real_break(self):
        obj=feature()
        obj['links'][0]=dict(key='body',value=63,tips=[[75,2]],tail=[33,2],break_at=[35,13])
        self.assertEqual(check(obj)['expected'],44)
        self.assertEqual(check(dict(obj,break_at=[43,11]))['issues'],['tail_short'])
        self.assertIn('wrong_break_side',check(dict(obj,break_at=[36,10]))['issues'])
        self.assertEqual(check(dict(obj,tips=[[61,4]],tail=[32,4]))['expected'],44)

    def test_require_actual_evidence(self):
        obj=feature()
        for kw,reason in [(dict(tail=[39,32]),'tail_short'),(dict(tail=[61,32]),'tail_at_witness'),
                          (dict(tail=[42,12]),'off_axis_tail'),(dict(tips=[[39,32]]),'unpaired_tip'),
                          (dict(tips=[[19,32]]),'unsupported_tip'),(dict(targets=['m','b']),'target_mismatch'),
                          (dict(half_view=dict(center='m',pairs=[['a','c'],['b','d']])),'symmetry_order')]:
            r=check(dict(obj,**kw))
            self.assertIn(reason,r['issues'])
            self.assertNotIn('expected',r)
        del obj['half_view']
        self.assertEqual(check(obj)['issues'],['confirm_half_view'])

    def test_inconsistent_sides_missing_reference_or_inverted_width(self):
        obj=feature()
        obj['links'].append(dict(key='far',known=['c','d'],value=8))
        self.assertEqual(check(obj)['issues'],['symmetry_conflict'])
        self.assertNotIn('expected',check(obj))
        obj=feature()
        obj['links'][0]['reference']=True
        self.assertNotIn('expected',check(obj))
        obj=feature()
        obj['links'][0]['value']=15
        self.assertIn('contradictory_order',check(obj)['issues'])

    def test_a_single_value_can_be_derived_only_from_a_real_midpoint(self):
        obj=feature()
        obj['links']=[dict(key='near',value=6.125,tips=[[16,11],[39,11]])]
        self.assertEqual(check(obj)['expected'],12.25)
        obj['links'][0].update(tips=[[5,11],[39,11]])
        self.assertIn('missing_control',check(obj)['issues'])
