from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as Obj
from dimension_evidence import check
import native_section_scope as native
import review_plan


def spec(*components):
    return dict(kind='section_scope',id='section',normal=[0,-2,0],point=[0,4,0],
                parts=list(components))


def axial(name,role,**kw):
    return {**dict(name=name,role=role,point=[3,4,5],direction=[0,0,-1]),**kw}


class Scope(TestCase):
    def test_ring_geometry_does_not_imply_a_function(self):
        obj=spec(axial('A','washer',shown='cut'),axial('B','spacer',shown='uncut'),
                 axial('C','ring'),axial('D','unknown'))
        results=review_plan.review({'evidence_checks':[obj]})
        out=results['evidence'][0]
        self.assertEqual(out['exclude'],['A'])
        self.assertEqual(out['issues'],['A:use_uncut','B:use_cut','C:confirm_function',
                                        'D:confirm_function'])
        self.assertIn('隔套',results['ai_review']['tasks'][0]['reason'])

    def test_longitudinal_section_uses_selected_features_of_solid_shaft(self):
        d=check(spec(axial('shaft','solid_shaft',reveal=['socket','keyseat'],shown='uncut'),
                     axial('key','key'),axial('sleeve','sleeve'),axial('tail','hollow_shaft')))
        self.assertEqual(d['local'],['shaft'])
        self.assertEqual(d['issues'],['shaft:use_local'])
        self.assertEqual(d['exclude'],['key'])
        self.assertEqual(d['parts'][0]['reveal'],['socket','keyseat'])
        self.assertEqual(d['parts'][3]['mode'],'cut')

    def test_orientations_and_unverified_axes(self):
        roles=['bolt','stud','screw','washer','pin','solid_handle','nut','solid_rod']
        d=check(spec(*(axial(s,s) for s in roles)))
        self.assertEqual(d['exclude'],roles)
        t=check(spec(*(axial(s,s,direction=[0,1,0]) for s in roles)))
        self.assertTrue(all(r['mode']=='cut' for r in t['parts']))
        self.assertEqual(check(spec(axial('a','key',point=[0,4.05,8]),axial('b','pin',direction=[0,1,1]),
                               dict(role='bolt',name='c')))['issues'],
                         ['a:eccentric_cut','b:oblique_cut','c:confirm_axis'])

    def test_region_does_not_exclude_the_entire_gear_or_housing(self):
        json=spec(axial('teeth','tooth'),axial('hub','piece'),
                  axial('web','web',direction=[0,4,0]),axial('rib','rib'),axial('valve','ball'))
        result=check(json)
        self.assertEqual(result['exclude'],['valve'])
        self.assertEqual(result['regional'],['teeth','web','rib'])
        self.assertEqual([p['mode'] for p in result['parts']],['uncut','cut','uncut','cut','uncut'])

    def test_incomplete_evidence(self):
        a=axial('a','washer')
        for obj in [spec(a,a),spec(),spec(dict(a,role='widget')),spec(dict(a,direction=[0,0,0])),
                    spec(dict(a,point=[0,1,False])),spec(dict(a,shown='yes')),spec(dict(a,id=2)),
                    spec(axial('c','bush',reveal=['detail']))]:
            with self.assertRaises(ValueError):check(obj)

    def test_arrow_stubs_are_accepted_but_a_bent_trace_is_not(self):
        parent=Obj(Angle=0.,Position=[.3,.4],ModelToViewTransform=Obj(
            ArrayData=[1,0,0,0,1,0,0,0,1,.31,.39,0,.5,0,0,0]))
        view=Obj(ModelToViewTransform=Obj(ArrayData=[1,0,0,0,0,1,0,-1,0,.30,.5,0,.5]))
        line=Obj(GetPartialSection=False,IsAligned=False,GetDisplayOnlySurfaceCut=False,
                 GetLineInfo=[-.05,-.016,0.,-.048,-.016,0.,.05,-.016,0.,.048,-.016,0.])
        n,p=native._plane(parent,view,line)
        self.assertEqual(n,(0,1,0))
        self.assertAlmostEqual(p[1],4.)
        line.GetLineInfo[-2]=-.011
        with self.assertRaises(ValueError):native._plane(parent,view,line)

    def test_readback_follows_geometry_not_patch_count(self):
        w=native._witness(((0,0,0),(0,0,5),3.,8.),lambda p:p,(0,1,0),(0,0,0))
        w['cut']=True
        s=Obj(GetFaceHatches=[Obj(Face=Obj(GetBox=[x*.001 for x in t],GetArea=25.e-6),
                                    Pattern='hatch',SolidFill=False) for t in w['boxes']])
        self.assertEqual(native._check_lining(s,{'R':w}),['R'])
        s.GetFaceHatches.reverse()
        self.assertEqual(native._check_lining(s,{'R':w}),['R'])
        s.GetFaceHatches[0].Face.GetArea=24.e-6
        with self.assertRaises(ValueError):native._check_lining(s,{'R':w})
        s.GetFaceHatches[0].Face.GetArea=25.e-6
        s.GetFaceHatches[0].Face.GetBox[0]+=.016
        with self.assertRaises(ValueError):native._check_lining(s,{'R':w})

    def test_transverse_disk_not_interchangeable_with_the_hole_around_it(self):
        from math import pi
        def witness(r,R):
            x=native._witness(((0.,0.,0.),(0.,0.,20.),r,R),
               lambda p:(4.,6.-p[2],8.),(0,1,0),(0,0,0))
            return dict(x,cut=True)
        pin=witness(0.,3.)
        ring=witness(3.,7.)
        self.assertEqual(pin['boxes'],[(1.,0.,5.,7.,0.,11.)])
        self.assertEqual(pin['profile'],'disk')
        self.assertAlmostEqual(ring['area'],40*pi)
        def hatch(w):
            face=Obj(GetBox=[x*.001 for x in w['boxes'][0]],GetArea=w['area']*1.e-6)
            return Obj(Face=face,Pattern="steel",SolidFill=False)
        both=dict(pin=pin,ring=ring)
        s=Obj(GetFaceHatches=[hatch(ring),hatch(pin)])
        self.assertEqual(native._check_lining(s,both),['pin','ring'])
        s.GetFaceHatches.pop()
        with self.assertRaises(ValueError):native._check_lining(s,both)
        s.GetFaceHatches.append(hatch(pin))
        s.GetFaceHatches[0].Face.GetArea=49.e-6*pi
        with self.assertRaises(ValueError):native._check_lining(s,both)

    def test_neither_end_face_nor_offset_is_a_full_cut(self):
        g=((0,0,0),(0,0,14),0.,5.)
        for normal,point in [((0,0,1),(0,0,14)),((0,0,-1),(0,0,15)),((1,0,0),(.1,0,0))]:
            self.assertIsNone(native._witness(g,lambda x:x,normal,point))
        b=native._witness(g,lambda x:x,(1,0,0),(0,0,7))
        self.assertEqual(b['boxes'],[(0,-5,0,0,5,14)])
        self.assertEqual(b['area'],140)
        b['cut']=False
        h=Obj(Face=Obj(GetBox=[0,-.005,0,0,.005,.014],GetArea=.00014),Pattern='section',SolidFill=False)
        with self.assertRaises(ValueError):native._check_lining(Obj(GetFaceHatches=[h]),{'shaft':b})

    def test_verify_complete_wall_not_two_end_silhouettes(self):
        from math import pi
        def face(z):
            e=Obj(GetCurve=Obj(IsCircle=True,CircleParams=[0,0,z,0,0,1,.004]))
            return Obj(GetSurface=Obj(Identity=4001),GetArea=16.e-6*pi,GetEdges=[e])
        w=Obj(GetSurface=Obj(Identity=4002,CylinderParams=[0,0,0,0,0,1,.004]),
              GetArea=2*pi*.004*.022)
        faces=[face(.022),w,face(0.)]
        self.assertEqual(native._cylinder(faces)[2:],(0.,4.))
        w.GetArea*=.9
        self.assertIsNone(native._cylinder(faces))

    def test_head_to_head_and_radial_contact_require_a_shared_length(self):
        def bar(x0,x1,r=0,R=5):
            return native._witness(((x0,0,0),(x1,0,0),r,R),lambda x:x,(0,0,1),(0,0,0))
        a=bar(0,10)
        for b in (bar(-2,0),bar(10,30),bar(1,5,5,9),bar(-5,5,5,8)):
            self.assertTrue(native._touch(a,b))
            self.assertTrue(native._touch(b,a))
        for b in (bar(10,30,5,8),bar(12,25),bar(-1,2,6,8),bar(3,5,0,3)):
            self.assertFalse(native._touch(a,b))

    def test_angle_wrap_scale_and_one_style_per_part(self):
        from math import pi
        def ring(r,R):
            return native._witness(((0,0,-4),(0,0,4),r,R),lambda x:x,(0,0,1),(0,0,0))
        shapes={'a':ring(0,5),'b':ring(5,7),'c':ring(8,10)}
        styles={'a':[('p',0,1)],'b':[('p',pi,1)],'c':[('p',0,1)]}
        with self.assertRaises(ValueError):native._contrast(shapes,styles)
        styles['b']=[('p',pi/2,1)]
        self.assertEqual(native._contrast(shapes,styles),[['a','b']])
        styles['b']=[('p',pi,1.5)]
        self.assertEqual(native._contrast(shapes,styles),[['a','b']])
        styles['b'].append(('p',0,1.))
        with self.assertRaises(ValueError):native._contrast(shapes,styles)

    def test_alternation_is_explicit_reused_and_read_back(self):
        calls=[]
        line=Obj(GetAutoHatch=False)
        def set_value(v):
            calls.append(v)
            line.GetAutoHatch=v
        line.SetAutoHatch=set_value
        plan=dict(identities={},stamp=(),before=[],after=[],lining={},result=dict(issues=[],local=[]))
        v=Obj(GetNextView=None)
        d=Obj(GetType=3,GetFirstView=v,IsOpenedReadOnly=False)
        def write():
            return native.apply(d,v,plan,require_copy=lambda doc:self.assertIs(d,doc))
        with patch.object(native,'_match',return_value=(line,{},[])):
            self.assertFalse(write())
            plan['alternate']=True
            self.assertTrue(write())
            self.assertFalse(write())
            self.assertEqual(calls,[True])
            self.assertEqual(native.verify(v,plan)['hatch_contacts'],[])
            line.GetAutoHatch=False
            with self.assertRaises(ValueError):native.verify(v,plan)

    def test_preserve_unrelated_exclusions_and_dont_rewrite(self):
        edits=[]
        line=Obj(SetExcludedComponents=lambda values:edits.append(values) or True)
        names={'a':1,'b':2,'old':3}
        snap=line,(0,1,0),(0,4,0),names,names,{'old','a'},('stamp',)
        fake=Obj(GetNextView=None)
        d=Obj(GetType=3,GetFirstView=fake,IsOpenedReadOnly=False)
        def apply(plan):
            return native.apply(d,fake,plan,require_copy=lambda doc:self.assertIs(doc,d),dispatch_array=list)
        with patch.object(native,'_read',return_value=snap) as read,patch.object(native,'_coaxial',
                return_value=((0,4,0),(1,0,0),None)),patch.object(native,'_transform',
                return_value=[1,0,0,0,1,0,0,0,1,0,0,0,1]):
            keys={n:(n,i,'same','top',()) for n,i in names.items()}
            read.return_value=(*snap[:4],keys,*snap[5:])
            plan=native.prepare(fake,{'a':'spacer','b':'washer'})
            self.assertTrue(apply(plan))
            self.assertEqual(edits,[[2,3]])
            read.return_value=(*snap[:4],keys,{'old','b'},snap[6])
            self.assertFalse(apply(plan))
            self.assertEqual(native.verify(fake,plan)['excluded'],['b','old'])
            read.return_value=(*snap[:4],keys,{'old','b'},('moved',))
            with self.assertRaises(ValueError):apply(plan)
            self.assertEqual(len(edits),1)
