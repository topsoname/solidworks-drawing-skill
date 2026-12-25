"""Artificial drawing crops with controlled visibility and registration."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import json

READER=all(find_spec(name)for name in ('cv2','numpy','PIL'))


def plate():
    import cv2
    import numpy as np
    page=np.full((408,530),255,dtype='uint8')
    for x,y,w,h in ((33,30,220,124),(315,30,160,124),(33,203,220,160)):
        cv2.rectangle(page,(x,y),(x+w,y+h),0,3)
    return page


@skipUnless(READER,'optional exercise image libraries')
class Photos(TestCase):
    def test_registered_axes_and_thin_dashes(self):
        import cv2
        from sketch_scan import review
        image=plate()
        for y in range(30,154,25):cv2.line(image,(83,y),(83,y+18),0,2)
        result=review(image)
        self.assertEqual(result['state'],'traced')
        self.assertEqual(result['units'],'registered_image_px')
        known=result['observations']['given']
        self.assertEqual(len(known['F']['visible']),4)
        self.assertEqual(len(known['F']['hidden']),1)
        self.assertAlmostEqual(known['F']['hidden'][0][0][0],50,delta=1)
        self.assertAlmostEqual(result['registration']['U']['origin'][1],203,delta=1)
        self.assertLess(min(p[1] for edge in known['U']['visible'] for p in edge),-159)

    def test_chain_line_on_short_visible_edge(self):
        import cv2
        from sketch_scan import review
        image=plate()
        for a,b in ((182,217),(228,230),(242,292),(303,305),(320,385)):
            cv2.line(image,(143,a),(143,b),0,1)
        cv2.line(image,(33,260),(253,260),0,3)
        cv2.line(image,(143,203),(143,260),0,3)
        result=review(image)
        self.assertEqual(result['state'],'review')
        self.assertTrue(result['registration']['U']['unread'])
        vertical=[(a,b) for a,b in result['observations']['given']['U']['visible']
                  if abs(a[0]-110)<2 and abs(b[0]-110)<2]
        self.assertEqual(len(vertical),1)
        a,b=vertical[0]
        self.assertAlmostEqual(abs(a[1]-b[1]),57,delta=1)

    def test_nondrawing_and_unread_ink_are_not_a_clear_plate(self):
        import numpy as np
        import cv2
        from sketch_scan import review
        page=plate()
        bad=page.copy()
        cv2.rectangle(bad,(323,230),(447,361),0,4)
        for item in (bad,np.ones((30,30)),page*0,page[:,:,None]):
            self.assertEqual(review(item)['state'],'review')
        cv2.circle(page,(129,101),25,0,3)
        result=review(page)
        self.assertEqual(result['state'],'review')
        self.assertTrue(result['issues'])

    def test_alpha_and_unicode_crop(self):
        from PIL import Image
        import numpy as np
        from sketch_scan import read_image
        page=plate()
        layer=Image.new('RGBA',(page.shape[1],page.shape[0]),(0,0,0,0))
        layer.putalpha(Image.fromarray(255-page))
        with TemporaryDirectory() as d:
            path=Path(d)/'练习.png'
            layer.save(path)
            self.assertTrue(np.array_equal(read_image(path),page))

    @skipUnless(find_spec('OCP'),'requires cadquery-ocp')
    def test_local_image_is_never_reported_in_millimetres(self):
        import cv2
        from sketch_scan import review
        import importlib.util as util
        p=Path(__file__).resolve().parents[2]/'skills/solidworks-drawing/scripts/recover_views.py'
        spec=util.spec_from_file_location('_drawing',p)
        module=util.module_from_spec(spec)
        spec.loader.exec_module(module)
        page=plate()
        result=review(page,module._recover)
        self.assertEqual(result['state'],'candidate')
        self.assertEqual(result['trial']['candidates'][0]['unmatched_length_px'],0)
        self.assertNotIn('_mm',json.dumps(result,allow_nan=False))
        cv2.line(page,(101,30),(101,154),0,3)
        result=review(page,module._recover)
        self.assertEqual(result['state'],'review')
        pos=result['trial']['candidates'][0]['source_marks']
        self.assertEqual(len(pos),1)
        self.assertEqual(pos[0]['view'],'F')
        self.assertAlmostEqual(pos[0]['ends'][0][0],101,delta=1)
        self.assertEqual(pos[0]['drawing'],'visible')
        self.assertEqual(pos[0]['candidate'],'missing')
