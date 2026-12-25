from unittest import TestCase, skipUnless
from projection_scan import read
try:
    import numpy as np
except ImportError:np=None


def symbol(first=True,stroke=1,axis=0,outer=True):
    y,x=np.mgrid[:93,:202]
    # Identical taper under either method. Move just the ring group.
    a,c=(22,148) if first else (93,41)
    t=x-a
    v=y-48
    r=np.hypot(x-c,v)
    black=((abs(r-14)<=stroke)|((abs(r-26)<=stroke)&outer)|
           ((abs(t)<=stroke)&(abs(v)<=14))|
           ((abs(t-58)<=stroke)&(abs(v)<=26))|
           ((t>=0)&(t<=58)&(abs(abs(v)-14-t*12/58)<=stroke)))
    centerline=((abs(v)<=.5)&((abs(t-29)<=39)|(abs(x-c)<34)))|((abs(x-c)<1)&(abs(v)<34))
    return np.where(black,0,np.where(centerline,axis,255)).astype('uint8')


@skipUnless(np is not None,'optional local image reader')
class ProjectionImages(TestCase):
    def test_identifies_taper_and_uses_y_down_in_both_methods(self):
        points={'lower':dict(front=[480,185],point=[481,300]),
                'left':dict(front=[200,56],point=[50,56])}
        for first,method,result in [(True,'first','UR'),(False,'third','DL')]:
            for raw in (symbol(first),symbol(first,axis=220),symbol(first)[:,::-1]):
                q=read(raw,targets=points)
                self.assertFalse(q['issues'],q)
                self.assertEqual(q['method'],method)
                self.assertEqual(''.join(r['view'] for r in q['views'].values()),result)

    def test_targets_do_not_override_method(self):
        points=dict(back=dict(front=[31,23],point=[35,84]),
                    shown=dict(front=[66,110],point=[66,211],shown='U'))
        r=read(symbol(False),targets=points)
        self.assertEqual(r['views']['shown']['view'],'D')
        self.assertIn('back:parent_not_aligned',r['issues'])
        self.assertIn('shown:wrong_parent',r['issues'])
        self.assertEqual(read(symbol(),targets=points,method='third')['views'],{})

    def test_two_symbols_need_separate_title_areas(self):
        pic=np.vstack((symbol(),symbol(False)))
        all_marks=read(pic)
        self.assertEqual(all_marks['issues'],['multiple_symbols'])
        self.assertNotIn('method',all_marks)
        bottom=read(pic,box=[0,93,202,186])
        self.assertEqual(bottom['method'],'third')
        self.assertGreater(bottom['symbols'][0]['bounds'][1],93)
        self.assertEqual(read(pic,box=[0,0,202,93])['method'],'first')

    def test_no_false_fallback_without_paired_geometry(self):
        for img in (np.zeros((123,345),dtype=np.uint8),symbol(outer=False),symbol()[:,:100]):
            res=read(img)
            self.assertEqual(res['issues'],['no_symbol'])
            self.assertNotIn('method',res)
        for spec in (dict(box=[-10,0,22,29]),dict(targets={'X':{}}),dict(minimum_radius=0),
                     dict(threshold=255),dict(method='guess')):
            with self.assertRaises(ValueError):read(symbol(),**spec)
