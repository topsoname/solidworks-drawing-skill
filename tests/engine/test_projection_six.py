import unittest
from xml.etree import ElementTree as ET
from projection_six import solve
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
except ImportError:BRepPrimAPI_MakeBox=None


def loop(vertices):
    return list(zip(vertices,vertices[1:]+vertices[:1]))


def rect(w,h):
    return loop([(1,5),(1+w,5),(1+w,5+h),(1,5+h)])


def sample():
    front=[(0,0),(30,0),(30,20),(10,20),(10,40),(0,40)]
    bank=dict(a=loop(front),b=loop([(53-x,11+y)for x,y in front]),c=rect(50,40),
              d=rect(50,40)+[((1,25),(51,25))],e=rect(30,50)+[((11,5),(11,55))],f=rect(30,50))
    return dict(options=bank,method='first',fixed=dict(F='a',U='e'))


class Input(unittest.TestCase):
    def test_six_complete_positive_labels_and_no_duplicate_anchors(self):
        for args in (dict(fixed=dict(L='a',F='a')),dict(fixed=dict(B='7')),
                     dict(options={}),dict(method=None),dict(chosen='e')):
            with self.assertRaises(ValueError):solve(dict(sample(),**args))
        q=sample()
        q['options']['a']={'visible':q['options']['a'],'hidden':[]}
        with self.assertRaises(ValueError):solve(q)


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class BackViews(unittest.TestCase):
    def test_symmetric_step_visible_on_right_and_top_only(self):
        r,ink=solve(sample(),sheet=True)
        ET.fromstring(ink)
        self.assertIn('六面视图',ink)
        self.assertFalse(r['complete'])
        self.assertEqual(r['state'],'conditional')
        self.assertEqual(len(r['solutions']),1)
        q=r['solutions'][0]
        self.assertEqual(q['labels'],dict(zip('FBLRUD','abcdef')))
        self.assertAlmostEqual(q['volume_mm3'],40000.)
        self.assertEqual({v for v,ls in q['hidden'].items()if ls},{'L','D'})
        self.assertEqual(q['hidden']['D'],[((10.,-50.),(10.,0.))])
        self.assertEqual(q['hidden']['L'],[((-50.,20.),(0.,20.))])

    def test_complete_projection_not_just_equal_silhouettes(self):
        q=sample()
        q['fixed']=dict(zip('FBLRUD','abcdef'))
        q['options']['d'][-1]=((1,29),(51,29))
        r,ink=solve(q,sheet=True)
        self.assertEqual(r['state'],'review')
        self.assertIsNone(ink)

    def test_all_equal_labels_are_separate_permutations_of_one_geometry(self):
        q=dict(options={k:rect(23,23)for k in 'ABCDEF'})
        r,_=solve(q)
        self.assertEqual(len(r['solutions']),720)
        self.assertEqual(r['stats']['evaluated'],1)
        self.assertEqual(len(r['alternatives']),6)

    def test_wedge_when_silhouettes_have_no_internal_creases(self):
        f=[(0,0),(30,0),(0,40)]
        q=sample()
        q['options'].update(a=loop(f),b=loop([(30-x,y)for x,y in f]),
                            d=rect(50,40),e=rect(30,50))
        q['fixed']=dict(zip('FBLRUD','abcdef'))
        r,_=solve(q)
        self.assertEqual(len(r['solutions']),1)
        self.assertAlmostEqual(r['solutions'][0]['volume_mm3'],30000.)
