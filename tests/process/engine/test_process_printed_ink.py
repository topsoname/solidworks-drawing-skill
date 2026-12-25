"""Short segments, shared pixels and rotation at true SW text baselines."""
from copy import deepcopy
from math import pi
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
try:
    import numpy as np
except ImportError:
    np=None

from process_printed_ink import evidence,review


def sample():
    mark=dict(view='',kind=7,name='surface',symbol=1,visible=1,
              text=[['6.3',3.]],placement=[[[10,20],0]],
              font=['仿宋_GB2312',3.,1.,False,False])
    proof=dict(sheet=dict(properties=[0]*5+[.06,.05]),model=dict(sha256='a'*64),
               views={'front':dict(type=7,parent='')},records=[],auxiliary=[mark])
    a=np.zeros((500,600),bool)
    a[20:481,[20,580]]=True
    a[[20,480],20:581]=True
    # Anonymous disconnected proxy strokes at a 10 pixel/mm display.
    a[274:297,104:114]=True
    a[293:297,121:125]=True
    a[274:297,137:148]=True
    return a,proof


def section(a,proof):
    cut=[1.,2.,1.,4.,0.,.05,0.,0.,-.05,0.]
    for y in (.035,.013):
        cut.extend([.022,y,0.,.02835,y,0.,.00408,.001016,1.])
    cut.extend([.022,.03885373,0.,.022,.01171671,0.,.0035])
    proof['views']['front']['section_lines']=cut
    proof['views']['cross']=dict(type=2,parent='front')
    proof['auxiliary'].append(dict(view='cross',kind=6,visible=1,name='native',
             linked='<VLLABEL>',position=[43.055,12.074],font=['仿宋',3.5,1.,False,False]))
    for y in (115,375):
        for i in range(27):
            a[y+i,252-i//3:254-i//3]=True
            a[y+i,252+i//3:254+i//3]=True
        a[y+20,246:260]=True
    a[390:417,401:419]=a[115:142,244:262]
    a[402:404,423:439]=True
    a[390:417,442:460]=a[115:142,244:262]
    return dict(cross=dict(name='native',display=[['B-B',3.5,[40.,8.],0.]],letters=['B']))


def bitmap(path,a):
    raw=np.repeat(np.where(a,0,255).astype(np.uint8)[:,:,None],3,axis=2).tobytes()
    h,w=a.shape
    assert w%4==0
    path.write_bytes(b'BM'+pack('<IHHIIiiHHI',54+len(raw),0,0,54,40,w,-h,1,24,0)+bytes(20)+raw)


@skipUnless(np is not None,'NumPy is required to inspect native rasters')
class PrintedInk(TestCase):
    def setUp(self):
        area=TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.path=Path(area.name)/'case.bmp'
        self.frame=[2.,2.,58.,48.]
        self.mask,self.proof=sample()
        self.sections={}

    def job(self):
        bitmap(self.path,self.mask)
        return evidence(self.proof,self.path,self.frame,sections=self.sections)

    def run_review(self,ok=True):
        r=review(self.job(),self.path)
        self.assertEqual((r['complete'],r['approved'],r['released']),(ok,False,False),r)
        self.assertEqual(r['status'],'review_only' if ok else 'hold')
        return r

    def test_line_inside_the_text_rectangle_that_does_not_touch_ink(self):
        self.mask[245:317,130]=True
        self.mask[272:282,123]=True
        r=self.run_review()
        self.assertEqual(r['glyphs'],3)
        self.mask[281:294,123]=True
        issue,=self.run_review(False)['checkpoints']
        self.assertEqual(issue['affected'],[dict(index=2,char='.')])

    def test_crossing_and_diagonal_contact_with_digits(self):
        for i,x in enumerate((108,123,142)):
            self.mask[:],self.proof=sample()
            self.mask[244:330,x]=True
            item,=self.run_review(False)['checkpoints']
            self.assertEqual(item['affected'][0]['index'],i+1)
        self.mask[:],self.proof=sample()
        self.mask[245:274,103]=True
        item,=self.run_review(False)['checkpoints']
        self.assertEqual(item['affected'][0]['char'],'6')

    def test_same_pixels_are_not_two_different_labels(self):
        second=deepcopy(self.proof['auxiliary'][0])
        second['name']='second'
        self.proof['auxiliary'].append(second)
        self.assertEqual({c['kind'] for c in self.run_review(False)['checkpoints']},{'shared_ink'})

    def test_diameter_and_number_are_checked_as_separate_rotated_runs(self):
        self.proof['records']=[dict(view='front',kind=4,name='radial',visible=1,
            text=[['<MOD-DIAM>',3.5],['7',3.5]],
            placement=[[[30,18],pi/2],[[30,21.87],pi/2]],font=['仿宋',3.5,1.,False,False])]
        self.mask[291:313,269:296]=True
        self.mask[264:279,269:296]=True
        result=self.run_review()
        self.assertEqual([r['glyphs'][0]['char'] for r in result['runs']],['Φ','7','6'])
        self.mask[272,250:323]=True
        c,=self.run_review(False)['checkpoints']
        self.assertEqual((c['run'],c['text']),(2,'7'))

    def test_check_both_section_arrows_and_the_caption(self):
        self.sections=section(self.mask,self.proof)
        self.mask[108:119,246]=True
        r=self.run_review()
        self.assertEqual([c['role'] for c in r['runs']],['finish','caption','cut','cut'])
        self.mask[117:124,246]=True
        self.mask[120,246:253]=True
        c,=self.run_review(False)['checkpoints']
        self.assertEqual((c['role'],c['view'],c['run'],c['text']),('cut','front',1,'B'))
        self.assertEqual(c['kind'],'changed_stroke')

    def test_wrong_section_or_letter_reference_is_held(self):
        self.sections=section(self.mask,self.proof)
        self.sections['cross']['letters']=['A']
        self.run_review(False)
        self.sections['cross']['letters']=['B']
        self.proof['views']['front']['section_lines'][28]+=.005
        self.run_review(False)
        self.sections={}
        self.run_review(False)

    def test_changed_capture_or_unsupported_text_is_not_a_pass(self):
        data=self.job()
        self.mask[280,550]=True
        bitmap(self.path,self.mask)
        self.assertFalse(review(data,self.path)['complete'])
        data=self.job()
        for key,value in [('frame',[2.,3.,42.,44.]),('bitmap_sha256','b'*64)]:
            self.assertFalse(review(dict(data,**{key:value}),self.path)['complete'])
        for change in (dict(visible=2),dict(placement=[]),dict(text=[['6,3',3.]]),
                       dict(font=['other',3.,1.,False,False]),dict(placement=[[[10,20],.017]])):
            mark=self.proof['auxiliary'][0]
            self.proof['auxiliary'][0]=dict(mark,**change)
            self.run_review(False)
            self.proof['auxiliary'][0]=mark

    def test_capture_failure_reaches_readback_without_approval(self):
        from process_printed_ink import final_readback
        from types import SimpleNamespace
        def blocked(doc):
            raise FileExistsError('already captured')
        _,_,r=final_readback(SimpleNamespace(m=object()),blocked,lambda:(self.proof,{}))
        self.assertFalse(r['complete'] or r['released'] or r['approved'])
        self.assertEqual(r['checkpoints'][0]['kind'],'missing_bitmap')

    def test_read_positions_after_camera_is_set_by_capture(self):
        from process_printed_ink import final_readback
        from types import SimpleNamespace
        camera=[]
        host=SimpleNamespace(m=object(),b=SimpleNamespace(V={}),api={'call':None})
        def capture(doc):
            self.assertIs(doc,host.m)
            camera.append('fit')
            self.job()
            return self.path,self.frame
        def read():
            camera.append('read')
            return self.proof,{'live':True}
        p,d,r=final_readback(host,capture,read)
        self.assertEqual(camera,['fit','read'])
        self.assertTrue(r['complete'] and d['live'] and p is self.proof)

    def test_noncut_symbol_does_not_invent_a_value(self):
        self.proof['records'].append(dict(view='front',kind=7,visible=1,name='uncut',symbol=2,text=[]))
        self.assertEqual(len(self.run_review()['runs']),1)
        self.proof['records'][0]['symbol']=1
        self.run_review(False)

    def test_separate_lower_strokes_of_the_through_note(self):
        # Three disconnected components stand in for an ideograph. A clipped
        # leg must not disappear behind the larger top component.
        from process_ink_raster import _ideographs
        def box(x,y,w,h):
            return {(x+i,y+j) for i in range(w) for j in range(h)}
        top = box(9,5,31,18)
        first = box(11,27,11,12)
        second = box(26,30,10,9)
        shape = top|first|second
        def read(ink):
            return _ideographs(ink,(51,52),[5.,46.],['贯'],35.)
        unused,all_marks,bad=read(shape|box(23,26,1,26))
        self.assertFalse(bad)
        self.assertEqual(all_marks[0][1],shape)
        self.assertIn((23,51),unused)
        for mask in (top|first,top|second,shape|box(14,38,1,14),
                     shape|box(30,38,1,14),shape|box(14,22,1,12)):
            self.assertEqual(read(mask)[2],[0])
