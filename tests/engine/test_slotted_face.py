from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


READER=all(find_spec(name)for name in ('cv2','numpy','PIL'))


def draw(top=.4,bottom=.4,*,closed=False,through=False,base=False,side=33,rear=True):
    from PIL import Image,ImageDraw
    im=Image.new('L',(515,421),255)
    pen=ImageDraw.Draw(im)
    def screen(x,y):return round(220+174*x+side*y),round(149-85*x+191*y)
    def pt(x,y):return screen(x,1-y if base else y)
    def stroke(*ps):pen.line(ps,fill=0,width=7,joint='curve')
    q=[screen(0,0),screen(1,0),screen(1,1),screen(0,1)]
    left,right=.5-top/2,.5+top/2
    a,b=.5-bottom/2,.5+bottom/2
    stroke(pt(left,0),pt(0,0),pt(0,1),pt(1,1),pt(1,0),pt(right,0))
    stroke(pt(left,0),pt(a,.55))
    stroke(pt(right,0),pt(b,.55))
    if not through:stroke(pt(a,.55),pt(b,.55))
    if closed:stroke(pt(0,0),pt(1,0))
    if rear:stroke(pt(left,.12),pt(b,.47))
    # Additional part of an axonometric silhouette, outside this end face.
    stroke(q[3],(92,253),(126,92),(313,22),q[1])
    stroke((126,92),q[0])
    return im,q


@unittest.skipUnless(READER,'optional exercise image libraries')
class SlotFaces(unittest.TestCase):
    def test_isolated_right_and_left_ends(self):
        from PIL import ImageOps
        from slotted_face import read
        for top,bottom,expect in [(.3,.56,'wider_inside'),(.5,.5,'parallel'),(.54,.26,'narrower_inside')]:
            im,q=draw(top,bottom)
            for a,side in [(im,'right'),(ImageOps.mirror(im),'left')]:
                result=read(a,opening='top',side=side)
                self.assertEqual(result['profile'],expect,result)
                self.assertFalse(result['issues'])

    def test_different_frame_and_bottom_opening(self):
        from slotted_face import read
        im,points=draw(.56,.32,side=-51,base=True,rear=False)
        actual=read(im,opening='bottom',corners=points,box=[35,10,486,385],expect='parallel')
        self.assertEqual(actual['profile'],'narrower_inside')
        self.assertEqual(actual['issues'],['slot_profile_conflict'])
        self.assertFalse(read(im,opening='top',corners=points)['profile'])

    def test_no_claim_without_slot_or_registration(self):
        from slotted_face import read
        for extra in [dict(closed=True),dict(through=True)]:
            im,points=draw(**extra)
            result=read(im,corners=points,opening='top')
            self.assertIsNone(result['profile'])
            self.assertTrue(result['issues'])
        points[0]=(140,167)
        self.assertIn('confirm_face_corners',read(im,corners=points,opening='top')['issues'])
        with self.assertRaises(ValueError):read(im,opening='top')

    def test_reader_keeps_other_documents_separate(self):
        from read_projection import inspect_image
        im,q=draw(.4,.65)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'face.png'
            im.save(path)
            plan=dict(slot_face=dict(corners=q,opening='top'))
            self.assertEqual(inspect_image(path,plan)['profile'],'wider_inside')
            with self.assertRaises(ValueError):inspect_image(path,dict(plan,method='first'))
