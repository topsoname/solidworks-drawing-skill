"""面公差由实际投影引出，允许共线的尺寸界线，禁止合标、穿框和假延长线。"""
from copy import deepcopy
from math import pi
from types import SimpleNamespace
import unittest

from association_guard import AssociationError
from turret_compact import verify_frames
from turret_witness import check_path, extension, local, verify_spacing


def sample():
    model = ['edge', ['line', [0, 0, 0], [0, 40, 0]]]
    ext = dict(edge=model, root=[[50, 30], [50, 32]], stroke=[[50, 32], [50, 46]])
    row = dict(view='V', name='G', kind=5, witness=ext, position=[14,47.5],
               text=[['<IGTOL-PARA>', 3.5], ['0.01', 3.5], ['B', 3.5]],
               targets=[['sketch', 0, False, [0,40,0], [0,44,0]]],
               leaders=[[.041,.044,0.,.05,.044,0.]],
               lines=[[[14,40.5],[41,40.5]], [[14,47.5],[41,47.5]],
                      [[14,40.5],[14,47.5]], [[41,40.5],[41,47.5]],
                      [[41,44],[50,44]], [[50,32],[50,46]]])
    dim = dict(view='V', name='D', kind=4,
               dimension={'type':2}, text=[['17',3.5]], placement=[[[24,35],0.]],
               lines=[[[22,35],[50,35]],[[50,30],[50,37]]])
    return dict(records=[row,dim],
                views={'V':dict(transform=[1,0,0,0,1,0,0,0,1,.05,.01,0,.5])})


class WitnessTests(unittest.TestCase):
    def test_ends_and_local_coordinates(self):
        self.assertEqual(extension((1,4),(1,8),(1,15)), ((1,8),(1,10)))
        self.assertEqual(extension((1,4),(1,8),(1,0)), ((1,4),(1,2)))
        self.assertIsNone(extension((1,4),(1,8),(1,6)))
        with self.assertRaises(AssociationError):
            extension((1,4),(1,8),(2,15))
        v = SimpleNamespace(Position=(.03,.04,0.), Angle=pi/2, ScaleDecimal=.5)
        x,y,z = local(v,(25.,50.))
        self.assertAlmostEqual(x,.02)
        self.assertAlmostEqual(y,.01)
        self.assertEqual(z,0.)

    def test_real_surface_and_own_frame(self):
        p = sample()
        self.assertEqual(verify_frames(p,[('V','G')]), dict(independent=1,on_dimension=0))
        self.assertEqual(verify_spacing(p),1)
        row = p['records'][0]
        row.pop('witness')
        with self.assertRaises(ValueError):
            verify_frames(p)
        row['targets'] = [['dimension','D']]
        p['records'][1]['text'] = [['<MOD-DIAM>17',3.5]]
        with self.assertRaises(ValueError):
            verify_frames(p,[('V','G')])

    def test_rebuild_must_retain_stroke_and_tip(self):
        p = sample()
        for key,value in [('stroke',[[50,34],[50,46]]), ('root',[[50,28],[50,32]]),
                           ('stroke',[[50,32],[50,42]]), ('root',[[50,30],[49,32]])]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                q = deepcopy(p)
                q['records'][0]['witness'][key] = value
                verify_frames(q)
        p['records'][0]['lines'].pop()
        with self.assertRaises(ValueError):
            verify_frames(p)

    def test_dimension_must_not_cross_frame_or_merge_with_arrow(self):
        for a,b in [([20,30],[20,60]), ([48,44],[58,44])]:
            p = sample()
            p['records'][1]['lines'].append([a,b])
            with self.assertRaises(ValueError):
                verify_frames(p)
        p = sample()
        p['records'][1]['placement'] = [[[43,42],0.]]
        with self.assertRaises(ValueError):
            verify_frames(p)

    def test_tip_on_infinite_line_alone_does_not_prove_attachment(self):
        with self.assertRaises(ValueError):
            check_path({'lines':[]},(0,0),(1,0),(5,0))
        check_path({'lines':[[[1,0],[7,0]]]}, (0,0),(1,0),(5,0))


if __name__ == '__main__':
    unittest.main()
