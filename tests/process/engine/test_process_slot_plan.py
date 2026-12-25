"""Proposed widths, leaders and witness levels follow geometry, not a drawing number."""
from copy import deepcopy
from math import dist
from unittest import TestCase

from process_slot_plan import prepare, slot_plan
from test_process_blank_review import sample
from test_process_slot_scheme import recipe


def example(scale=1.):
    paper=dict(frame=[0.,0.,300.,200.],reserved=[],style=dict(
        height=3.5,advance=2.03,first=9.5,step=7.5,arrow=4.,tail=6.35))
    return dict(sample(scale), datums=recipe(), paper=paper)


class SlotPlan(TestCase):
    def test_three_scales_and_projection_thickness(self):
        for scale in (.5, 1., 2.):
            job=example(scale)
            before=deepcopy(job)
            out=slot_plan(job)
            self.assertTrue(out['complete'])
            self.assertFalse(out['approved'] or out['released'])
            self.assertEqual(before,job)
            p=out['plan']
            self.assertEqual([d['text'] for d in p['dimensions']],
                             ['60','38','22','18','24','2-8','2-R4','7'])
            self.assertEqual(p['centers']['connections'],1)
            self.assertEqual({q['ref']['skin'] for q in p['skins']}, {'front','back'})
            self.assertEqual([q['outward'] for q in p['skins']], [[-1,0],[1,0]])
            for d in p['dimensions']:
                if d['role']=='radius':
                    continue
                self.assertAlmostEqual(dist(*d['tips']), scale*d['value_mm'])
            width,rad,thickness=p['dimensions'][-3:]
            self.assertEqual(width['slot'],rad['slot'])
            self.assertEqual(width['position_mm'][1],thickness['position_mm'][1])
            self.assertEqual(width['arrow'],'outside')

    def test_clear_if_enough_room_remains_after_both_heads_and_count(self):
        small=example(2.)
        wide=deepcopy(small)
        # Shorter native heads leave room on either side of the quantity.
        wide['paper']['style']['arrow']=2.9
        for data,style in ((small,'outside'),(wide,'inside')):
            w=slot_plan(data)['plan']['dimensions'][-3]
            self.assertEqual(w['text'],'2-8')
            self.assertEqual(w['arrow'],style)

    def test_chain_order_tracks_the_real_datum(self):
        left=example()
        right=dict(left,datums=recipe(origin='+X'))
        a=slot_plan(left)['plan']['dimensions']
        b=slot_plan(right)['plan']['dimensions']
        self.assertEqual([d['text']for d in a],[d['text']for d in b])
        self.assertNotEqual(a[3]['refs'],b[3]['refs'])
        self.assertEqual(a[3]['tips'][1],a[4]['tips'][0])
        self.assertEqual(b[3]['tips'][0],b[4]['tips'][1])
        shared=slot_plan(dict(left,datums=recipe(positioning='common')))['plan']['dimensions']
        self.assertEqual([d['role'] for d in shared[3:5]],['origin','origin'])
        self.assertGreater(shared[4]['position_mm'][1],shared[3]['position_mm'][1])
        self.assertGreater(shared[0]['position_mm'][1],shared[4]['position_mm'][1])

    def test_alternate_lane_avoids_reserved_text(self):
        job=example()
        a=slot_plan(job)['plan']
        self.assertTrue(a['row_near_origin'])
        job['paper']['reserved']=[[22.,35.,34.,56.]]
        alternate=slot_plan(job)
        self.assertTrue(alternate['complete'])
        self.assertFalse(alternate['plan']['row_near_origin'])
        job['paper']['reserved']=[[18.,20.,70.,78.]]
        self.assertEqual(slot_plan(job)['status'],'hold')

    def test_edges_have_a_physical_identity(self):
        job=example()
        out,(stock,shape,_,_) = prepare(job)
        plan=out['plan']
        for op in plan['dimensions']+[plan['centers']]:
            for ref in op['refs']:
                self.assertIn(ref['edge'],stock[ref['skin']])
        width,rad=plan['dimensions'][-3:-1]
        slot=shape['slots'][rad['slot']]
        self.assertEqual(slot['sides'], [r['edge'] for r in width['refs']])
        self.assertEqual(slot['arc'],rad['refs'][0]['edge'])
        job['stock']['faces'].reverse()
        self.assertEqual(slot_plan(job),out)

    def test_bad_placement_inputs_never_return_an_authoring_job(self):
        for index in range(5):
            job=example()
            if index==0:
                job['source']['model_digest']='f'*64
            elif index==1:
                job['paper']['style']['arrow']=-1
            elif index==2:
                job['layout']['side']['alignment']=0
            elif index==3:
                job['paper']['frame']=[15.,15.,120.,100.]
            else:
                job['datums']['origin']='-Y'
            result=slot_plan(job)
            self.assertEqual(result['status'],'hold')
            self.assertNotIn('plan',result)
