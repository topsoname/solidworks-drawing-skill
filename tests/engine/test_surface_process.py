"""Recover the stored process. Identical visible Ra is insufficient."""
from types import SimpleNamespace as NS
import unittest
from surface_process import capture, plain, parameters, verify
from turret_finish_layout import apply_direct


def symbol(typ=1,lay=0,fields=('','','','','1.6')):
    return NS(GetSymbolType=typ,GetDirectionOfLay=lay,Grinding=False,GOSTNotation=False,
              GetSymbolAllAround=False,GetSymbolSurfaceTexture=-1,
              GetText=lambda n:fields[n-1] if n<=len(fields) else '')


class ShopSurface(unittest.TestCase):
    def test_native_symbol_lay_indices(self):
        for x,y in zip('=⊥XMCRP',[4,5,2,3,1,6,7]):
            self.assertEqual(parameters(.8,dict(lay=x))[1],y)
        self.assertEqual(parameters(.8,{})[1],0)
        for token in ('p','+','c','rad','Rz'):
            with self.assertRaises(ValueError):
                parameters(.8,dict(lay=token))

    def test_maximum_is_not_interchangeable_with_an_ordinary_limit(self):
        a=parameters(1.6,dict(ra_rule='max'))
        self.assertEqual(a[2][7:10],['Ra max 1.6','',''])
        self.assertNotEqual(a,parameters(1.6,{},modern=True))
        self.assertFalse(plain(verify(symbol(fields=a[2]),a)))
        two=parameters(.8,dict(rz_um=3.2,rz_rule='max'))
        self.assertEqual(two[2][7:10],['Ra 0.8','Rz max 3.2',''])
        only=parameters(None,dict(rz_um=4.,rz_rule='max',sampling_mm=.8))
        self.assertEqual(only[2][7],'-0.8/Rz max 4')
        for bad in (dict(rz_rule='max'),dict(ra_rule='M'),dict(ra_rule=1)):
            with self.assertRaises(ValueError):parameters(1.,bad)
        with self.assertRaises(ValueError):parameters(1.,dict(ra_rule='max'),modern=False)
        with self.assertRaises(ValueError):parameters(None,dict(ra_rule='max',rz_um=3.))

    def test_method_and_allowance_order(self):
        args=parameters(.4,dict(lay='perpendicular',method='磨削',allowance_mm=.15,sampling_mm=.8))
        self.assertEqual(args,(1,5,['0.15','','磨削','0.8','0.4','','']))
        observed=verify(symbol(lay=5,fields=['0.15','磨削','0.8','','0.4']),args)
        self.assertFalse(plain(observed))
        with self.assertRaises(ValueError):
            verify(symbol(lay=5,fields=args[2]),args)

    def test_preserve_hidden_process_values(self):
        self.assertTrue(plain(verify(symbol(),parameters(1.6,{}))))
        for attr,value in [('GetSymbolType',0),('GetDirectionOfLay',2),
                           ('GetSymbolSurfaceTexture',3),('GetSymbolAllAround',True),
                           ('Grinding',True),('GOSTNotation',True)]:
            target=symbol()
            setattr(target,attr,value)
            self.assertFalse(plain(capture(target)))
            with self.assertRaises(ValueError):verify(target,parameters(1.6,{}))

    def test_prohibition_without_grade_is_not_an_empty_finish(self):
        cfg=parameters(None,dict(removal='prohibited'))
        self.assertFalse(plain(verify(symbol(2,fields=[]),cfg)))
        with self.assertRaises(ValueError):parameters(None,{})
        with self.assertRaises(ValueError):parameters(None,dict(removal='prohibited',allowance_mm=.2))

    def test_keep_rich_symbols_in_place(self):
        for sf in [symbol(2),symbol(lay=3),symbol(fields=['','LAP','','','1.6'])]:
            ann=NS(GetType=7,GetAttachedEntities3=[object()],GetLeaderCount=1,
                   GetSpecificAnnotation=sf)
            self.assertIs(apply_direct(None,ann,{},model=None,rough=None,remove=None,
                                       ddtext=lambda ann:['1.6']),ann)

    def test_modern_display_slots_and_process(self):
        from surface_process import insert, verify_display
        data={}
        sf=symbol(1,5)
        sf.GetText=lambda i:data.get(i,'')
        def set_text(i,v):data[i]=v;return True
        sf.SetText=set_text
        def add(typ,style,x,y,z,lay,arrow,*slots):
            self.assertEqual((typ,style,x,y,z,lay,arrow),(1,0,.01,.02,0.,5,0))
            self.assertEqual(slots,('0.15','','磨','','','',''))
            data.update({1:slots[0],2:slots[2]})
            return sf
        ext=NS(InsertSurfaceFinishSymbol3=add)
        process=dict(lay='perpendicular',method='磨',sampling_mm=.8,allowance_mm=.15,rz_um=6.3)
        args=parameters(.4,process,modern=True)
        wrapped=insert(ext,0,10,20,args)
        self.assertEqual((data[8],data[9]),('-0.8/Ra 0.4','-0.8/Rz 6.3'))
        record=capture(wrapped)
        self.assertFalse(plain(record))
        verify_display(record,['<LAY-PERP>','磨','0.15','-0.8/Ra 0.4','-0.8/Rz 6.3'])
        with self.assertRaises(ValueError):verify_display(record,['磨','0.15','-0.8/Ra 0.4'])
        with self.assertRaises(ValueError):parameters(.4,process,modern=False)
        with self.assertRaises(ValueError):parameters(None,dict(removal='prohibited',sampling_mm=.8))

    def test_saved_but_hidden_old_parameter(self):
        from surface_process import verify_display
        old=capture(symbol())
        with self.assertRaises(ValueError):verify_display(old,[])
        verify_display(old,['1.6'])
        old['fields'][7]='Ra 1.6'
        self.assertFalse(plain(old))
        with self.assertRaises(ValueError):verify_display(old,['Ra 1.6','1.6'])
        verify_display(capture(symbol(2,fields=[])),[])

    def test_preserve_single_ra_label_without_accepting_rz(self):
        from surface_process import prepare,ra_value
        ext=NS(GetUserPreferenceToggle=lambda k,opt:k==222 and not opt)
        args=prepare(ext,'0.80',None)
        self.assertEqual(args[2][7],'Ra 0.80')
        self.assertEqual(args,prepare(ext,'Ra 0.80',None))
        rec=capture(symbol(fields=['']*7+['Ra 0.80']))
        self.assertEqual(ra_value('Ra 0.80',rec),'0.80')
        self.assertIsNone(ra_value('Ra 0.8',rec))
        for label in ('Rz 0.80','0.80','Ra 0','Ra 0.8 max','U Ra 0.8','-2.5/Ra 0.8'):
            rec['fields'][7]=label
            self.assertFalse(plain(rec))
            self.assertIsNone(ra_value(label,rec))
        self.assertEqual(prepare(ext,None,{'rz_um':10})[2][7],'Rz 10')
        self.assertRaises(ValueError,prepare,ext,'Rz 1.6',None)

    def test_only_a_new_blank_drawing_can_switch_modes(self):
        from surface_process import configure_new,GB131
        pref={}
        def setopt(k,n,value):pref[k,n]=value;return True
        ext=NS(GetUserPreferenceToggle=lambda k,n:pref.get((k,n),False),
               SetUserPreferenceToggle=setopt)
        sheet=NS(GetAnnotations=(),GetNextView=None)
        model=NS(Extension=ext,GetFirstView=sheet,GetPathName='previous',GetSheetNames=['Sheet1'])
        self.assertFalse(configure_new(model,None))
        with self.assertRaises(ValueError):configure_new(model,GB131)
        model.GetPathName=''
        sheet.GetAnnotations=[NS(GetType=7)]
        with self.assertRaises(ValueError):configure_new(model,GB131)
        self.assertEqual(pref,{})
        sheet.GetAnnotations=[]
        self.assertTrue(configure_new(model,GB131))
        self.assertEqual(pref,{(222,0):True})
        self.assertRaises(ValueError,configure_new,model,'unsupported')

    def test_current_layout_reads_display_and_keeps_explicit_labels(self):
        from test_finish_coverage import pair
        from turret_surfaces import analyze_surfaces
        data=pair()
        item=data[4]['left'][0]
        item['text'][0][0]='Ra 0.8'
        item['process']=capture(symbol(fields=['']*7+['Ra 0.8']))
        result=analyze_surfaces(*data,requirements={823:.8,117:3.2},explicit_ra=True)
        self.assertEqual(result['coverage']['verified'],[823])
        self.assertEqual(result['finishes'][0]['ra'],'Ra 0.8')
        for label in ('Rz 0.8','Ra 0.4','0.8'):
            item['process']['fields'][7]=label
            result=analyze_surfaces(*data,requirements={823:.8},explicit_ra=True)
            self.assertEqual(result['coverage']['unplanned'],[823])
            self.assertFalse(result['finishes'])

    def test_both_orientations_account_for_the_bar(self):
        from turret_surfaces import _lane
        import math
        before,after,turn=_lane(1,1,3.5,'Ra 12.5')
        self.assertGreater(after,22)
        self.assertEqual(turn,{'angle':0})
        self.assertEqual(_lane(1,-1,3.5,'Ra 12.5'),(after,before,{'angle':math.pi}))
        self.assertEqual(_lane(0,1,3.5,'Ra 12.5'),(after,before,{'angle':1.5*math.pi}))
        self.assertEqual(_lane(0,-1,3.5,'Ra 12.5'),(before,after,{'angle':.5*math.pi}))

    def test_bogus_enums_and_ranges(self):
        for val,process in [(0,{}),('NaN',{}),(-1.,{}),(.8,dict(lay='guess')),
                            (.8,dict(method='BAD\nVALUE')),(.8,dict(noSuchOption=1)),
                            (.8,dict(sampling_mm=False)),(.8,dict(removal=''))]:
            with self.assertRaises(ValueError):parameters(val,process)
