from copy import deepcopy
from random import Random
from unittest import TestCase
from process_radius_candidates import (candidates, connected_roots, group_roots,
                                        measure, projections, style, trace)
from rough_profile_cases import twin, blind, stair, groove, sleeve

METRICS=dict(advance=2.,height=3.5,shelf=1.5,arrow=4.,arrow_width=1.,tail=4.5)


def drawing(geometry=(), *, section=False, scale=1., vertical=False):
    xyz=[0,1,0,-1,0,0,0,0,1] if vertical else [1,0,0,0,1,0,0,0,1]
    matrix=xyz+[.1,.12,.03,scale,0,0,0]
    view=dict(type=2 if section else 4,scale=scale,mat=matrix)
    marks=[dict(position=[45.,70.,0.],dd=dict(display=[['64',3.5,[43.,70.],0.]],
                segs=[],arrows=[[.020,.070,0.,1.,0.,0.,.004,.001,1.]]))]
    return dict(layout={'B':view},geometry={'B':dict(enumerate(geometry))},annotations={'B':marks})


class RepeatedRadii(TestCase):
    def test_land_pair_independent_of_scale(self):
        for kind,make in [('steps',stair),('collar',twin),('groove',groove),('rim',blind)]:
            body=make()
            roots=measure(body['faces'])['roots']
            profile=trace(body)
            self.assertEqual(list(connected_roots(profile,roots).values()),[kind])
            for scale in (.125,.5,1.,2.,5.):
                req,=group_roots(profile,roots,scale,METRICS)
                self.assertEqual(req['display'],'2-R2')
                self.assertEqual(req['structure'][0]['feature'],kind)

    def test_opposed_tools_and_internal_external(self):
        for make in (blind,twin):
            model=make()
            roots=measure(model['faces'])['roots']
            self.assertTrue(roots[0]['direction']!=roots[1]['direction'] or
                            roots[0]['side']!=roots[1]['side'])
            self.assertEqual(len(group_roots(trace(model),roots,.8,METRICS)),1)

    def test_separate_instructions_preserved(self):
        body=twin()
        roots=measure(body['faces'])['roots']
        profile=trace(body)
        groups=group_roots(profile,roots,.5,METRICS,specs={2:'±0.2',6:'±0.1'})
        self.assertCountEqual([g['requirement'] for g in groups],['±0.2','±0.1'])
        same,=group_roots(profile,roots,.5,METRICS,specs={2:'±0.2',6:'±0.2'})
        self.assertEqual((same['display'],same['requirement']),('2-R2','±0.2'))
        for specs in ({7:'±0.1'},{True:'±0.2'},{2:None},{2:'  '}):
            with self.assertRaises(ValueError):
                group_roots(profile,roots,1,METRICS,specs=specs)

    def test_matching_shoulder_roots_are_one_pair_even_on_longer_stock(self):
        for length in (19,25,67,150):
            for vertical in (True,False):
                for scale in (.5,1.,2.):
                    body=twin(length)
                    data=candidates(body,drawing(scale=scale,vertical=vertical),'B')
                    group,=data['groups']
                    self.assertEqual(group['display'],'2-R2')
                    self.assertEqual(group['structure'][0]['feature'],'opposed_shoulders')
                    self.assertEqual(len(data['roots']),2)
                    self.assertEqual(set(group['faces']),{2,6})
        different=group_roots(trace(body),measure(body['faces'])['roots'],1.,METRICS,
                              specs={2:'±0.2',6:'±0.1'})
        self.assertEqual(len(different),2)

    def test_two_different_journals_on_a_long_cylinder(self):
        from rough_profile_cases import solid
        body=solid([(0,0),(0,20),(12,20),(14,22),(14,29),(164,29),
                    (164,18),(166,16),(206,16),(206,0)],{2:(12,22),6:(166,18)})
        data=candidates(body,drawing(),'B')
        self.assertEqual([q['display'] for q in data['groups']],['R2','R2'])
        self.assertEqual(len(data['roots']),2)

    def test_renumbered_translated_roots(self):
        rnd=Random(221)
        for axis in range(3):
            for _ in range(10):
                body=blind(offset=[-34,67,3],axis=axis)
                rnd.shuffle(body['faces'])
                for j,row in enumerate(body['faces']):
                    row['j']=j+25
                roots=measure(body['faces'],axis=axis)['roots']
                group,=group_roots(trace(body),roots,1.,METRICS)
                self.assertEqual(group['display'],'2-R2')
                self.assertEqual(group['structure'][0]['feature'],'rim')

    def test_silhouette_is_only_a_pick_until_attached(self):
        data=candidates(stair(),drawing(scale=.5),'B')
        self.assertEqual(len(data['groups']),1)
        self.assertEqual([len(g) for g in data['options'].values()],[2,2])
        p,q=data['options'][2]
        self.assertEqual((p['center'],q['center']),([108.,128.5],[108.,111.5]))
        self.assertEqual((p['quadrant'],q['quadrant']),([1,-1],[1,1]))
        self.assertIn('pick',p)
        self.assertNotIn('edge',p)
        self.assertFalse(data['section'])

    def test_vertical_silhouette_uses_in_view_coordinates(self):
        data=candidates(twin(),drawing(vertical=True),'B')
        a,b=data['options'][2]
        self.assertEqual((a['center'],b['center']),([78.,132.],[122.,132.]))
        self.assertEqual((a['quadrant'],b['quadrant']),([1,1],[-1,1]))

    def test_section_uses_true_model_and_arc_endpoints(self):
        # One upper trace of the bore in the artificial cap. Only one is visible.
        body=blind()
        edge=[17,'c',109.,129.,4.,90.,30.,[111.,129.,30.],
              [109.,131.,30.],[9.,9.,0.]]
        scene=drawing([edge],section=True)
        data=candidates(body,scene,'B')
        self.assertEqual(len(data['options'][5]),0)
        row,=data['options'][1]
        self.assertEqual(row['edge'],17)
        self.assertEqual(row['model_center'],[9.,9.,0.])
        for key,replacement in [(4,2.),(5,45.),(7,[107.,129.,30.]),(9,[9.,9.,1.])]:
            wrong=deepcopy(edge)
            wrong[key]=replacement
            result=candidates(body,drawing([wrong],section=True),'B')
            self.assertEqual(result['options'][1],[])
        self.assertEqual(candidates(body,drawing([edge,edge],section=True),'B')['options'][1],[])

    def test_reject_hidden_recess_or_invalid_scale(self):
        with self.assertRaises(ValueError):
            candidates(sleeve(),drawing(),'B')
        wrong=drawing()
        wrong['layout']['B']['scale']=.5
        with self.assertRaises(ValueError):
            candidates(twin(),wrong,'B')

    def test_read_font_and_arrows(self):
        rows=drawing()['annotations']['B']
        sizing=style(rows,shelf=1.5,tail=4.5)
        self.assertEqual(sizing,METRICS)
        with self.assertRaises(ValueError):
            style([])
        other=deepcopy(rows[0])
        other['position'][0]=45.1
        with self.assertRaises(ValueError):
            style(rows+[other])
