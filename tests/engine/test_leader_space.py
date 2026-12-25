"""Readability tests with synthetic, already-identified rims only."""
import copy
import unittest

import numpy as np

import leader_space as ls
from turret_engine import arrange

CANVAS=(0.,0.,240.,170.)


def scene():
    mouths=[(61,60,4.),(80,63,5.),(103,68,6.),(85,84,4.),(98,43,5.),(120,78,5.)]
    edges={i:[i,'c',x,y,2*r,360.,0.,[x+r,y,0.],[x+r,y,0.],[x,y,0.]]
           for i,(x,y,r) in enumerate(mouths)}
    edges[6]=[6,'l',46.,53.,145.,53.]
    edges[7]=[7,'l',39.,90.,135.,90.]
    meta={'F':dict(scale=1.,outline=(39,21,145,96))}
    jobs=[dict(view='F',rows=['2-M8','Ø6.8'],center=[x,y],value=2*r,edge=i)
          for i,(x,y,r) in enumerate(mouths)]
    return jobs,meta,{'F':edges}


class Leaders(unittest.TestCase):
    def test_feasible_reproducible_and_never_moves_members(self):
        from sheet_layout import inside
        jobs,meta,g=scene()
        original=copy.deepcopy(jobs)
        arrange(jobs,meta,g,[],CANVAS)
        done=copy.deepcopy(jobs)
        arrange(jobs,meta,g,[],CANVAS)
        self.assertEqual(jobs,done)
        self.assertTrue(all(j['xy'] for j in jobs))
        self.assertEqual([dict((k,t) for k,t in j.items() if k!='xy') for j in jobs],original)
        bank=ls.options([[j] for j in jobs],meta,g,CANVAS,[])
        primary=ls.place(bank,assist=False)
        both=ls.place(bank)
        self.assertLessEqual(ls.score(bank,both)[:2],ls.score(bank,primary)[:2])
        for j,pose in both.items():
            self.assertFalse(any(ls.conflict(pose,q) for i,q in both.items() if i!=j))
            self.assertFalse(any(inside(g['F'][i][2:6],pose[2:6]) for i in [6,7]))

    def test_covered_mouth_report_and_same_view_alternate(self):
        jobs,meta,g=scene()
        t=dict(jobs[0],source=9,members=[9,12])
        blocker=(53,53,69,67)
        arrange([t],meta,g,[],CANVAS,blocked_boxes=[blocker])
        self.assertIsNone(t['xy'])
        self.assertEqual(t['layout_review']['obstructions'],[list(blocker)])
        # Neither the wrong size nor an unconfirmed different group is eligible.
        t['alternate']=dict(view='F',source=10,center=jobs[3]['center'],value=8.,edge=3)
        arrange([t],meta,g,[],CANVAS,blocked_boxes=[blocker])
        self.assertIsNone(t['xy'])
        t['alternate']['source']=12
        arrange([t],meta,g,[],CANVAS,blocked_boxes=[blocker])
        self.assertEqual((t['source'],t['edge'],t['alternate']['source']),(12,3,9))
        self.assertNotIn('layout_review',t)

    def test_third_equivalent_opening_can_rescue_a_group(self):
        jobs,meta,g=scene()
        t=dict(jobs[0],members=[9,12,21],source=9)
        t['alternate']=dict(view='F',source=12,edge=3,center=jobs[3]['center'],value=8.)
        g['F'][8]=[8,'c',130,72,8,360.,0.,[134,72,0.],[134,72,0.]]
        t['_origins']=[dict(view='F',source=21,edge=8,center=[130,72],value=8.)]
        blocks=[(53,53,69,67),(78,76,92,91)]
        arrange([t],meta,g,[],CANVAS,blocked_boxes=blocks)
        self.assertEqual((t['source'],t['edge'],t['center']),(21,8,[130,72]))
        self.assertEqual(t['members'],[9,12,21])
        self.assertEqual(t['alternate']['source'],9)
        self.assertNotIn('_origins',t)

    def test_network_scores_only_disputed_space(self):
        jobs,meta,g=scene()
        bank=ls.options([[j] for j in jobs],meta,g,CANVAS,[])
        a=bank[0]
        f=ls._pair_features(a[:10],a)
        pred=ls.predict(f)
        self.assertTrue(np.isfinite(pred).all())
        self.assertTrue(((0<=pred)&(pred<=ls.MAX_LOSS)).all())
        self.assertTrue(np.allclose(ls._penalty(a,[a],'oracle',None),ls._oracle(a,a)))
        self.assertFalse(ls._penalty(a,[a+500],'learned',None).any())

    def test_two_verified_end_views_blocked_first(self):
        jobs,meta,g=scene()
        b=jobs[0]
        meta['B']=dict(scale=1.,outline=(160,21,230,96))
        g['B']={0:[0,'c',190,60,8,360.,0.,[194,60,0.],[194,60,0.]]}
        alt=dict(view='B',value=8.,center=[190,60],edge=0)
        arrange([b],meta,g,[],CANVAS,blocked_boxes=[(45,45,68,70)],alternatives={id(b):[alt]})
        self.assertEqual(b['view'],'B')
        self.assertIsNotNone(b['xy'])
