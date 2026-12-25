import json,unittest
from copy import deepcopy
from xml.etree import ElementTree as ET
from projection_sets import solve,_distinct,_pair
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
except ImportError:BRepPrimAPI_MakeBox=None


def rect(w,h,diagonal=0):
    a=(0,0)
    b=(w,0)
    c=(w,h)
    d=(0,h)
    segments=[(a,b),(b,c),(c,d),(d,a)]
    if diagonal:segments.append((a,c) if diagonal>0 else (b,d))
    return dict(visible=segments,hidden=[])


def sample():
    views=dict(F=rect(53,27,1),R=rect(31,27,1))
    return dict(sets={'left & right':dict(views,U=rect(53,31,1)),
                      '<other>':dict(views,U=rect(53,31,-1))},
                expect='one_invalid',method='third')


class Bounds(unittest.TestCase):
    def test_do_not_mix_answers_or_partial_ink_with_observations(self):
        for arg in (dict(answer='1'),dict(method='auto'),dict(expect='pick'),dict(sets={'':'-'})):
            with self.assertRaises(ValueError):solve(dict(sample(),**arg))
        q=sample()
        for row in q['sets'].values():row['F'].pop('hidden',None)
        r,ink=solve(q,sheet=True)
        self.assertEqual(r['state'],'review')
        self.assertEqual(r['witnessed'],[])
        self.assertNotIn('hold',r)
        self.assertIsNone(ink)


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class Construction(unittest.TestCase):
    def test_counterexamples_suspend_forced_choice_but_never_silently_drop_a_grade(self):
        q=sample()
        old=deepcopy(q)
        r,s=solve(q,sheet=True)
        self.assertEqual(q,old)
        self.assertEqual(r['state'],'question_conflict')
        self.assertEqual(r['witnessed'],list(q['sets']))
        self.assertTrue(r['hold'])
        self.assertFalse(r['complete'])
        json.dumps(r,allow_nan=False)
        doc=ET.fromstring(s)
        ids=[a.get('id') for a in doc.iter() if a.get('id')]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertNotIn('<other>',s)
        self.assertIn('&lt;other&gt;',s)
        self.assertEqual(solve(dict(q,expect='one_valid'))[0]['state'],'question_conflict')
        self.assertEqual(solve(dict(q,expect='audit'))[0]['state'],'witnessed')

    def test_unresolved_direction_cannot_be_selected_by_elimination(self):
        q=sample()
        q['sets']['<other>']['R']=rect(37,27,1)
        r,s=solve(q)
        self.assertIsNone(s)
        self.assertEqual(r['review'],['<other>'])
        self.assertEqual(r['state'],'review')
        self.assertNotIn('hold',r)

    def test_equal_volume_and_different_material_and_no_false_delta(self):
        a=BRepPrimAPI_MakeBox(9,6,4).Shape()
        b=BRepPrimAPI_MakeBox(9,4,6).Shape()
        def row(m):return dict(shape=m,proof=dict(volume_mm3=216.))
        self.assertEqual(len(_distinct([row(a),row(a)])),1)
        self.assertEqual(len(_distinct([row(a),row(a),row(b)])),2)
        same,info=_pair([a,a],1.)
        self.assertEqual(info['distinct_visible_mm'],[0.,0.])
        different,info=_pair([a,b],1.)
        self.assertGreater(min(info['distinct_visible_mm']),0.)
        for s,_ in different:
            ET.fromstring(s)
            self.assertIn('class="difference"',s)
