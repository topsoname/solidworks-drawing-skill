import unittest
import importlib.util


@unittest.skipUnless(all(importlib.util.find_spec(k) for k in ('numpy','PIL')),'image packages required')
class Measure(unittest.TestCase):
    @staticmethod
    def data():
        import numpy as np
        a=np.full((350,350),255,'uint8')
        rows=[]
        for i,x in enumerate((120,240,175)):
            for direction in ('x','y'):
                p=20+i*15
                z=a if direction=='x' else a.T
                z[p:p+12,84:86]=40
                # Diagonal hatch crossing a minority of scan lines.
                z[p+3,79:94]=0
                z[p:p+12,84+x:86+x]=70
                rows.append(dict(id=str(i)+direction,axis=direction,
                            regions=[[79,p,93,p+12],[79+x,p,93+x,p+12]] if direction=='x'
                                else [[p,79,p+12,93],[p,79+x,p+12,93+x]],
                            **(dict(given_mm=x/10) if i<2 else {})))
        return a,dict(observations=rows,pixels_per_paper_mm=10,error_mm=.01,
                      round_mm=1,links=[['2x','2y']],measure_print=True,uniform=True)

    def test_read_central_station_respect_pixel_floor_and_hold_ties(self):
        from print_strokes import read
        a,q=self.data()
        r=read(a,q)
        self.assertEqual(r['unread'],[])
        self.assertAlmostEqual(r['error_floor_mm'],.1)
        self.assertEqual(r['strokes']['1x'][1]['station_px'],325)
        self.assertEqual(r['ambiguous'],['2x','2y'])
        self.assertNotIn('exercise_mm',r['readings']['2x'])
        self.assertNotIn('paper_mm',q['observations'][0])

    def test_reject_unclear_witness_instead_of_dropping_a_constraint(self):
        from print_strokes import read
        a,q=self.data()
        a[50:62,90:92]=0
        r=read(a,q)
        self.assertEqual(r['unread'],['2x'])
        self.assertFalse(r['readings'])
        for changes in [dict(measure_print=False),dict(pixels_per_paper_mm=-1),dict(answer=17)]:
            with self.assertRaises(ValueError):read(a,dict(q,**changes))

    def test_cli_independent_of_technical_drawing_scale(self):
        from read_projection import inspect_image
        from PIL import Image
        from pathlib import Path
        from tempfile import TemporaryDirectory
        a,q=self.data()
        a[:,259:261]=255
        a[50:62,255:257]=0
        with TemporaryDirectory() as folder:
            photo=Path(folder)/'study.png'
            Image.fromarray(a).save(photo)
            plan=dict(print_spans=q)
            r=inspect_image(photo,plan)
            self.assertIn('print_span_conflict',r['issues'])
            self.assertFalse(r['readings'])
            with self.assertRaises(ValueError):inspect_image(photo,dict(plan,method='third'))
