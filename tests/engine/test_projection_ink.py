from unittest import TestCase, skipUnless
from projection_choices import _resolve
from projection_ink import Source, decide
try:
    import numpy as np
except ImportError:np=None


NODES=[(0.,0.,20,230),(0,100,20,30),(120,100,260,30),(120,0,260,230)]


def edge(x,lo=10,hi=90):
    return dict(a=[x,lo],b=[x,hi],visible=False)


def plate(styles=('dash','dash')):
    a=np.full((260,300),255,dtype='uint8')
    y=np.arange(a.shape[0])
    masks=dict(dash=y%26<18,solid=y>=0,thin=y>=0,
               chain=(y%44<24)|((y%44<36)&(y%44>=32)),
               broke=(y%26<18)&((y<118)|(y>166)),empty=y<0)
    for x,s in zip((100,180),styles):
        radius=3 if s=='solid' else 1
        a[masks[s],x-radius:x+radius+1]=0
    return a


def check(ink,edges,hidden=True):
    sources={'U':Source(ink,NODES,3)}
    readings={'U':dict(blind=([],0),through=(edges,0))}
    views={'U':dict(hidden=hidden)}
    return decide(readings,views,2,_resolve(readings,views,2),sources)


@skipUnless(np is not None,'optional local image reader')
class ProjectedInk(TestCase):
    def test_both_walls_regularly_dashed(self):
        r=check(plate(),[edge(40),edge(80)])
        self.assertEqual(r['selected'],'through')
        self.assertTrue(r['scan']['applied'])
        self.assertEqual(r['scan']['measured'][0]['pitch_px'],26)

    def test_two_pieces_on_one_wall_are_only_one_observation(self):
        r=check(plate(),[edge(40,10,46),edge(40,57,90)])
        self.assertIsNone(r['selected'])
        self.assertEqual(r['scan']['reason'],'one_carrier_only')
        r=check(plate(('dash','empty')),[edge(40),edge(80)])
        self.assertIsNone(r['selected'])
        self.assertFalse(r['scan']['applied'])

    def test_visible_only_if_thick_solid_and_in_range(self):
        src=Source(plate(('solid','thin')),NODES,3)
        self.assertEqual(src.measure(edge(40))['state'],'visible')
        self.assertEqual(src.measure(edge(80))['state'],'review')
        self.assertEqual(src.measure(edge(40),[20,0,95,70])['reason'],'cropped')
        self.assertEqual(src.measure(edge(40,1,106))['reason'],'outside_anchors')
        self.assertEqual(src.measure(edge(40,1,9))['reason'],'span_or_resolution')

    def test_chain_lines_blank_or_incomplete_traces_not_evidence(self):
        for s in ('empty','chain','broke'):
            src=Source(plate((s,)),NODES,3)
            self.assertEqual(src.measure(edge(40))['state'],'review',s)
        r=check(plate(),[dict(edge(x),visible=True) for x in (40,80)],False)
        self.assertIsNone(r['selected'])

    def test_short_tail_borrows_pitch_only_inside_observed_region(self):
        src=Source(plate(),NODES,3)
        self.assertEqual(src.measure(edge(40,34,58))['state'],'hidden')
        self.assertEqual(src.measure(edge(40,34,58),[0,34,120,58])['state'],'review')
        narrow=[(0,34,20,162),(0,58,20,114),(120,58,260,114),(120,34,260,162)]
        self.assertEqual(Source(plate(),narrow,3).measure(edge(40,34,58))['state'],'review')

    def test_invalid_registration_never_provides_evidence(self):
        for anchors in (NODES[:3],NODES[:3]+[(120,0,252,238)],
                        [(x,y,u,255-v) for x,y,u,v in NODES]):
            with self.assertRaises(ValueError):
                Source(plate(),anchors,3)
