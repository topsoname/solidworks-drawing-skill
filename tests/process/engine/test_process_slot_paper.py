"""Synthetic slot blanks. No template file, drawing or answer is used."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_paper_space import _gap_positions, aligned_pair, verify_paper
from process_projection import vector
from process_slot_layout import _clear
from process_slot_paper import plate_paper, review_plate_paper
from process_slot_plan import slot_plan
from test_process_slot_plan import example
from test_process_turning_paper import form


def sample():
    job=example()
    return dict(stage='plate_blanking',units='mm',stock=job['stock'],source=job['source'],
                registration=job['registration'],reference=dict(front='+Z',up='+Y',thickness_at='right'),
                templates=[form()],symbol_mm=[10.,6.],notes_mm=[48.,18.],style=job['paper']['style'],
                datums=job['datums'])


def reads(plan):
    views=[]
    for i,row in enumerate(plan['views']):
        m=[vector(d)[j]for j in range(3)for d in row['basis']]
        x,y=row['origin_mm']
        m.extend([x*.001,y*.001,0.,plan['scale'],0.,0.,0.])
        views.append(dict(matrix=m,name=['front','thin'][i],type=[7,4][i],alignment=i+1,
                          visible=True,position=row['center_mm'][:],parent='front' if i else None,
                          scale=plan['scale']))
    return dict(paper=plan['paper'],title=plan['title'],sheet=plan['ratio'],views=views,
                notes=plan['notes']['anchor'])


class SlotPaper(TestCase):
    def test_horizontal_vertical_slots_and_opposite_side_views(self):
        for up,side in product(('+Y','-Y','+X','-X'),('right','left')):
            with self.subTest(up=up,side=side):
                req=sample()
                req['reference'].update(up=up,thickness_at=side)
                original=deepcopy(req)
                study=plate_paper(req)
                self.assertEqual(req,original)
                self.assertEqual(study['maximum_mm'],[60,38,7])
                self.assertTrue(study['complete'])
                self.assertFalse(study['approved'] or study['released'])
                plan=study['plans'][study['preference']['index']]
                front,thin=plan['views']
                self.assertEqual(front['center_mm'][1],thin['center_mm'][1])
                self.assertEqual(thin['center_mm'][0]>front['center_mm'][0],side=='right')
                self.assertEqual(thin['basis'][0],'+Z' if side=='right' else '-Z')
                self.assertEqual(len(plan['symbols']),2)
                self.assertEqual([q['text']for q in plan['controls']],
                                 ['60','38','22','18','24','2-8','2-R4','7'])
                self.assertTrue(verify_paper(plan,**reads(plan))['complete'])
                for region in plan['symbols']:
                    self.assertTrue(_clear(region,plan['layout']['frame'],[front['box'],plan['notes']['box']]))
                self.assertNotIn('refs',str(plan))

    def test_first_paper_fit_then_actual_projection_check(self):
        r=sample()
        ans=plate_paper(r)
        self.assertNotIn('locations',ans['comparison'][0])
        p=ans['plans'][0]
        self.assertEqual(p['title'],'2:1')
        v=reads(p)
        actual=review_plate_paper(dict(r,index=0,observed=v))
        self.assertTrue(actual['complete'])
        self.assertEqual(actual['status'],'review_only')
        self.assertFalse(actual['approved'] or actual['released'])
        child=v['views'][1]
        child.update(parent=None,type=7,visible=False)
        child['position'][1]+=.08
        child['matrix'][9]+=.0006
        bad=review_plate_paper(dict(r,index=0,observed=v))
        self.assertEqual(bad['status'],'hold')
        self.assertEqual({x['kind']for x in bad['checkpoints']},
                         {'projection_relation','projection_center','origin','hidden_view'})

    def test_use_layout_on_the_remeasured_views(self):
        req=sample()
        plan=plate_paper(req)['plans'][0]
        views=reads(plan)['views']
        job=example()
        job['paper']=plan['layout']
        for row,key in zip(views,('front','side')):
            raw=job['drawing']['proof']['views'][key]
            raw['transform']=row['matrix'][:13]
            job['layout'][key].update(position=row['position'],matrix=row['matrix'],scale=row['scale'])
        result=slot_plan(job)
        self.assertTrue(result['complete'],result['checkpoints'])
        for real,preview in zip(result['plan']['dimensions'],plan['controls'],strict=True):
            self.assertEqual(real['text'],preview['text'])
            for a,b in zip(real['position_mm'],preview['position']):
                self.assertAlmostEqual(a,b,5)

    def test_do_not_drop_thickness_marks_to_fit(self):
        for case in ('size','source','title','wrong','too_wide','direction','zero'):
            with self.subTest(case=case):
                req=sample()
                if case=='size':del req['symbol_mm']
                if case=='source':req['registration']['finished_mm']=12
                if case=='title':req['templates'][0]['fixed']=[[10,10,280,190]]
                if case=='wrong':req['stage']='rough_turning'
                if case=='too_wide':req['symbol_mm']=[200,7]
                if case=='direction':req['reference']['thickness_at']='free'
                if case=='zero':req['symbol_mm']=[10.,0.]
                err=review_plate_paper(req)
                self.assertFalse(err['complete'] or err['approved'] or err['released'])
                self.assertTrue(err['checkpoints'])


class PairedSpacing(TestCase):
    def test_exact_fit_on_active_interval_boundaries(self):
        intervals=[(0,6),(5,12),(4,8),(7,7),(1,14)]
        for a,b in product(intervals,intervals):
            actual=list(_gap_positions(a,b,0,18,3,4,1))
            brute=[(p,q)for p in range(a[0],a[1]+1)for q in range(b[0],b[1]+1) if q>=p+4]
            self.assertEqual(bool(actual),bool(brute))
            if not brute:continue
            score,first,last,gaps=min(actual)
            self.assertGreaterEqual(first,a[0])
            self.assertLessEqual(last,b[1])
            self.assertGreaterEqual(gaps[1],1.-1.e-8)
            def cost(p,q):
                return sum((x-11/3)**2 for x in (p,q-p-3,14-q))
            self.assertLessEqual(score,min(cost(*pair)for pair in brute)+1.e-7)

    def test_move_above_notes_when_the_side_view_would_crowd_the_main_view(self):
        f=dict(field=[0.,0.,180.,100.],fixed=[])
        note=dict(box=[128.,0.,180.,34.],corner='right')
        options=list(aligned_pair([[[-48.,-20.,48.,20.]],[[-9.,-20.,9.,20.]]],
                                  f,note,dict(height=4,first=10)))
        p=min(options,key=lambda q:q['balance'])
        self.assertAlmostEqual(p['shifts'][0][1],p['shifts'][1][1])
        self.assertAlmostEqual(p['spacing']['clear_above'],p['spacing']['clear_below'])
        self.assertGreater(p['shifts'][0][1],60.)
        self.assertEqual(p['spacing']['horizontal'],[22.,22.,22.])
