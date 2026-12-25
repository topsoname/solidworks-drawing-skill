"""Group actual ring ends by radius and requirement along each run."""
from itertools import product
from unittest import TestCase

from rough_profile_cases import solid
from process_radius_candidates import group_roots,measure,trace
from process_diameter_groups import groups
from test_process_radius_candidates import METRICS


def bank(shapes, *, inner=False, spacing=6, **kwargs):
    events=[(0,22)]
    fillets={}
    x=17
    for width,left,right,depth in shapes:
        r=22-depth
        events.extend([(x,22),(x,r+left)])
        if left:
            fillets[len(events)-1]=(x+left,r+left)
            events.append((x+left,r))
        x+=width
        events.append((x-right,r))
        if right:
            fillets[len(events)-1]=(x-right,r+right)
            events.append((x,r+right))
        events.append((x,22))
        x+=spacing
    length=x-spacing+14
    events.append((length,22))
    if inner:
        dimensions=[(x,36-y) for x,y in events[::-1]]
        rounds={len(events)+1-i:(x,36-y) for i,(x,y) in fillets.items()}
        return solid([(0,14),(0,30),(length,30)]+dimensions,rounds,**kwargs)
    return solid([(0,0)]+events+[(length,0)],{k+1:v for k,v in fillets.items()},**kwargs)


def check(body,scale=1.,specs=None):
    profile=trace(body)
    detail=measure(body['faces'],axis=profile['axis'])
    assert not detail['checkpoints']
    roots=detail['roots']
    labels=group_roots(profile,roots,scale,METRICS,specs=specs)
    assert sorted(k for label in labels for k in label['faces'])==sorted(r['face'] for r in roots)
    return labels


A=(9,2,2,8)


class RepeatedGrooves(TestCase):
    def test_one_visible_root_dimension_with_true_number_of_rings(self):
        for n,inner,axis,scale in product((2,3,7),(False,True),range(3),(.4,1.,2.)):
            body=bank([A]*n,inner=inner,axis=axis,offset=(34,-71,28))
            labels=check(body,scale)
            self.assertEqual([g['display']for g in labels],[str(2*n)+'-R2'])
            block,=labels[0]['structure']
            self.assertEqual(block['feature'],'repeated_groove')
            self.assertEqual(block['count_per_floor'],2)
            self.assertEqual(len(block['floors']),n)
            if not inner:
                _,floors=groups(trace(body))
                self.assertEqual(block['floors'],floors['faces'])
                self.assertEqual(floors['quantity'],n)

    def test_keep_distinct_ends_of_asymmetric_grooves(self):
        for inner in (False,True):
            labels=check(bank([(9,1,2,8)]*3,inner=inner))
            self.assertCountEqual([l['display']for l in labels],['3-R1','3-R2'])
            for label in labels:
                self.assertEqual(label['structure'][0]['count_per_floor'],1)
            label,=check(bank([(9,0,2,8)]*3,inner=inner))
            self.assertEqual(label['display'],'3-R2')

    def test_radius_groups_change_only_with_the_end_requirements(self):
        for inner,other in product((False,True),[(9,3,3,8),(10,2,2,8),(9,2,2,6)]):
            body=bank([A,A,other,A,A],inner=inner)
            labels=check(body)
            if other[1]==2:
                self.assertEqual([g['display']for g in labels],['10-R2'])
                self.assertEqual(len(labels[0]['structure'][0]['floors']),5)
                continue
            self.assertEqual([g['count']for g in labels],[4,2,4])
            self.assertEqual(labels[1]['radius'],other[1])
            self.assertEqual([g['structure'][0]['feature'] for g in labels],
                             ['repeated_groove','groove','repeated_groove'])

    def test_opposite_ends_not_mistaken_for_ordered_identical_roots(self):
        for inner in (False,True):
            body=bank([(9,0,2,8),(9,2,0,8)]*2,inner=inner)
            for row in check(body):
                self.assertFalse(any(v['feature']=='repeated_groove' for v in row['structure']))

    def test_requirement_moves_to_the_other_end(self):
        body=bank([A,A,A])
        roots=measure(body['faces'])['roots']
        all_same={q['face']:'max' for q in roots}
        g,=check(body,specs=all_same)
        self.assertEqual((g['count'],g['requirement']),(6,'max'))
        diff={roots[j]['face']:'max' for j in (0,2,5)}
        labels=check(body,specs=diff)
        self.assertEqual(sum(len(r['faces']) for r in labels),6)
        for label in labels:
            for f in label['faces']:
                self.assertEqual(label['requirement'],diff.get(f,''))
        blocks=[s for label in labels for s in label['structure']if s['feature']=='repeated_groove']
        self.assertEqual([s['count_per_floor'] for s in blocks],[1,1])
        self.assertTrue(all(len(b['floors'])==2 for b in blocks))

    def test_face_order_is_not_axial_order(self):
        body=bank([A,A,A])
        before=check(body)
        body['faces'].reverse()
        self.assertEqual(check(body),before)
