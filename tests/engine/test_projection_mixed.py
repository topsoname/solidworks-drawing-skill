"""Check possible/mandatory matches without turning a tie into a drawing decision."""
from itertools import product
from unittest import TestCase

from dimension_evidence import check
from pairing_graph import solve


class Associations(TestCase):
    def test_every_small_graph_including_shortages(self):
        # An independent exhaustive oracle for short rows, not a training set.
        for n,m in ((0,1),(1,0),(3,2),(2,3),(3,3)):
            choices={k for k in product(range(-1,m),repeat=n)
                     if len(set(k)-{-1})==sum(i>=0 for i in k)}
            for index in range(1<<(m*n)):
                allowed={i:[j for j in range(m) if index&(1<<(i*m+j))] for i in range(n)}
                valid=[a for a in choices if all(j<0 or j in allowed[i] for i,j in enumerate(a))]
                free=min(q.count(-1) for q in valid)
                maximal=[q for q in valid if q.count(-1)==free]
                out=solve(allowed,range(m))
                self.assertEqual(n-free,out['cardinality'])
                self.assertEqual(out['may_remain'],[j for j in range(m) if any(j not in q for q in maximal)])
                self.assertEqual(out['may_omit'],[i for i in range(n) if any(q[i]<0 for q in maximal)])
                for i in range(n):
                    vals={a[i] for a in maximal}
                    self.assertEqual(set(out['possible'][i]),vals-{-1})
                    self.assertEqual(out['fixed'].get(i,-1),next(iter(vals)) if len(vals)==1 else -1)

    def test_augmenting_path_reaches_last_socket(self):
        n=2000
        edges={i:[i,i+1] for i in range(n)}
        edges['last']=[0]
        solved=solve(edges,range(n+1))
        self.assertEqual(len(solved['fixed']),n+1)
        self.assertEqual(solved['fixed'][0],1)
        self.assertEqual(solved['fixed'][n-1],n)
        with self.assertRaises(ValueError):solve(edges,range(3))
        with self.assertRaises(ValueError):solve({},[0,0])


def box(z):return [[0,0,z],[2,0,z],[2,2,z],[0,2,z],[0,0,z]]


def sample():
    # One square with a groove on top, one with the same edge on the far side.
    contour=[[2,6],[6,6],[6,10],[2,10],[2,6]]
    crease=[[2,8],[6,8]]
    low=[box(0),box(5),[[0,1,0],[2,1,0]]]
    top=[box(0),box(5),[[0,1,5],[2,1,5]]]
    return dict(id='tray',kind='mixed_views',models=dict(deep=low,near=top),
                panels=dict(one=[contour,crease],two=[crease[::-1],contour[::-1]]),views=['U'])


class Views(TestCase):
    def test_complete_coverage_alone_does_not_decide_line_style(self):
        j=sample()
        res=check(j)
        self.assertEqual(res['matched'],2)
        self.assertIn('ambiguous_assignment',res['issues'])
        self.assertTrue(all(r['panel'] is None for r in res['rows']))
        j['visible_samples']={'one':[[[3,8],[4,8]]]}
        j['front_patches']={'deep':{'U':[box(5)[:-1]]}}
        res=check(j)
        self.assertFalse(res['issues'])
        self.assertEqual([r['panel'] for r in res['rows']],['two','one'])
        j['visible_samples']['one']=[[[3,6],[5,6]]]
        self.assertIn('ambiguous_assignment',check(j)['issues'])

    def test_reject_off_edge_proof(self):
        for wall in (box(0)[:-1],box(5)[:3]):
            with self.assertRaises(ValueError):
                check(dict(sample(),front_patches={'deep':{'U':[wall]}}))
        with self.assertRaises(ValueError):
            check(dict(sample(),front_patches={'near':{'U':[box(5)[:-1]]}}))
        with self.assertRaises(ValueError):check(dict(sample(),visible_samples={'one':[[[4,8],[4,9]]]}))

    def test_mixed_slots_and_true_aspect(self):
        m=sample()
        m['panels']['one'][0]=[[1,6],[6,6],[6,10],[1,10],[1,6]]
        r=check(m)
        self.assertEqual(r['matched'],1)
        self.assertEqual(r['unused_candidates'],['one'])
        self.assertTrue(all(e['may_omit'] for e in r['rows']))
        self.assertIn('incomplete_correspondence',r['issues'])
