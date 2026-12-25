"""Repeatable rising shoulders and their complementary spaces, synthetic only."""
from copy import deepcopy
from itertools import product
from random import Random
from unittest import TestCase

from process_diameter_groups import groups
from process_radius_candidates import group_roots,measure
from process_rough_contour import trace
from process_turning_layout import proposed
from rough_profile_cases import solid,twin
from test_process_diameter_groups import evidence,verify
from test_process_radius_candidates import METRICS
from test_process_repeated_roots import check,bank
from test_process_turning_layout import job
from test_process_turning_widths import envelopes,observations


def collars(shapes, *, spacing=12,inner=False,**kwargs):
    """A row of proud rings, on a shaft or within a through bore."""
    r=17
    corners={}
    p=[(0,0),(0,r)]
    x=16
    for width,left,right,height in shapes:
        p.append((x-left,r))
        if left:
            corners[len(p)-1]=(x-left,r+left)
            p.append((x,r+left))
        p.append((x,r+height))
        x+=width
        p.extend([(x,r+height),(x,r+right)])
        if right:
            corners[len(p)-1]=(x+right,r+right)
            p.append((x+right,r))
        x+=spacing
    total=x-spacing+15
    p.extend([(total,r),(total,0)])
    if inner:
        mirror=[(x,46-y) for x,y in p[-2:0:-1]]
        arcs={len(p)-i:(x,46-y) for i,(x,y) in corners.items()}
        return solid([(0,29),(0,39),(total,39)]+mirror,arcs,**kwargs)
    return solid(p,corners,**kwargs)


A=(9,2,2,8)


def plan(shapes,datum='+',axis=0,ratio=1.,spacing=12,**kw):
    req=job(lambda **args:collars(shapes,spacing=spacing,**args),axis=axis,ratio=ratio,**kw)
    req['station_rule']=dict(mode='chain',datum=datum+'XYZ'[axis])
    req['paper']['frame']=[-350,-350,500,500]
    return req


class CollarRows(TestCase):
    def test_complete_physical_repeat_wins_over_intermediate_groove(self):
        for n,axis,inner,scale in product((2,3,7),range(3),(False,True),(.25,1.,2.)):
            raw=collars([A]*n,axis=axis,inner=inner,offset=(17,-11,6))
            original=deepcopy(raw)
            g,=check(raw,scale)
            self.assertEqual(raw,original)
            self.assertEqual(g['display'],str(2*n)+'-R2')
            region,=g['structure']
            self.assertEqual(region['feature'],'repeated_collar')
            self.assertEqual(region['count_per_collar'],2)
            self.assertEqual(len(region['collars']),n)
            self.assertEqual(len(set(region['faces'])),2*n)
            if inner:
                self.assertFalse(groups(trace(raw)))

    def test_groove_run_keeps_its_end_roots_and_its_true_widths(self):
        for inner in (True,False):
            for n in (2,3,5):
                g,=check(bank([A]*n,inner=inner))
                block,=g['structure']
                self.assertEqual((block['feature'],len(block['floors']),g['count']),
                                 ('repeated_groove',n,n*2))
        self.assertFalse(groups(trace(twin())))

    def test_ends_and_qualifiers_survive_a_change_in_one_row(self):
        rnd=Random(771)
        for inner in (True,False):
            body=collars([(9,1,2,8)]*3,inner=inner)
            rnd.shuffle(body['faces'])
            for i,r in enumerate(body['faces']):
                r['j']=i+51
            result=check(body)
            self.assertCountEqual([g['display'] for g in result],['3-R1','3-R2'])
            roots=measure(body['faces'])['roots']
            lookup={q['face']:q for q in roots}
            for g in result:
                self.assertEqual(len({lookup[f]['direction'] for f in g['faces']}),1)
            specs={roots[2]['face']:'local qualifier'}
            for g in group_roots(trace(body),roots,.4,METRICS,specs=specs):
                self.assertEqual({specs.get(k,'') for k in g['faces']},{g['requirement']})
                if g['requirement']:
                    self.assertEqual(g['count'],1)
            g,=check(collars([(9,0,2,8)]*3,inner=inner))
            self.assertEqual(g['display'],'3-R2')
            results=check(collars([A,A,(9,3,3,8),A,A],inner=inner))
            self.assertEqual([g['display']for g in results],['4-R2','2-R3','4-R2'])

    def test_every_cylinder_and_width_link_survives_in_all_view_directions(self):
        for axis,rev,vert,n in product(range(3),(False,True),(False,True),(2,3)):
            request=plan([A]*n,axis=axis,reverse=rev,vertical=vert)
            s=proposed(request)
            sizes=[p['text'] for p in s['dimensions']]
            self.assertCountEqual(sizes,['Φ50',str(n+1)+'-Φ34',str(n)+'×9','12' if n==2 else '2×12',
                                        '15',str(21*n+19)])
            raw=request['profile']
            visible,measured=verify(evidence(request),raw)
            self.assertTrue(visible['complete'] and measured['complete'],measured['checkpoints'])
            rows=measured['measurements']
            self.assertEqual(len({r['face']for r in rows}),2*n+1)
            self.assertEqual(len([r for r in rows if r['edges']]),2)
            cylinders=[r for r in rows if r['diameter']==34]
            self.assertEqual(len(cylinders),n+1)
            spans=[b-a for a,b in (r['straight'] for r in cylinders)]
            self.assertCountEqual(spans,[14,13]+[8]*(n-1))
            self.assertEqual(len(observations(request)['display']),4)

    def test_repeated_sizes_are_still_independently_variable(self):
        for n,datum in product((2,3,5),'+-'):
            req=plan([A]*n,datum)
            together=envelopes(req)
            req['station_rule'].update(width_groups='individual',diameter_groups='individual')
            separate=envelopes(req)
            self.assertEqual(len(separate),(2*n+2)*(2*n+1)//2)
            for k,r in separate.items():
                for key in ('nominal_mm','range_mm'):
                    self.assertEqual(together[k][key],r[key])
                self.assertEqual(len(together[k]['coefficients']),len(r['coefficients']))
            self.assertEqual(len(evidence(req)['display']),2*n+1)

    def test_other_width_stays_visible_and_radius_count_does_not_change(self):
        shapes=[A,(11,2,2,8),A]
        sizes=[q['text'] for q in proposed(plan(shapes))['dimensions']]
        self.assertIn('11',sizes)
        self.assertEqual(sizes.count('9'),2)
        self.assertNotIn('3×9',sizes)
        self.assertIn('4-Φ34',sizes)
        self.assertEqual(check(collars(shapes))[0]['display'],'6-R2')

    def test_wrong_quantity_or_one_changed_journal_invalidates_the_representative(self):
        req=plan([A]*3)
        raw=req['profile']
        before=evidence(req)
        record,=[r for r in before['proof']['records'] if r['dimension']['fields'][0].startswith('4-')]
        from test_process_printed_size import label
        row=before['display'][record['name']]
        record['dimension']['fields'][0]=row['prefix']='3-<MOD-DIAM>'
        label(record,row,'3-<MOD-DIAM>34')
        self.assertFalse(verify(before,raw)[1]['complete'])
        updated=plan([A,(9,2,2,10),A])
        self.assertFalse(verify(evidence(req),updated['profile'])[1]['complete'])
        req['station_rule']['direct_segments']=[dict(ends_mm=[21,30])]
        self.assertFalse(proposed(req).get('width_groups'))
