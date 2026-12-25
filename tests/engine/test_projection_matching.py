import unittest
from xml.etree import ElementTree as ET
from itertools import product
from projection_matching import _assign,_transversals,solve
from view_envelope import prepare
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
except ImportError:BRepPrimAPI_MakeBox=None


def box(w,d,h):
    def frame(x,y):
        a,b,c,e=(0,0),(x,0),(x,y),(0,y)
        return dict(visible=[(a,b),(a,e),(e,c),(b,c)],hidden=[])
    return dict(F=frame(w,h),L=frame(-d,h),U=frame(w,d))


def pairs(a,b):
    return dict(method='first',banks={k:{'a':a[k],'b':b[k]} for k in a})


class Assignment(unittest.TestCase):
    def test_reuse_shared_views_without_counting_permutations_of_copies(self):
        from projection_matching import _shared_cover
        for sizes in ((1,1,4),(1,4,1),(4,1,1),(4,4,1),(1,4,4),(4,1,4)):
            ids=list(product(*map(range,sizes)))
            count,live,solutions=_shared_cover(sizes,ids,sizes.index(4))
            self.assertEqual(count,24 if sizes.count(4)==2 else 1)
            self.assertEqual(live,ids)
            for row in solutions:self.assertEqual(len(row),4)

    def test_shared_modes_cannot_silently_discard_an_unmatched_item(self):
        z=box(25,12,7)
        job=pairs(z,z)
        with self.assertRaises(ValueError):solve(dict(job,shared=['F']))
        del job['banks']['F']['b']
        for override in (dict(shared=['U']),dict(shared='F'),dict(shared=['F','F']),
                         dict(shared=['F'],styles={'a':'cabinet'})):
            with self.assertRaises(ValueError):solve(dict(job,**override))

    def test_prune_local_success_that_steals_another_views_only_partner(self):
        only=[(0,1,0),(1,0,1),(2,2,2)]
        n,live,examples=_assign([3]*3,only+[(0,0,0),(1,2,1),(2,2,2)])
        self.assertEqual((n,live,examples),(1,only,[only]))
        self.assertEqual(_assign([3]*3,only[1:]),(0,[],[]))

    def test_count_all_and_do_not_truncate_incidence_to_the_examples(self):
        triples=list(product(range(4),repeat=3))
        count,live,shown=_assign([4]*3,triples)
        self.assertEqual((count,live,len(shown)),(576,triples,2))

    def test_depth_compatibility_of_interiors_not_just_endpoints(self):
        a=box(40,20,30)
        a['L']['visible'].pop(1)
        a['L']['visible'].extend([((0,0),(-15,15)),((-15,15),(0,30))])
        a['U']['visible'].pop(2)
        a['U']['visible'].extend([((0,20),(20,5)),((20,5),(40,20))])
        self.assertTrue(_transversals(prepare(a,.001)[0],.001))
        a['F']['hidden'].append(((0,0),(40,30)))
        self.assertFalse(_transversals(prepare(a,.001)[0],.001))

    def test_reject_answer_hint_missing_input_and_symmetry_guess(self):
        for tweak in (dict(mirror='Y'),dict(answer=1),dict(mirror=['XYZ']),dict(epsilon=0)):
            with self.assertRaises(ValueError):solve(dict(pairs(box(20,60,10),box(11,30,40)),**tweak))
        q=pairs(box(20,60,10),box(11,30,40))
        q['banks']['L']['b'].pop('hidden')
        with self.assertRaises(ValueError):solve(q)
        q['banks']['L'].pop('b')
        with self.assertRaises(ValueError):solve(q)


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class Witnesses(unittest.TestCase):
    def test_shared_front_retains_the_variable_partner_labels(self):
        a=box(24,15,13)
        b=box(24,21,13)
        q=pairs(a,b)
        del q['banks']['F']['b']
        result,_=solve(dict(q,shared=['F']))
        self.assertEqual((result['cover_count'],result['group_by']),(1,'L'))
        self.assertEqual(result['choices']['b'],[dict(F='a',L='b',U='b')])

    def test_common_elevations_with_two_plans_keep_the_specified_axis_scales(self):
        m=box(42,13,16)
        q=pairs(m,m)
        for k in ('F','L'):del q['banks'][k]['b']
        result,ink=solve(dict(q,shared=['F','L'],styles={'a':'isometric','b':'cabinet'}),sheet=True)
        self.assertEqual((result['group_by'],result['cover_count'],result['evaluated']),('U',1,1))
        self.assertIn('正等轴测',ink)
        self.assertIn('斜二轴测',ink)
        ET.fromstring(ink)

    def test_identical_geometry_two_labels_and_one_search(self):
        q=pairs(box(21,16,7),box(21,16,7))
        q['banks']['U']['b']['visible'].reverse()
        result,ink=solve(dict(q,mirror=['Y']),sheet=True)
        self.assertEqual((result['state'],result['cover_count'],result['evaluated']),('ambiguous',4,1))
        self.assertEqual(result['alternatives'],['a','b'])
        self.assertEqual(len(result['choices']['a']),4)
        ET.fromstring(ink)

    def test_registration_and_non_solution(self):
        q=pairs(box(21,16,7),box(33,20,24))
        q['banks']['U']={k:q['banks']['U'][s]for k,s in zip('ab','ba')}
        result,_=solve(q)
        self.assertEqual(result['cover_count'],1)
        self.assertFalse(result['complete'])
        self.assertEqual(result['choices']['a'],[dict(F='a',L='a',U='b')])
        self.assertAlmostEqual(result['witnessed'][0]['volume_mm3'],21*16*7)
        q['banks']['U']['a']=box(41,25,24)['U']
        result,_=solve(q)
        self.assertEqual(result['state'],'review')
        self.assertEqual((result['examples'],len(result['witnessed'])),([],1))
