"""Synthetic diagrams only. No drawing dimensions or machine settings are prescribed."""
from copy import deepcopy
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import TestCase,skipUnless

from process_rough_isometric import (fit,isometric,project,projected_limits,
                                     verify_space,compare_print)
from process_rough_picture import after_layout,finish,_no_labels,_preflight,_state
from process_sheet_space import Paper

try:
    import numpy as np
except ImportError:
    np=None


def matrix():
    a,b,c=1/sqrt(2),1/sqrt(6),1/sqrt(3)
    return [a,-b,c,0.,2*b,c,-a,-b,c,.06,.075,0.,.1]


class BeforeInsert(TestCase):
    def test_uses_the_current_template_and_existing_notes(self):
        layout=dict(paper='small',notes=dict(box=[20,14,46,23]),caption=dict(box=[29,39,35,44]))
        request=dict(stage='rough_turning',units='mm',
                     templates=[dict(paper='wide',frame=[5,5,175,126],fixed=[]),
                                dict(paper='small',frame=[5,5,118,85],fixed=[[49,5,118,34]])])
        source=deepcopy(request)
        result=after_layout(request,layout)
        self.assertEqual(result['frame'],[5,5,118,85])
        self.assertEqual(result['fixed'],[[49,5,118,34],[20,14,46,23],[29,39,35,44]])
        result['frame'][0]=0
        result['fixed'][0][0]=1
        self.assertEqual(request,source)
        with self.assertRaises(ValueError):after_layout(dict(request,stage='plate_blanking'),layout)
        with self.assertRaises(ValueError):after_layout(request,dict(layout,paper='missing'))

    def test_actual_technical_paragraph_replaces_only_its_own_reservation(self):
        request=dict(stage='rough_turning',units='mm',templates=[
            dict(paper='A4',frame=[5,5,190,122],fixed=[[51,5,190,38]])])
        plan=dict(paper='A4',notes=dict(box=[120,43,173,67]))
        message='技术要求'
        display=NS(GetTextCount=1,GetTextAtIndex=lambda i:message,
                   GetTextHeightAtIndex=lambda i:.0035,GetTextPositionAtIndex=lambda i:[.010,.031,0.],
                   GetTextAngleAtIndex=lambda i:0.)
        ann=NS(Visible=1,GetPosition=[.010,.035,0.],GetDisplayData=display)
        note=NS(GetAnnotation=ann,GetText=message,GetExtent=[.0098,.030,0.,.038,.0353,0.])
        doc=NS(GetFirstView=NS(GetNotes=[note]))
        api=dict(require_copy=lambda m:self.assertIs(m,doc),call=lambda item:item)
        def native():
            return after_layout(request,plan,doc=doc,api=api)
        out=native()
        self.assertEqual(out['fixed'][0],[51,5,190,38])
        self.assertNotIn(plan['notes']['box'],out['fixed'])
        for p,q in zip(out['fixed'][1],[9.8,30.,38.,35.3]):
            self.assertAlmostEqual(p,q)
        note.GetExtent[3]=.052
        with self.assertRaisesRegex(ValueError,'技术要求侵入'):
            native()
        note.GetExtent[3]=.038
        ann.Visible=3
        with self.assertRaisesRegex(ValueError,'缺失'):
            native()
        for box in ([10,15,55,32],[2,3,26,31]):
            with self.assertRaises(ValueError):
                after_layout(request,dict(plan,notes=dict(box=box)))

    def test_custom_direction_and_standard_direction_have_distinct_native_readers(self):
        class Blob:
            def GetExtremePoint(self,*d):
                return [True]+[.070*x+.004 for x in d]
        calls=[]
        def rotation(label,value):
            calls.append((label,value))
            return matrix()[:9]
        extension=NS(GetNamedViewRotation=lambda name:rotation('named',name))
        model=NS(Extension=extension,GetStandardViewRotation=lambda number:rotation('standard',number))
        frame=[0.,0.,180.,98.]
        for name in ('*等轴测','*Isometric','Other'):
            mat,limits,r=_preflight(model,name,[Blob()],frame,[],None,[24.,22.],2.)
            self.assertEqual(mat,matrix()[:9])
            self.assertAlmostEqual(limits[2]-limits[0],140.)
            self.assertAlmostEqual(r['projected_mm'][1],140.)
        self.assertEqual(calls,[('standard',7),('standard',7),('named','Other')])
        with self.assertRaisesRegex(ValueError,'保留二维'):
            _preflight(model,'*Isometric',[Blob()],frame,[frame],None,[24.,22.],2.)
        extension.GetNamedViewRotation=lambda label:[0.]*9
        with self.assertRaisesRegex(ValueError,'视向'):
            _preflight(model,'Other',[Blob()],frame,[],None,[24.,22.],2.)


class Reflow(TestCase):
    def setUp(self):
        from process_rough_picture import _measure
        self.events=[]
        self.body=NS(GetExtremePoint=lambda *d:[True]+[.047*x for x in d])
        self.image=NS(GetName2='pic',GetOrientationName='*Isometric',Type=7,GetBaseView=None,
                      UseSheetScale=False,ReferencedConfiguration='rough',GetDisplayMode2=2,
                      ModelToViewTransform=NS(ArrayData=matrix()),GetAnnotations=[],
                      GetVisible=True,PositionLocked=False,GetDependentViewCount=lambda a,b:0,
                      ScaleRatio=[1.,10.])
        self.image.SetVisible=self.visibility
        self.previous=_measure(self.image,[self.body])

    def visibility(self,show,children):
        self.events.append((show,children))
        self.image.GetVisible=show

    def test_keep_locked_changed_or_referenced_pictorial(self):
        from process_rough_picture import _registered_picture
        def validate(v,p):
            return _registered_picture(v,[self.body],p)
        old=self.previous
        self.assertEqual(validate(self.image,old),old)
        for rec in (None,{},dict(old,name='new'),dict(old,box=[1,2,3,4]),
                    dict(old,ratio=[2.,20.]),dict(old,config='changed')):
            with self.assertRaises(ValueError):
                validate(self.image,rec)
        self.image.PositionLocked=True
        with self.assertRaises(ValueError):validate(self.image,old)
        self.image.PositionLocked=False
        self.image.GetDependentViewCount=lambda a,b:1
        with self.assertRaises(ValueError):validate(self.image,old)
        self.assertEqual(self.events,[])

    def test_recover_visibility_on_interrupted_capture_and_keep_existing_evidence(self):
        from process_rough_picture import _capture_background
        def fail(doc,path):
            self.assertFalse(self.image.GetVisible)
            raise RuntimeError('camera')
        with TemporaryDirectory() as d:
            path=Path(d)/'incoming.bmp'
            with self.assertRaisesRegex(RuntimeError,'camera'):
                _capture_background(None,self.image,path,fail,lambda doc:None)
            self.assertTrue(self.image.GetVisible)
            self.assertEqual(self.events,[(False,False),(True,False)])
            path.write_bytes(b'keep')
            with self.assertRaises(ValueError):
                _capture_background(None,self.image,path,fail,lambda doc:None)
            self.assertEqual(path.read_bytes(),b'keep')
            self.assertEqual(len(self.events),2)

    def test_exactly_the_old_view_and_only_its_scale_label_can_be_excluded(self):
        from process_rough_picture import _without_picture
        cam=matrix()
        item=dict(config='rough',transform=cam)
        label=dict(view='pic',kind=6,visible=3,linked='<VLSCALEV>')
        notes=[dict(view='main',kind=6),dict(view='',kind=7)]
        report=dict(views=dict(pic=item,main={}),auxiliary=notes+[label],records=['diameter'])
        self.assertEqual(_without_picture(report,self.previous),
                         dict(views={'main':{}},auxiliary=notes,records=['diameter']))
        self.assertIn('pic',report['views'])
        for bad in (dict(visible=1),dict(linked='keep'),dict(kind=7)):
            with self.assertRaises(ValueError):
                _without_picture(dict(report,auxiliary=[dict(label,**bad)]),self.previous)
        cam[10]+=.001
        with self.assertRaises(ValueError):_without_picture(report,self.previous)

    def test_exclude_other_processes_before_access_to_the_native_application(self):
        from process_rough_picture import reflow
        for stage in ('design','fixture','plate_blanking'):
            with self.assertRaisesRegex(ValueError,'仅对粗加图'):
                reflow(None,None,stage=stage,api={},previous=None,refresh=None,
                       capture=None,before=None,fixed=None,frame=None)


class Placement(TestCase):
    frame=[4.,3.,194.,142.]
    busy=[[45.,3.,194.,39.],[8.,46.,121.,127.]]

    def test_dimensioned_views_first(self):
        original=deepcopy(self.busy)
        large=fit(self.frame,[205.,176.],self.busy)
        small=fit(self.frame,[205.,176.],self.busy+[[4.,20.,45.,39.]])
        self.assertEqual(original,self.busy)
        self.assertTrue(large['corner'] and small['corner'])
        self.assertLess(small['factor'],large['factor'])
        self.assertLessEqual(small['box'][3],18.)
        for row in (small,large):
            x,y,u,v=row['box']
            self.assertAlmostEqual((u-x)/(v-y),205/176)
            verify_space(self.frame,row['box'],self.busy)

    @skipUnless(np is not None,'Full-page occupancy scan uses NumPy')
    def test_corner_unavailable_reuse_other_white_space(self):
        busy=self.busy+[[4.,3.,45.,46.]]
        result=fit(self.frame,[116.,83.],busy)
        self.assertFalse(result['corner'])
        verify_space(self.frame,result['box'],busy)

    @skipUnless(np is not None,'Full-page occupancy scan uses NumPy')
    def test_no_space_does_not_change_sheet(self):
        frame=[1,1,19,21]
        with self.assertRaisesRegex(ValueError,'保留二维'):
            fit(frame,[160.,120.],[frame])
        self.assertEqual(frame,[1,1,19,21])

    def test_exact_standard_ratio_at_both_preferred_limits(self):
        for denominator in (3,6,15,30,60,150,300,600):
            span=[24.*denominator,22.*denominator]
            with self.subTest(denominator=denominator):
                r=fit(self.frame,span,self.busy)
                self.assertEqual(r['ratio'],[1.,float(denominator)])
                x,y,u,v=r['box']
                self.assertAlmostEqual(u-x,24.)
                self.assertAlmostEqual(v-y,22.)
                verify_space(self.frame,r['box'],self.busy)

    def test_just_over_one_limit_must_still_shrink(self):
        for width,height in [(144.001,132.),(144.,132.001)]:
            r=fit(self.frame,[width,height],self.busy)
            self.assertEqual(r['scale'],'1:10')
            verify_space(self.frame,r['box'],self.busy)

    def test_decimal_pocket_preserves_exact_clearance_on_both_axes(self):
        frame=[0.,0.,160.,140.]
        for right,top,scale in [(93.71,93.01,'1:3'),(93.7099,93.01,'1:4'),
                                (93.71,93.0099,'1:4')]:
            fixed=[[0.,0.,70.9,140.],[right,0.,160.,140.],
                   [70.9,0.,right,72.6],[70.9,top,right,140.]]
            r=fit(frame,[56.43,49.23],fixed)
            self.assertEqual(r['scale'],scale)
            verify_space(frame,r['box'],fixed)

    def test_fractional_gap_keeps_larger_scale_without_a_millimetre_grid(self):
        frame=[0.,0.,100.,80.]
        busy=[[0.,0.,31.25,80.],[55.39,0.,100.,80.],
              [31.25,0.,55.39,22.08],[31.25,44.21,55.39,80.]]
        r=fit(frame,[200.,180.],busy)
        self.assertEqual(r['scale'],'1:10')
        self.assertFalse(r['corner'])
        self.assertEqual(r['box'],[33.25,24.08,53.25,42.08])
        verify_space(frame,r['box'],busy)

    def test_native_pick_margin_can_force_a_sideways_move(self):
        def clamp(box,ratio):
            x,y,r,t=box
            return [x,max(y,8.3),r,t+max(0,8.3-y)]
        fixed=[[0.,26.7,31.21,55.],[0.,0.,20.27,55.],[0.,0.,80.,3.]]
        r=fit([0.,0.,80.,55.],[200.,180.],fixed,register=clamp)
        self.assertEqual(r['scale'],'1:10')
        self.assertGreaterEqual(r['box'][0],33.20)
        verify_space([0.,0.,80.,55.],r['box'],fixed)

    def test_uses_actual_frame_not_fixed_a4_position(self):
        a=fit(self.frame,[183.,117.],[])
        b=fit([29.,17.,319.,227.],[183.,117.],[])
        self.assertEqual(a['ratio'],b['ratio'])
        for i,(x,y) in enumerate(zip(a['box'],b['box'])):
            self.assertAlmostEqual(y-x,(25.,14.)[i%2])

    def test_native_border_adjustment_must_trigger_another_fit(self):
        trial=[]
        def clamp(box,ratio):
            trial.append(ratio)
            x,y,u,v=box
            y0=max(y,11.)
            return [x,y0,u,v-y+y0]
        fixed=[[4.,22.,45.,39.]]
        result=fit(self.frame,[176.,164.],fixed,register=clamp)
        self.assertGreater(len(trial),1)
        self.assertTrue(result['corner'])
        self.assertGreaterEqual(result['box'][1],11.)
        self.assertLessEqual(result['box'][3],20.)
        self.assertLess(result['factor'],trial[0][0]/trial[0][1])
        self.assertEqual(result['ratio'],trial[-1])

    def test_true_spherical_silhouette_is_not_the_projection_of_a_cube(self):
        class Ball:
            def GetExtremePoint(self,*d):
                return [True]+[.048*x+.001 for x in d]
        m=matrix()
        self.assertTrue(isometric(m))
        b=projected_limits([Ball()],m)
        self.assertAlmostEqual(b[2]-b[0],96.)
        p=project(b,m)
        self.assertAlmostEqual(p[3]-p[1],9.6)
        self.assertAlmostEqual((p[2]+p[0])/2,60.)

    def test_no_trimetric_or_degenerate_transform(self):
        for pos,val in [(2,0.),(12,-.5),(3,float('nan')),(8,-1/sqrt(3))]:
            m=matrix()
            m[pos]=val
            self.assertFalse(isometric(m))
        with self.assertRaises(ValueError):projected_limits([],matrix())

    def test_invalid_measurements(self):
        for extent in ([4.,0.],[False,11.],[float('inf'),1.],[7]):
            with self.assertRaises(ValueError):fit(self.frame,extent,self.busy)
        with self.assertRaises(ValueError):verify_space(self.frame,[3,6,19,24],[])
        with self.assertRaises(ValueError):verify_space(self.frame,[11,12,49,41],self.busy)

    def test_other_process_not_run(self):
        for stage in ('plate_blanking','design','fixture','finish_turning'):
            with self.assertRaisesRegex(ValueError,'仅对粗加图'):
                finish(None,None,stage=stage,frame=None,fixed=None,api={},refresh=None,before=None)

    def test_only_named_views_own_auto_scale_can_be_hidden(self):
        label=NS(GetType=6,GetSpecificAnnotation=NS(PropertyLinkedText='<VLSCALEV>'),Visible=1)
        v=NS(GetAnnotations=[label])
        with self.assertRaises(ValueError):_no_labels(v,new=False)
        _no_labels(v,new=True)
        self.assertEqual(label.Visible,3)
        _no_labels(v,new=False)
        label.GetSpecificAnnotation.PropertyLinkedText='leave this note'
        label.Visible=1
        with self.assertRaises(ValueError):_no_labels(v,new=True)
        self.assertEqual(label.Visible,1)

    def test_reuse_only_excludes_exact_known_picture_from_2d(self):
        from process_turning_projection import _working
        doc=NS(GetType=3,GetEditSheet=True,GetSheetNames=['one'],
               GetCurrentSheet=NS(GetName='one',GetTemplateName='draft',GetProperties2=[0]*7))
        model=NS(GetPathName='test.sldprt',ConfigurationManager=NS(ActiveConfiguration=NS(Name='op')))
        props=dict(GetVisible=True,ReferencedDocument=model,ReferencedConfiguration='op',GetBaseView=None,
                   GetAlignment=0,UseSheetScale=False,Type=7,GetAnnotations=[])
        main=NS(**props,GetName2='main',ModelToViewTransform=NS(ArrayData=[1,0,0,0,1,0,0,0,1,.01,.02,0.,.25]))
        view=NS(**props,GetName2='small',GetOrientationName='*Isometric',ModelToViewTransform=NS(ArrayData=matrix()))
        api=dict(blank=lambda doc:[main,view])
        ticket=dict(name='small',orientation='*Isometric',config='op',matrix=matrix())
        self.assertEqual(_working(doc,model,api,ticket),[main])
        self.assertEqual(_working(doc,model,api,None),[main,view])
        for bad in [dict(name='other'),dict(orientation='left'),dict(config='finished')]:
            with self.assertRaises(ValueError):_working(doc,model,api,dict(ticket,**bad))
        view.ModelToViewTransform.ArrayData[9]+=.003
        with self.assertRaises(ValueError):_working(doc,model,api,ticket)
        with self.assertRaises(ValueError):_working(doc,model,dict(blank=lambda doc:[main]),ticket)

    def test_duplicate_and_wrong_configuration(self):
        doc=NS(GetType=3,GetEditSheet=True,GetSheetNames=['one'])
        model=NS(GetPathName='test.sldprt',ConfigurationManager=NS(ActiveConfiguration=NS(Name='op')))
        view=NS(GetVisible=True,ReferencedDocument=model,ReferencedConfiguration='op',
                ModelToViewTransform=NS(ArrayData=matrix()))
        with self.assertRaises(ValueError):
            _state(doc,model,dict(blank=lambda d:[view,view]))
        view.ReferencedConfiguration='final'
        with self.assertRaisesRegex(ValueError,'配置'):
            _state(doc,model,dict(blank=lambda d:[view]))


@skipUnless(np is not None,'Native print checks require NumPy')
class Display(TestCase):
    @staticmethod
    def canvas():
        a=np.zeros((570,761),bool)
        a[20:551,[20,740]]=True
        a[[20,550],20:741]=True
        return a

    def test_actual_dimension_ink_can_bound_a_gap_with_less_than_one_pixel_to_spare(self):
        frame=[0.,0.,72.,53.]
        a=self.canvas()
        a[180:420,291]=True
        a[399,275:610]=True
        paper=Paper(a,frame,frame)
        busy=[[0.,0.,27.,53.],[51.29,0.,72.,53.],
              [27.,0.,51.29,15.],[27.,37.29,51.29,53.]]
        r=fit(frame,[200.,180.],busy,paper=paper)
        self.assertEqual(r['scale'],'1:10')
        self.assertAlmostEqual(r['box'][0],29.2)
        self.assertAlmostEqual(r['box'][1],17.2)
        self.assertEqual(paper.count(r['box'],2.),0)
        verify_space(frame,r['box'],busy,paper=paper)

    def test_corner_limits_are_from_one_real_pixel_not_two_different_marks(self):
        frame=[0.,0.,72.,53.]
        a=self.canvas()
        a[340,130]=a[480,210]=True
        paper=Paper(a,frame,frame)
        box=[6.,5.,24.,23.]
        self.assertEqual(paper.count(box,2.),2)
        right,top=paper.blocking_corner(box,2.)
        self.assertAlmostEqual(right,21.1)
        self.assertAlmostEqual(top,9.1)
        self.assertIsNone(paper.blocking_corner([22.,10.,40.,28.],2.))
        self.assertIsNotNone(paper.blocking_corner([6.,top,24.,top+18.],2.))

    def test_before_after_and_whitespace(self):
        from struct import pack
        frame=[2.,2.,76.,53.]
        a=np.zeros((550,780),bool)
        a[20:531,[20,760]]=True
        a[[20,530],20:761]=True
        a[388:490,144:152]=True
        a[217:256,435:483]=True
        with TemporaryDirectory() as d:
            before,after=Path(d)/'before.bmp',Path(d)/'after.bmp'
            def save(p,ink):
                raw=np.repeat(np.where(ink,0,255).astype(np.uint8)[:,:,None],3,axis=2).tobytes()
                p.write_bytes(b'BM'+pack('<IHHIIiiHHI',54+len(raw),0,0,54,40,780,-550,1,24,0)+bytes(20)+raw)
            save(before,a)
            paper=Paper.open(before,frame,frame)
            direct=fit(frame,[176.,153.],[])
            self.assertGreater(paper.count(direct['box']),0)
            placed=fit(frame,[176.,153.],[],paper=paper)
            self.assertEqual(paper.count(placed['box'],2.),0)
            verify_space(frame,placed['box'],[],paper=paper)
            b=a.copy()
            b[340:451,175:274]=True
            save(after,b)
            item=[17.5,10.,27.3,21.]
            self.assertEqual(compare_print(before,after,frame,item)['changed_outside'],0)
            b[222,447]=False
            save(after,b)
            with self.assertRaises(ValueError):compare_print(before,after,frame,item)
            b[222,447]=True
            b[220,220]=True
            save(after,b)
            with self.assertRaises(ValueError):compare_print(before,after,frame,item)
