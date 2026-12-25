from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest

from practice_review import first, grade, _remember_shapes
from dimension_evidence import check
from projection_frame import AXES,basis,dot
from projection_pair import compare_source, family, evaluate


def example():
    return dict(given={'F':dict(vertices=[[0,0],[12,0],[12,8],[9,8],[9,4],[0,4]]),
                       'U':dict(trace=[[0,4],[12,-4]])},target='L')


def attempt(n,spec):
    return dict(id=n,kind='view',question='project '+n,mode='unseen',answer='A',
                figure='file'+n,projection_pair=spec)


class Transfer(unittest.TestCase):
    def test_notch_is_not_mirrored_by_an_unrelated_key(self):
        data=example()
        key=deepcopy(data['given'])
        key['U']['trace']=[[0,-4],[12,4]]
        out=check(dict(id='face',kind='projection_pair',key_given=key,**data))
        self.assertEqual(out['projection'],[(-4,0),(4,0),(4,8),(2,8),(2,4),(-4,4)])
        self.assertEqual(out['issues'],['changed_given'])
        self.assertEqual(out['key_source']['reason'],'opposite_trace_slope')
        self.assertNotEqual(family(data),family(dict(data,given=key)))
        self.assertEqual(evaluate(dict(data,target='R'))['projection'],[(-u,v) for u,v in out['projection']])
        self.assertFalse(evaluate(dict(data,shown=out['projection'][::-1]))['issues'])
        shifted=[(x+7,y) for x,y in out['projection']]
        self.assertEqual(evaluate(dict(data,shown=shifted))['comparison']['reason'],'unregistered_answer')
        self.assertIn('changed_projection',evaluate(dict(data,shown=[(-u,v) for u,v in out['projection']]))['issues'])

    def test_archive_ignores_translation_scale_and_ring_order(self):
        a=example()
        b=example()
        for group in b['given'].values():
            for key,xy in group.items():
                group[key]=[[2*x+7,2*y-4] for x,y in reversed(xy)]
        self.assertEqual(family(a),family(b))
        self.assertTrue(compare_source(a,b['given'])['matches'])
        one,two=first([attempt('first',a)]),first([attempt('second',b)])
        keys={i:dict(answer='A',key_given=a['given']) for i in ('first','second')}
        self.assertEqual(grade([one,two],keys)['counts']['view']['fresh'],1)
        with TemporaryDirectory() as directory:
            _remember_shapes(one,directory,True)
            _remember_shapes(two,directory)
            self.assertEqual(two['attempts'][0]['mode'],'repeat')
            self.assertEqual(grade([two],{'second':keys['second']})['counts']['view']['fresh'],0)

    def test_a_changed_given_blocks_even_an_accidental_match(self):
        a=example()
        b=deepcopy(a['given'])
        b['U']['trace']=[[0,-4],[12,4]]
        packet=first([attempt('quiz',a)])
        rec=grade([packet],{'quiz':dict(answer='A',key_given=b)})
        self.assertEqual(rec['counts']['view']['unresolved'],1)
        self.assertEqual(rec['results'][0]['input_check']['views'],['U'])
        with self.assertRaises(ValueError):first([attempt('x',dict(a,key_given=b))])
        with self.assertRaises(ValueError):grade([first([dict(id='q',mode='unseen',kind='item',question='x',answer=1)])],
                                                    {'q':dict(answer=1,key_given=b)})

    def test_segment_transfers_with_same_fraction_in_all_views(self):
        got=evaluate(dict(given={'U':dict(vertices=[[0,4],[5,-1]]),
                                'F':dict(vertices=[[0,-7],[5,3]])},
                          target='L',divide=[3,2]))
        self.assertEqual(got['division']['points'],{'L':(-1,-1),'F':(3,-1),'U':(3,1)})
        self.assertEqual(got['projection'],[(-4,-7),(1,3)])

    def test_any_two_axis_directions(self):
        def proj(k,p):
            return tuple(dot(p,r) for r in basis(k)[:2])
        pts=[[5,3,7],[1,-1,1],[-4,6,0]]
        for a in AXES:
            for b in AXES:
                for target in AXES:
                    if len({abs(AXES[k][-1]) for k in (a,b,target)})<3:continue
                    spec={k:dict(vertices=[proj(k,p) for p in pts]) for k in (a,b)}
                    result=evaluate(dict(given=spec,target=target))
                    self.assertFalse(result['issues'])
                    self.assertEqual(result['projection'],[proj(target,p) for p in pts])

    def test_ambiguity_and_misregistration(self):
        for q,issue in [([[1,-3],[12,4]],'trace_span_conflict'),([[2,2],[2,5]],'unresolved_trace')]:
            data=example()
            data['given']['U']['trace']=q
            self.assertIn(issue,evaluate(data)['issues'])
        with self.assertRaises(ValueError):evaluate(dict(example(),target='D'))
        with self.assertRaises(ValueError):evaluate(dict(example(),divide=[1,2]))
        data=dict(target='L',given={'F':dict(vertices=[[0,0],[4,4]]),'U':dict(vertices=[[0,0],[5,2]])})
        self.assertIn('unregistered_projectors',evaluate(data)['issues'])
        result=grade([first([attempt('q',data)])],{'q':dict(answer='A')})
        self.assertEqual(result['counts']['view']['unresolved'],1)
