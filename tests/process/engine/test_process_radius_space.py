"""Paper routes for native leaders, including jogs, marks and shared witnesses."""
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
try:
    import numpy as np
except ImportError:
    np=None

from process_radius_candidates import candidates
from process_radius_space import _conflict, _overlap, crossing_evidence, distribute
from process_sheet_space import _pixels, Paper
from rough_profile_cases import twin, stair, blind
from test_process_radius_candidates import drawing


class Lines(TestCase):
    def test_shared_extension_is_one_visible_stroke(self):
        a,b=(0.,0.),(13.,13.)
        first=[(2.,-1.),(2.,11.)]
        more=[(2.,15.),(2.,-1.)]
        self.assertEqual(crossing_evidence(a,b,[first,more]),1)
        self.assertEqual(crossing_evidence(b,a,[first,more,[(5.,8.),(5.,-5.)]]),2)

    def test_jog_near_miss(self):
        path=[[(4.,0.),(4.,4.3)],[(4.,4.3),(6.,6.3)]]
        self.assertIsNone(crossing_evidence((0.,0.),(10.,10.),path))
        self.assertIsNone(crossing_evidence((0.,0.),(10.,10.),[[(2.,1.),(9.,10.)]]))

    def test_through_junction_of_different_lines(self):
        self.assertIsNone(crossing_evidence((0.,0.),(8.,8.),
            [[(4.,0.),(4.,9.)],[(9.,4.),(0.,4.)]]))

    def test_arrow_wing_catches_off_center_contact(self):
        self.assertTrue(_overlap([0,0],[5,0],.5,[((4,.27),(4,1.6))]))
        self.assertFalse(_overlap([0,0],[5,0],.5,[((4,.49),(4,1.6))]))

    def test_crossed_leaders_are_not_accepted(self):
        a=dict(tip=[0,0],tail=[0,0],elbow=[5,5],box=[5,5,10,9])
        b=dict(tip=[5,0],tail=[5,0],elbow=[0,5],box=[-5,5,0,9])
        self.assertTrue(_conflict(a,b,3.5))


def sheet(w=240,h=180,*,scale=5,offset=(25,30),long_line=False):
    a,c=offset
    b,d=a+w*scale,c+h*scale
    arr=np.zeros((d+35,b+65),dtype=bool)
    arr[c:d+1,a]=arr[c:d+1,b]=True
    arr[c,a:b+1]=arr[d,a:b+1]=True
    if long_line:
        arr[c+15,a+4:b-4]=True
    return arr


@skipUnless(np is not None,'raster test needs numpy')
class PaperScene(TestCase):
    def test_frame_scales_and_tall_templates(self):
        for w,h,off in [(210,152,(30,28)),(160,252,(850,320)),(410,278,(55,64))]:
            ink=sheet(w,h,offset=off,long_line=True)
            p=Paper(ink,[5,5,w+5,h+5],[6,7,w,h])
            self.assertEqual(p.scale,5.)
            self.assertEqual(p.left,off[0]-25)
            self.assertEqual(p.count([20,30,60,40]),0)
            self.assertGreater(p.count([10,h+1,20,h+3]),0)
            self.assertGreater(p.count([5,8,7,12]),0)

    def test_missing_frame_or_bad_scale(self):
        for mask in [np.zeros((80,220),dtype=bool),sheet(scale=2),sheet(240,175)]:
            with self.assertRaises(ValueError):
                Paper(mask,[0,0,240,180],[1,1,230,171])

    def test_positive_height_row_padding_and_32bit_bmp(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'scan.bmp'
            for depth in (24,32):
                for h in (-2,2):
                    pitch=((depth*3+31)//32)*4
                    raw=bytearray([255]*(pitch*2))
                    raw[(pitch if h>0 else 0)+1]=0
                    path.write_bytes(b'BM'+pack('<IHHIIiiHHI',54+len(raw),0,0,54,40,3,h,1,depth,0)
                                     +b'\0'*20+raw)
                    pixels=_pixels(path,176)
                    self.assertEqual(np.argwhere(pixels).tolist(),[[0,0]])
            path.write_bytes(b'BM')
            with self.assertRaises(ValueError):
                _pixels(path,176)

    def test_picks_from_the_empty_side(self):
        scene=drawing()
        proposal=candidates(stair(),scene,'B')
        arr=sheet()
        # Ink above the axis to occupy the upper label shelves.
        arr[55:320,300:855]=True
        p=Paper(arr,[0,0,240,180],[3,8,231,176])
        out=distribute(proposal,scene,'B',p)
        self.assertTrue(out['complete'])
        row,=out['placements']
        self.assertEqual(row['display'],'2-R2')
        self.assertEqual(row['side'],-1)
        self.assertEqual(p.count(row['box']),0)
        self.assertGreater(row['min_arc_room'],.1)

    def test_existing_letter_is_not_a_line_crossing(self):
        scene=drawing()
        ink=sheet()
        ink[580,244:246]=True
        p=Paper(ink,[0,0,240,180],[3,8,231,176],scene['annotations']['B'])
        self.assertEqual(p.travel((40,70),(47,70)),None)
        self.assertEqual(p.travel((40,72),(47,72)),(0,0.))

    def test_no_disappearing_qualification(self):
        scene=drawing()
        proposal=candidates(twin(),scene,'B',specs={2:'±0.1',6:'±0.1'})
        p=Paper(sheet(),[0,0,240,180],[3,8,231,176])
        result=distribute(proposal,scene,'B',p)
        self.assertFalse(result['complete'])
        one,=result['checkpoints']
        self.assertEqual(one['reason'],'native_specification_required')
        self.assertEqual(one['requirement'],'±0.1')

    def test_hidden_and_obstructed(self):
        for body,scene in [(twin(),drawing()),(blind(),drawing(section=True))]:
            proposal=candidates(body,scene,'B')
            p=Paper(sheet(),[0,0,240,180],[8,8,40,40])
            result=distribute(proposal,scene,'B',p)
            self.assertFalse(result['complete'])
            self.assertEqual(result['placements'],[])
            self.assertEqual(result['checkpoints'][0]['reason'],'no_clear_native_placement')
