import unittest
from types import SimpleNamespace
from association_guard import AssociationError
from turret_hole_intent import profile, hole_text
from turret_drill_text import thread, Z, D
from turret_production import verify_text, verify_emitted
from turret_engine import _thread
from turret_mount_holes import _hole
from thread_specs import parts, normalized, identity, depth_only

class MetricPitch(unittest.TestCase):
    def test_equivalent_spelling(self):
        for size in ['M20 x 1.50','M20X1.500','M20×1.5','M20x1.5']:
            self.assertEqual(_thread(dict(FastenerSize=size)),'M20x1.5')
            self.assertEqual(normalized(size+' - 6H - LH'),'M20x1.5-6H-LH')
        self.assertNotEqual(normalized('M20'),normalized('M20x2.5'))
        self.assertIsNone(parts('M20x0'))
        self.assertIsNone(parts('M20x3(P1.5)'))
        self.assertEqual(_thread(dict(FastenerSize='1/4',Type=37,Standard2=13,FastenerType2=360)),'Rc1/4')
        with self.assertRaises(ValueError):_thread(dict(FastenerSize='1/4',Type=37))
        self.assertEqual(normalized('G1/4'),'G1/4')

    def hole(self):
        h=_hole(7,dict(feature='port',ThreadClass='6H',ThreadDepth=13.,TapDrillDepth=19.,
                       FastenerSize='M20 x 1.50'),'thread',18.5,[1,2,3],[0,0,1])
        h.update(bore_through=False,tap_through=False,stages=[],thread_end=0,mouth_diameter=18.5)
        return h

    def test_unchanged_fields_and_real_pitch(self):
        h=self.hole()
        self.assertEqual(h['thread_class'],'6H')
        self.assertIn('<hw-threaddesc>',hole_text([h])[0])
        for size in ['M20X1.50','M20×1.5','M20 x 1.5']:
            verify_text('2-'+size+Z+'13'+D+'18.5'+Z+'19',h,2)
        for size in ['M20','M20x1','M20x1.5-LH','M20X1.5-6G','M20x1.52']:
            with self.assertRaises(AssociationError):
                verify_text(size+Z+'13'+D+'18.5'+Z+'19',h,1)

    def test_do_not_group_different_grades_or_pitch(self):
        h=self.hole()
        for d in [dict(thread_class='5H'),dict(spec='M20'),dict(spec='M20x1.0'),dict(spec='M20x1.5-LH')]:
            u=dict(h,**d)
            self.assertNotEqual(identity(u),identity(h))
            self.assertNotEqual(profile(u),profile(h))
            for fn in [thread,hole_text]:
                with self.assertRaises(ValueError):fn([h,u])

    def test_depth_fix_must_not_hide_a_different_fault(self):
        h=self.hole()
        label='M20X1.5'+Z+'12'+D+'18.5'+Z+'19'
        verify_text(depth_only(label,1,'13'),h,1)
        job=dict(members=[7],role='hole',schema=hole_text([h]))
        for v in [label.replace('M20X1.5','M20'),label.replace('18.5','17.5')]:
            b=SimpleNamespace(api={'ddtext':lambda ann:[v]})
            with self.assertRaisesRegex(AssociationError,'孔工序'):
                verify_emitted(b,None,job,dict(expected=h))

class NativeThreadEvidence(unittest.TestCase):
    def test_fine_thread_not_a_coarse_prefix(self):
        from turret_bore_policy import parse_callout
        from thread_specs import with_grade,readback
        from drawing_rules import through_text
        text='4-M18 × 1.50 - 6H - LH'+Z+'11\n'+D+'16.5'+Z+'20'
        result=parse_callout(text)
        self.assertEqual((result['spec'],result['grade'],result['count'],result['thread_depth']),
                         ('M18x1.5-LH','6H',4,11.))
        self.assertEqual(with_grade(result['spec'],result['grade']),'M18x1.5-6H-LH')
        self.assertEqual(readback('4-M18 X 1.50-6H-LH'+Z+'11'),'4-M18x1.5-6H-LH'+Z+'11')
        self.assertEqual(through_text(text,False,True),text.replace(Z+'11','').replace('\n','\r\n'))
        self.assertEqual(through_text(text,True,False),text.replace(Z+'20','').replace('\n','\r\n'))
        for raw in ['M18x1.5x25','M18x3(P1.5)','Tr32×12(P6)LH-7g','M18-6H?']:
            self.assertIsNone(parse_callout(raw)['spec'])
        self.assertEqual(parse_callout('G1/2A')['spec'],'G1/2A')
        self.assertEqual(parse_callout('1/8 Rc')['spec'],'Rc1/8')

    def test_wrong_gender_conflicting_major_or_pitch(self):
        from smart_dimensions import blueprint,make_hole_text
        from test_smart_dimensions import hole,displayed_count
        for spec in ['M16-5g6g','M16-6H6g','G1/2A','M16×60','M16x3(P1.5)']:
            with self.assertRaises(ValueError):_thread(dict(FastenerSize=spec))
        for conflict in [dict(ThreadDiameter=26.4),dict(ThreadClass='5G'),dict(ThreadClass='5g6g')]:
            with self.assertRaises(ValueError):_thread(dict(FastenerSize='M20×1.5-6H',**conflict))
        self.assertEqual(_thread(dict(FastenerSize='M20×1.5-6H',ThreadClass='2B')),'M20x1.5-6H')
        args=hole('3-M5X0.8'+Z+'7')
        with self.assertRaises(AssociationError):blueprint(*args)
        args[4]['op']['FastenerSize']='M5 × 0.80'
        item=blueprint(*args)
        self.assertEqual(make_hole_text(item,displayed_count(3))[1],
                         '<NUM_INST>-<hw-threaddesc>'+Z+'<hw-threaddepth>')
        args[1]['s']='3-M5X0.8'+Z+'8'
        with self.assertRaises(AssociationError):blueprint(*args)

    def test_pipe_standard_and_live_variable(self):
        from thread_specs import field_schema,thread_fields
        from turret_bore_policy import parse_callout
        from turret_production import _rows
        base=dict(FastenerSize='1/8',Type=37,ThreadDepth=7)
        for std,kind,label,field in [(13,360,'Rc1/8','Rc<hw-fstsze>'),(0,25,'1/8 NPT','<hw-fstsze> NPT')]:
            w=dict(base,Standard2=std,FastenerType2=kind)
            h=dict(kind='pipe',diameter=8.4328,bore_depth=27.,stages=[],**thread_fields(w))
            self.assertEqual(h['spec'],label)
            schema=field_schema((label,D+'<hw-tapdrldia>'+Z+'<hw-tapdrldepth>'),h)
            self.assertEqual(schema[0],field)
            text=''.join(_rows(schema,h))
            verify_text('3-'+text,h,3)
            p=parse_callout('3-'+text)
            self.assertEqual((p['count'],p['spec']),(3,label))
            with self.assertRaises((ValueError,AssociationError)):
                verify_text(text.replace(label,'G1/8'),h,1)
        for std,kind in [(None,None),(13,25),(0,360),(9,165)]:
            self.assertTrue(thread_fields(dict(base,Standard2=std,FastenerType2=kind))['thread_problem'])

    def test_exact_native_precision_without_override(self):
        from turret_production import _precise_variables
        v=SimpleNamespace(VariableName='hw-tapdrldia',Length=.0084328,Precision=-1)
        di=SimpleNamespace(GetHoleCalloutVariables=[v])
        a=SimpleNamespace(GetSpecificAnnotation=di)
        schema=('','<hw-tapdrldia>')
        _precise_variables(a,schema,dict(diameter=8.4328))
        self.assertEqual((v.Precision,v.Length),(4,.0084328))
        with self.assertRaises(AssociationError):_precise_variables(a,schema,dict(diameter=8.4382))
