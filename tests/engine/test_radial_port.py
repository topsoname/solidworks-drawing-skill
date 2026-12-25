from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

READER=all(find_spec(name)for name in ('cv2','numpy','PIL'))


def plate(side='near',third=False,r=20,shift=0,w=3):
    from PIL import Image,ImageDraw
    a=Image.new('L',(310,452),255)
    g=ImageDraw.Draw(a)
    s,q=(0,0) if not third else (244,-208)
    x,y=150,90+s
    g.rectangle((70,y-60,230,y+60),outline=0,width=w)
    g.ellipse((x-r,y-r,x+r,y+r),outline=0,width=w)
    g.line((x,y-67,x,y+67),fill=0)
    for j in (-1,1):
        for d in (-55,-38,-21,-4,13,30):
            g.line((x+j*47,y+d,x+j*47,y+d+12),fill=0,width=2)
    x,y=150+shift,330+q
    for R in (47,80):g.ellipse((x-R,y-R,x+R,y+R),outline=0,width=w)
    for j in (-1,1):
        for k in (-1,1):
            if (j==1 and side in ('near','both') or j==-1 and side in ('far','both') or
                    j==1 and side=='partial' and k>0):
                from math import sqrt
                g.line((x+k*r,y+j*sqrt(47**2-r*r),x+k*r,y+j*sqrt(80**2-r*r)),fill=0,width=2)
    return a


@unittest.skipUnless(READER,'requires Pillow, numpy and OpenCV')
class PortReader(unittest.TestCase):
    def test_two_walls_and_projection_order(self):
        from radial_port import read
        for mode in ('first','third'):
            for side in ('near','far','both'):
                row=read(plate(side,third=mode=='third'),method=mode,hidden=True)
                self.assertEqual(row['issues'],[])
                self.assertEqual(row['opening'],side)
                profiles=row['left_profile']
                for name,curves in profiles.items():
                    root=curves['outer_visible']
                    self.assertAlmostEqual(abs(root[0][0]),1.)
                    self.assertLess(abs(root[4][0]),1.)
                    self.assertEqual(root[4][0]>0,name=='near')
                    self.assertLess(abs(curves['inner_hidden'][4][0]),abs(root[4][0]))

    def test_missing_or_ambiguous_evidence(self):
        from radial_port import read
        for im,hidden in ((plate('partial'),True),(plate('none'),True),
                          (plate(),False),(plate(shift=15),True)):
            result=read(im,method='first',hidden=hidden)
            self.assertTrue(result['issues'])
            self.assertNotIn('opening',result)

    def test_collinear_axis_survives_two_view_scan(self):
        import numpy as np
        from PIL import ImageDraw
        from sketch_scan import review
        from radial_port import read
        for method in ['first','third']:
            third=method=='third'
            crop=plate('near',third)
            ImageDraw.Draw(crop).line((150,30,150,416),0,2)
            a=np.asarray(crop)
            result=review(a,pair='FU',method=method,hidden_complete=True)
            self.assertEqual(result['state'],'review')
            self.assertEqual(result['issues'][0]['reason'],'local_port_only')
            self.assertNotIn('trial',result)
            row=result['radial_port']
            self.assertEqual(row['opening'],'near')
            self.assertAlmostEqual(row['shared_axis'],150,delta=1.)
            label='right_profile' if third else 'left_profile'
            self.assertEqual(row[label]['near']['outer_visible'][4][0]<0,third)
            incomplete=review(a,pair='FU',method=method)['radial_port']
            self.assertIn('confirm_hidden_edge_visibility',incomplete['issues'])
            self.assertNotIn('opening',incomplete)
            self.assertEqual(read(crop,method=method,hidden=True,expect='both')['issues'],
                             ['check_radial_wall'])

    def test_two_outlines_and_displaced_centre_do_not_bridge(self):
        from PIL import ImageDraw
        from radial_port import read
        for columns in ((123,),(94,167)):
            crop=plate()
            for x in columns:ImageDraw.Draw(crop).line((x,100,x,340),0,2)
            r=read(crop,method='first',hidden=True)
            self.assertTrue(r['issues'])
            self.assertNotIn('opening',r)

    def test_cli_plan(self):
        from read_projection import inspect_image
        with TemporaryDirectory() as folder:
            image=Path(folder)/'land.png'
            plate().save(image)
            row=inspect_image(image,dict(radial_port=dict(method='first',hidden=True,expect='both')))
            self.assertEqual(row['issues'],['check_radial_wall'])
            with self.assertRaises(ValueError):
                inspect_image(image,dict(radial_port=dict(method='first')))
