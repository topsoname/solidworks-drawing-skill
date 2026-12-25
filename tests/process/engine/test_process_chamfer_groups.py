"""Local C groups are measured features, not duplicated paper projections."""
from copy import deepcopy
from itertools import product
from unittest import TestCase
from process_chamfer_check import check_chamfers
from process_chamfer_groups import callouts
from process_printed_size import printed_sizes
from process_rough_contour import trace
from process_turning_bevels import ordinary,plan_bevels
from test_process_chamfer_outline import native
from test_process_printed_size import label
from rough_profile_cases import solid
from test_process_turning_layout import job

RULE=dict(form='ordinary_45',leader='along_edge')


def step(**kw):
    return solid([(0,0),(0,18),(14,18),(15,17),(15,15),(24,15),(25,14),
                  (25,11),(43,11),(44.5,9.5),(44.5,0)],**kw)


def request(**kwargs):
    q=job(step,offset=(0,0,0),**kwargs)
    q['station_rule']['mode']='chain'
    q['paper']['frame']=[-20,-20,280,280]
    return q


def read(d,r,rule=RULE):
    sizes=printed_sizes(r)
    q=check_chamfers(trace(d['profile']),r['proof'],r['display'],'turned',sizes['sizes'],rule=rule)
    return sizes,q


def alter(r,prefix):
    row=r['proof']['records'][0]
    display=r['display'][row['name']]
    row['dimension']['fields'][0]=display['prefix']=prefix
    label(row,display,prefix+'C1')


def raised(**kw):
    return solid([(0,0),(0,16),(17,16),(18,15),(18,12),(31,12),(32,11),
                  (32,9),(52.5,9),(54,7.5),(54,0)],**kw)


def calibrated(rev=False,vertical=False):
    args=job(raised,ratio=1.,offset=(0,0,0),reverse=rev,vertical=vertical)
    args['station_rule']['mode']='chain'
    args['paper']['diameter_ink']=dict(symbol_mm=3.85,leading_mm=.8,trailing_mm={'4':.2})
    return dict(request=args,bevel_rule=RULE)


class GroupedChamfer(TestCase):
    def test_lips_of_a_groove_and_an_adjoining_short_collar_stay_together(self):
        from test_process_turning_tips import grooves
        for axis in range(3):
            p=trace(grooves(axis=axis,offset=(7,-40,38)))
            c=ordinary(p,RULE)
            inside=trace(solid([(0,8),(0,20),(42,20),(42,8),(24,8),(23,9),(23,12),
                                (17,12),(17,9),(16,8),(0,8)],axis=axis,offset=(7,-40,38)))
            inner=ordinary(inside,RULE)
            for height,scale in product((2.5,3.5,5.),(.5,1.,1.5,2.,4.,8.)):
                cluster,last=callouts(p,c,scale,height)
                self.assertEqual(cluster['faces'],[2,6,8])
                self.assertEqual(last['faces'],[19])
                self.assertEqual([s['feature'] for s in cluster['connections']],['groove','collar'])
                group,=callouts(inside,inner,scale,height)
                self.assertEqual(group['faces'],[4,8])
                self.assertEqual(group['connections'][0]['feature'],'groove')
                self.assertEqual(len(callouts(inside,inner,scale,height,'individual')),2)
                self.assertEqual(len(callouts(p,c,scale,height,'individual')),4)

    def test_not_every_pair_of_opposite_chamfers_is_a_single_groove(self):
        # Long intervening journal, or a transition to an unrelated diameter.
        for stop,r in ((67,18),(16,20)):
            p=trace(solid([(0,0),(0,18),(9,18),(10,17),(10,10),(stop,10),
                           (stop,r-1),(stop+1,r),(stop+10,r),(stop+10,0)]))
            c=ordinary(p,RULE)
            self.assertEqual(len(callouts(p,c,4.,3.5)),2)
            group,=callouts(p,c,.2,3.5)
            self.assertEqual(group['connections'][0]['feature'],'neighbours')

    def test_real_quantity_and_individual_requirements(self):
        for mirror in (False,True):
            d,r=native(request=request(reverse=mirror),rule=RULE)
            data,checked=read(d,r)
            self.assertTrue(data['complete'],data['checkpoints'])
            self.assertEqual([q['text']for q in data['sizes']],['2-C1','C1.5'])
            self.assertEqual([q['quantity']for q in data['sizes']],[2,1])
            self.assertTrue(checked['complete'],checked['checkpoints'])
            a,b,c=checked['measurements']
            self.assertEqual({a['face'],b['face']},{2,5})
            self.assertEqual(b['representative'],a['face'])
            self.assertEqual(a['name'],b['name'])
            self.assertEqual(c['face'],8)
            self.assertNotIn('path',b)
            for rule in (None,dict(RULE,grouping='individual'),dict(RULE,general_mm=1)):
                self.assertFalse(read(d,r,rule)[1]['complete'])

    def test_recompute_after_number_or_shelf_changes(self):
        d,r=native(request=request(),rule=RULE)
        for prefix in ('','1-','3-','02-','R','2.','2x','-2-','2--'):
            q=deepcopy(r)
            alter(q,prefix)
            with self.subTest(prefix=prefix):
                data,checked=read(d,q)
                self.assertFalse(data['complete'] and checked['complete'])
        q=deepcopy(r)
        row=q['proof']['records'][0]
        d0=q['display'][row['name']]
        row['dimension']['fields'][0]=''
        self.assertFalse(printed_sizes(q)['complete'])
        row['dimension']['fields'][0]='2-'
        label(row,d0,'2-C1.5')
        self.assertFalse(printed_sizes(q)['complete'])
        label(row,d0,'2-C1')
        row['lines'][-1][1][0]+=.2
        d0['dd']['segs'][-1][3]+=.2
        self.assertFalse(printed_sizes(q)['complete'])

    def test_same_real_members_under_projection_and_reversal(self):
        from process_turning_sheet import _layout_request,turn_layout
        for ax,vertical,rev,scale in product(range(3),(True,False),(True,False),(.7,1.,2.)):
            with self.subTest(axis=ax,vertical=vertical,rev=rev,scale=scale):
                args=dict(request=request(axis=ax,vertical=vertical,reverse=rev,ratio=scale),
                          bevel_rule=RULE)
                copy=deepcopy(args)
                out=turn_layout(args)
                self.assertTrue(out['complete'],out.get('checkpoints'))
                plan=plan_bevels(_layout_request(args),RULE)
                groups=plan['callouts']
                self.assertEqual([g['faces']for g in groups],[[2,5],[8]])
                self.assertEqual(groups,out['plan']['bevels']['callouts'])
                self.assertEqual([p['text']for p in plan['placements']],['2-C1','C1.5'])
                self.assertEqual([2,5],plan['placements'][0]['members'])
                self.assertEqual(args,copy)

    def test_same_value_at_distant_ends_and_two_coincident_projections(self):
        for span in (13.,108.):
            s=trace(solid([(0,0),(0,20),(1,21),(span-1,21),(span,20),(span,0)]))
            items=ordinary(s,RULE)
            groups=callouts(s,items,1.,3.5)
            self.assertEqual([q['faces']for q in groups],[[1,3]]if span==13 else [[1],[3]])
            self.assertEqual([q['faces']for q in callouts(s,items,1.,3.5,'individual')],[[1],[3]])

    def test_a_different_corner_between_two_equal_sizes(self):
        p=trace(solid([(0,0),(0,18),(9,18),(10,17),(10,15),(15,15),(17,13),
                       (17,10),(22,10),(23,9),(23,0)]))
        rule=dict(RULE,general_mm=2)
        result=callouts(p,ordinary(p,rule),.4,3.5)
        self.assertEqual([g['faces']for g in result],[[2],[8]])

    def test_changed_unlabelled_corner_does_not_pass_on_one_good_anchor(self):
        d,r=native(request=request(),rule=RULE)
        self.assertEqual(read(d,r)[1]['measurements'][0]['face'],2)
        d['profile']=solid([(0,0),(0,18),(14,18),(15,17),(15,15),(23,15),(25,13),
                            (25,11),(43,11),(44.5,9.5),(44.5,0)])
        sizes,checked=read(d,r)
        self.assertTrue(sizes['complete'])
        self.assertFalse(checked['complete'])
        self.assertIn('chamfer_association',[q['kind'] for q in checked['checkpoints']])

    def test_secondary_callout_on_the_same_feature_is_a_duplicate(self):
        d,r=native(request=request(),rule=RULE)
        _,s=native(request=d,rule=dict(RULE,grouping='individual'))
        row=s['proof']['records'][1]
        disp=s['display'][row['name']]
        row['name']=disp['name']='repeated'
        r['proof']['records'].append(row)
        r['display']['repeated']=disp
        sizes,checked=read(d,r)
        self.assertTrue(sizes['complete'])
        self.assertFalse(checked['complete'])
        self.assertIn('重复倒角',str(checked['checkpoints']))

    def test_known_ink_balanced_interior_diameter_in_both_directions(self):
        from process_turning_sheet import turn_layout
        for rev,vertical in product((False,True),repeat=2):
            args=calibrated(rev,vertical)
            before=deepcopy(args)
            plan=turn_layout(args)['plan']['linear']
            middle,=[q for q in plan['dimensions'] if q.get('zone')=='middle']
            self.assertEqual(middle['text'],'Φ24')
            ink=middle['diameter_ink']
            self.assertGreater(ink['clearance_mm'],.45)
            self.assertAlmostEqual(middle['position_mm'][int(not vertical)]-ink['baseline'],3.66)
            self.assertEqual(args,before)
            args['request']['paper'].pop('diameter_ink')
            projected=turn_layout(args)['plan']['linear']
            self.assertFalse(any(q.get('zone')=='middle'for q in projected['dimensions']))

    def test_visible_diameter_text_width_cannot_be_substituted(self):
        from math import pi
        from process_turning_native import _read_position
        from process_turning_sheet import turn_layout
        plan=turn_layout(calibrated())['plan']['linear']
        op,=[q for q in plan['dimensions'] if q.get('zone')=='middle']
        width=3.85+2*plan['style']['advance']
        x,y=op['position_mm']
        heads=[[a/1000,b/1000,0.,0.,1-2*i,0.,.00408,.001,1.] for i,(a,b)in enumerate(op['tips'])]
        show=[['<MOD-DIAM>',3.5,[x,y-width/2],pi/2],['24',3.5,[x,y-width/2+3.85],pi/2]]
        entry=dict(position=[x,y],dd=dict(arrows=heads,display=show))
        _read_position(entry,op,plan['style'])
        for i,j in ((0,1),(1,1),(1,0)):
            other=deepcopy(entry)
            other['dd']['display'][i][2][j]-=.02
            with self.assertRaises(ValueError):
                _read_position(other,op,plan['style'])

    def test_corrupt_measured_profile_cannot_move_a_diameter_inside(self):
        from process_turning_sheet import turn_layout
        for field,value in (('symbol_mm',0),('leading_mm',2.),('trailing_mm',{'4':-.1}),
                            ('trailing_mm',{'44':.2}),('trailing_mm',{'4':float('nan')})):
            args=calibrated()
            args['request']['paper']['diameter_ink'][field]=value
            self.assertFalse(turn_layout(args)['complete'])
        args=calibrated()
        args['request']['paper']['bevel_shelves']=[[2]]
        self.assertFalse(turn_layout(args)['complete'])

    def test_adjacent_legends_share_a_shelf_height_without_faking_a_connection(self):
        from process_turning_sheet import _layout_request
        from process_turning_bevels import _compatible
        args=calibrated()
        a,b=plan_bevels(_layout_request(args),RULE)['placements']
        self.assertTrue(_compatible(a,b))
        self.assertEqual(a['elbow_mm'][1],b['elbow_mm'][1])
        self.assertEqual(a['estimated_crossings']+b['estimated_crossings'],0)
