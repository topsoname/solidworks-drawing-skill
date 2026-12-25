from unittest import TestCase
from process_rough_layout import choose_sheet, stock_diameter


class StraightRoughing(TestCase):
    def test_envelope_uses_actual_limiting_end(self):
        self.assertEqual(stock_diameter([34.3,28],1.6)['diameter'],37.5)
        self.assertEqual(stock_diameter([28,34.3],1.6,internal=True)['diameter'],24.8)
        with self.assertRaises(ValueError):stock_diameter([28,34.3],1.6,actual=37.49)
        with self.assertRaises(ValueError):stock_diameter([34.3,28],1.6,internal=True,actual=24.81)
        with self.assertRaises(ValueError):stock_diameter([4,9],2,internal=True)
        with self.assertRaises(ValueError):stock_diameter([4,9],-1.)
        with self.assertRaises(ValueError):stock_diameter([4,float('nan')],1.)

    def test_paper_excludes_implicit_depth_and_counts_isometric_footprint(self):
        main=dict(features={'profile','limits'},box=[8,74,144,172])
        side=dict(features={'depth'},box=[162,76,188,160])
        iso=[202,80,268,172]
        two=dict(paper='A4',frame=[6,65,290,181],readable=True,views=[main,side],isometric=iso)
        full=dict(main,features={'profile','depth','limits'})
        busy=dict(two,views=[full,side])
        best=dict(two,views=[full])
        large=dict(best,paper='A3')
        duplicate=dict(best,isometric=[110,76,182,140])
        unclear=dict(best,readable=False)
        lost=dict(two,views=[main])
        options=[lost,duplicate,unclear,large,two,busy,best]
        self.assertIs(choose_sheet(options,full['features'],keep_iso=True),best)
        self.assertIs(choose_sheet(options[:-2],full['features']),two)
        self.assertIs(choose_sheet(options[:4],full['features']),large)
        with self.assertRaises(ValueError):choose_sheet(options[:3],full['features'])

    def test_public_operation_check(self):
        import review_plan
        profile=dict(ends=[64.,60.],internal=False,side_stock=1.5,actual=67.)
        plan=dict(paper='A4',frame=[5,60,292,182],readable=True,
                  views=[dict(features=['shaft'],box=[20,80,170,160])],
                  isometric=[185,80,270,160])
        data=dict(resolution=.001,holes=[],callouts=[],deferred_tapers=[profile],
                  paper_options=[plan],required_features=['shaft'],keep_isometric=True)
        with self.assertRaises(ValueError):review_plan.review(data)
        data['no_openings_confirmed']=True
        checked=review_plan.review(data)
        self.assertEqual(checked['rough_straights'][0]['minimum_stock'],1.5)
        self.assertEqual(checked['layout']['paper'],'A4')
        self.assertFalse(checked['manufacturing_approved'])
        profile['actual']=66.9
        with self.assertRaises(ValueError):review_plan.review(data)

    def test_placement_minimises_large_empty_strip(self):
        plan=dict(paper='A4',frame=[10,60,290,180],readable=True,
                  views=[dict(features={'front'},box=[20,70,150,170])])
        small=dict(plan,isometric=[160,95,194,143])
        large=dict(plan,isometric=[182,80,270,160])
        self.assertIs(choose_sheet([small,large],{'front'},keep_iso=True),large)


class OperatorViewSelection(TestCase):
    def setUp(self):
        self.front=dict(kind='main',features=['outside','limits'],box=[15,75,141,169])
        self.second=dict(kind='projected',features=['thickness'],box=[159,77,182,166],
                         parent=0,aligned=True)
        self.iso=[193,77,259,169]
        self.single=dict(paper='A4',frame=[7,63,281,179],readable=True,views=[self.front])
        self.pair=dict(self.single,views=[self.front,self.second])
        self.stage=dict(drawing_kind='rough',reference_order=['main','projected'],finished_views=2)

    def test_preview_is_added_only_after_the_2d_layout(self):
        from process_rough_layout import stage_views
        decorated=dict(self.single,isometric=self.iso)
        required=self.front['features']
        self.assertIs(choose_sheet([decorated,self.single],required),self.single)
        self.stage['finished_views']=1
        view=stage_views(decorated,required,self.stage)
        self.assertEqual((view['count'],view['working_views'],view['pictorial']),(2,1,'check_native'))
        self.assertEqual(stage_views(self.single,required,self.stage)['pictorial'],'fit_after_2d')
        self.assertIs(choose_sheet([dict(decorated,paper='A3'),self.single],required,
                                   stage=self.stage,keep_iso=True),self.single)
        with self.assertRaises(ValueError):
            stage_views(dict(self.single,views=[dict(self.front,kind='isometric')]),required,self.stage)
        self.assertIs(choose_sheet([decorated],required,stage=self.stage),decorated)
        self.assertIs(choose_sheet([decorated,self.single],required,stage=self.stage),self.single)

    def test_a_crowded_old_picture_cannot_force_a_larger_format(self):
        from process_rough_layout import stage_views
        small=dict(self.single,isometric=[105,78,164,135])
        large=dict(self.single,paper='A3',isometric=self.iso)
        chosen=choose_sheet([large,small],self.front['features'],stage=self.stage,keep_iso=True)
        self.assertIs(chosen,small)
        evidence=stage_views(chosen,self.front['features'],self.stage)
        self.assertEqual((evidence['working_views'],evidence['pictorial']),(1,'fit_after_2d'))
        with self.assertRaises(ValueError):
            choose_sheet([dict(small,isometric=[0,1,2,float('nan')])],self.front['features'],stage=self.stage)

    def test_only_the_actual_stage_can_require_a_section(self):
        section=dict(self.front,kind='section',parent=0,aligned=True,
                     features=['pocket','outside','limits'],box=self.second['box'])
        base=dict(self.front,kind='end',features=[])
        cut=dict(self.single,views=[base,section])
        want=section['features']
        stage=dict(drawing_kind='rough',reference_order=['end','section'],finished_views=3)
        with self.assertRaises(ValueError):choose_sheet([cut],want,stage=stage)
        stage['internal_features']=['pocket']
        self.assertIs(choose_sheet([cut],want,stage=stage),cut)
        for bad in (dict(parent=1),dict(aligned=False),dict(visible=False)):
            with self.assertRaises(ValueError):
                choose_sheet([dict(cut,views=[base,dict(section,**bad)])],want,stage=stage)
        stage['reference_order']=['section','end']
        with self.assertRaises(ValueError):choose_sheet([cut],want,stage=stage)

    def test_drop_duplicate_but_preserve_measurement(self):
        want=self.front['features']+['thickness']
        with self.assertRaises(ValueError):choose_sheet([self.pair],self.front['features'],stage=self.stage)
        with self.assertRaises(ValueError):choose_sheet([self.single],want,stage=self.stage)
        self.assertIs(choose_sheet([self.single,self.pair],want,stage=self.stage),self.pair)
        self.stage['finished_views']=1
        with self.assertRaises(ValueError):choose_sheet([self.pair],want,stage=self.stage)
        self.pair['extra_reason']='check unmachined faces on stock before pressing'
        self.assertIs(choose_sheet([self.pair],want,stage=self.stage),self.pair)

    def test_same_diameter_has_different_uses(self):
        from drawing_rules import through_text
        self.assertEqual(through_text('Ø28',True,False),'Ø28 通孔')
        self.assertEqual(through_text('Ø28 通孔',True,False,'turned_profile'),'Ø28')
        self.assertEqual(through_text('<MOD-DIAM>28',False,False,'outside_diameter'),'<MOD-DIAM>28')
        self.assertEqual(through_text('Ø28<HOLE-DEPTH>12',False,False),'Ø28<HOLE-DEPTH>12')
        for bad in ('M28','Ø28<HOLE-DEPTH>12','Ø28H7','Ø28±0.2'):
            with self.assertRaises(ValueError):through_text(bad,True,False,'turned_profile')

    def test_missing_maximum_is_not_implied_by_local_steps(self):
        import review_plan
        envelope=dict(extents={'length':99,'diameter':33},measurements={'a':99,'b':33,'c':29},
                      bindings={'length':'a','diameter':'b'})
        source=dict(resolution=.001,holes=[],callouts=[],no_openings_confirmed=True,
                    paper_options=[self.single],stage=self.stage,required_features=self.front['features'],
                    overall=envelope,diameter_notes=[dict(text='Ø33',bore_through=False,
                    tap_through=False,role='outside_diameter')])
        out=review_plan.review(source)
        self.assertEqual(out['overall'],envelope['extents'])
        self.assertEqual(out['view_review']['count'],1)
        self.assertEqual(out['diameter_notes'],['Ø33'])
        self.assertFalse(out['manufacturing_approved'])
        for key in ('c','a','missing'):
            envelope['bindings']['diameter']=key
            with self.assertRaises(ValueError):review_plan.review(source)
        envelope['extents']={'length':99,'width':33,'thickness':29}
        envelope['bindings']={'length':'a','width':'b'}
        with self.assertRaises(ValueError):review_plan.review(source)
        envelope['bindings']['thickness']='c'
        self.assertEqual(review_plan.review(source)['overall'],envelope['extents'])

    def test_do_not_transfer_rough_turning_to_other_operations(self):
        want=self.front['features']+['thickness']
        plate=dict(self.stage,drawing_kind='plate_blanking',finished_views=1)
        self.assertIs(choose_sheet([self.pair],want,stage=plate),self.pair)
        for kind in (None,'drilling','fixture','finish','design'):
            with self.assertRaises(ValueError):
                choose_sheet([self.pair],want,stage=dict(plate,drawing_kind=kind))
