import unittest
from tempfile import TemporaryDirectory

from dimension_evidence import check
from drawing_scale import reduction
from turret_engine import choose_scale
from turret_scene import arrangement
import practice_review as practice


class DrawingScale(unittest.TestCase):
    def test_breakpoints(self):
        for required,den in [(.01,1),(1,1),(1.01,1.5),(1.25,1.5),(1.5,1.5),
                             (1.50001,2),(2.1,2.5),(4.1,5),(5.1,6),(7,10),
                             (10.01,15),(26,30),(56,60),(62,100)]:
            self.assertEqual(reduction(required),den)
        self.assertEqual(reduction(1.2,preferred_only=True),2)
        for x in (False,0,-1,21,float('inf')):
            with self.assertRaises(ValueError):reduction(x,20.)

    def test_native_layout_paths(self):
        self.assertEqual(choose_scale((325,10,200)),1.5)
        self.assertEqual(choose_scale((2860,10,80)),10)
        self.assertEqual(arrangement(dict(span=[154*7,52,70]),{})['denominator'],10)
        self.assertEqual(arrangement(dict(span=[154*12,52,70]),{})['denominator'],15)

    def test_dimension_never_tracks_the_paper_size(self):
        r=check(dict(kind='drawing_scale',id='V',scales=dict(a='1:5',b='4∶1',c='1：1',
                      d='8:1',e='1:1.5',f='1:60',g='25:1',h='1:200',i='1.5:1'),
                     find='reduction',actual_mm=23))
        self.assertEqual(r['matches'],['a','e','f','h'])
        self.assertTrue(all(o['label_mm']==23 for o in r['options'].values()))
        self.assertEqual(r['options']['a']['paper_mm'],4.6)
        self.assertEqual([r['options'][k]['series'][0] for k in 'abcdefghi'],list('pspossspo'))
        for v in ['0:1','1:0','1/2','-2:1','1:1:1','2:1 mm',None]:
            with self.assertRaises(ValueError):check(dict(kind='drawing_scale',id='v',
                scales=dict(a=v),find='enlargement'))

    def test_contradictory_solution_and_repeat_order(self):
        item=dict(id='A',kind='item',mode='unseen',question='which scale enlarges?',
                  scale_task=dict(scales={'a':'1:10','b':'1:5','c':'1:2','d':'2:1'},
                                  find='enlargement'),answer='d')
        first=practice.first([item])
        r=practice.grade([first],{'A':dict(answer='a')})['results'][0]
        self.assertEqual((r['status'],r['holds'][0][1]),('unresolved','scale_key_conflict'))
        self.assertEqual(practice.grade([first],{'A':dict(answer='d')})['results'][0]['status'],'correct')
        other=dict(item,id='B',answer='a',question='pick a magnification',
                   scale_task=dict(find='enlargement',scales={'a':'4:2','b':'1:10','c':'1:5','d':'1:2'}))
        second=practice.first([other])
        keyed=practice.grade([first,second],{'A':dict(answer='d'),'B':dict(answer='a')})
        self.assertEqual(keyed['counts']['item']['fresh'],1)
        with TemporaryDirectory() as folder:
            practice._remember_shapes(first,folder,True)
            practice._remember_shapes(second,folder)
            self.assertEqual(second['attempts'][0]['mode'],'repeat')
        with self.assertRaises(ValueError):
            practice.first([dict(item,scale_task=dict(item['scale_task'],published='a'))])
