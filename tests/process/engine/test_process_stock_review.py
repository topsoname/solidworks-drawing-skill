"""Independent checks for rough stock diagnostics, not production dimensions."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chain import number
from process_rough_limits import _axial,_axial_key,_diameter,rough_limits
from process_stock_review import review,validate_anchor
from process_turning_lands import land_review
from test_process_rough_limits import control,proof


def case():
    stations,pairs = proof()
    axial,opposing,missing = _axial(stations,pairs)
    assert not missing
    keys = {_axial_key(q):q for q in stations['measurements']}
    return dict(view='v',scope='sample',axial=axial,opposing=opposing,
                radial=[],deferred=[]),keys


def pick(x,**options):
    return dict(basis='size_limits',anchor_mm=x,**options)


class ReserveTests(TestCase):
    def test_nominal_readback_is_never_a_size_release(self):
        a = control()
        before = deepcopy(a)
        q = rough_limits(a)
        self.assertEqual(a,before)
        self.assertTrue(q['complete'] and q['nominal_meets'])
        self.assertFalse(q['guaranteed'] or q['approved'] or q['released'])
        self.assertEqual(q['stock_status'],'review_sizes')
        alert, = q['stock_review']['attention']
        self.assertEqual(alert['names'],['diameter'])
        self.assertEqual(alert['view'],'long')
        self.assertEqual(alert['locations'][0]['printed'],'<MOD-DIAM>24')
        self.assertEqual(alert['surfaces'][0]['face'],1)
        self.assertEqual(alert['witness']['fixed_lower_mm'],'1.9')
        self.assertTrue(alert['witness']['unknown'])
        self.assertIsNone(alert['witness']['lower_mm'])
        self.assertEqual(land_review(dict(assessment=a))['stock_attention'],[alert])
        q = rough_limits(dict(a,reserve_policy=pick(0)))
        self.assertFalse(q['complete'])
        self.assertEqual(q['status'],'hold')
        self.assertEqual(q['checkpoints'],q['stock_review']['attention'])
        self.assertEqual(q['checkpoints'][0]['check'],'stock')

    def test_measurement_error_precedes_sensitivity(self):
        data = control()
        del data['drawing']['display']['length']
        q = rough_limits(data)
        self.assertFalse(q['complete'])
        self.assertEqual(q['stock_status'],'not_evaluated')
        self.assertNotIn('stock_review',q)
        data = control()
        data['gap']['minimum_mm'] = 2.1
        q = rough_limits(data)
        self.assertFalse(q['nominal_meets'] or q['complete'])
        self.assertNotIn('stock_review',q)
        self.assertEqual(q['checkpoints'][0]['kind'],'stock_shortfall')

    def test_exact_anchor_only_and_no_policy_guess(self):
        profile = dict(profile=[dict(kind=4001,face=i,start=[1,0]) for i in (3,4)])
        validate_anchor(pick(1,anchor_face=3),profile)
        for policy in [None,{},pick(1),pick(10),pick(1,anchor_face=True),
                       pick(1,anchor_face=1),pick(1,offset=0),pick('nan')]:
            with self.assertRaises(ValueError):
                if policy is None:
                    rough_limits(dict(control(),reserve_policy=None))
                else:
                    validate_anchor(policy,profile)
        with self.assertRaises(ValueError):
            rough_limits(dict(control(),reserve_policy=pick(0,anchor_face=2)))

    def test_one_diameter_at_two_stations_and_opposite_signs(self):
        a,k = case()
        for i,(side,diameter,allowance) in enumerate(
                [('outer',37,1.5),('outer',35,2.5),('inner',43,1.5)]):
            a['radial'].append(_diameter(dict(name=side,face=i,side=side,printed_mm='40'),
                                         dict(finished_mm=diameter,stock_mm=allowance)))
        q = review(a,k,1.5)
        self.assertEqual([r['lower_mm'] for r in q['radial']],['1.35','2.35','1.35'])
        self.assertEqual([r['boundary'] for r in q['radial']],['min','min','max'])
        self.assertEqual([r['boundary_mm'] for r in q['radial']],['40','38','40'])
        self.assertEqual([r['adverse_diameter_mm'] for r in q['radial']],['39.7','39.7','40.3'])
        self.assertEqual([r['faces'] for r in q['attention'] if r['kind']=='diameter_stock'],[[2],[0]])

    def test_fixed_window_and_piecewise_best_match_every_corner(self):
        a,k = case()
        q = review(a,k,1.5)
        self.assertEqual(len(q['attention']),1)
        self.assertEqual(q['attention'][0]['kind'],'opposing_stock')
        weak = q['opposing']
        self.assertEqual(weak['sum_mm'],'1.9')
        self.assertEqual(weak['per_side_upper_bound_mm'],'0.95')
        self.assertEqual(weak['short_by_mm'],'1.1')
        # Independent tenths, vertices of the five measured size ranges.
        for i,row in enumerate(q['fixed']):
            corners = []
            for sign in product((-1,1), repeat=5):
                u,v,w,x,y = [d*s for s,d in zip(sign,[2,2,2,2,3])]
                disp = [0,u,u+v,y-w-x,y-x,y]
                reserve = [15+(t-disp[i])*n for t,n in zip(disp,[-1,-1,1,-1,1,1])]
                corners.append((min(reserve[j] for j in (0,1,3)),min(reserve[j] for j in (2,4,5))))
            neg,pos = map(min,zip(*corners))
            self.assertEqual(number(row['negative_mm'])*10,neg)
            self.assertEqual(number(row['positive_mm'])*10,pos)
            self.assertEqual(number(row['best_fixed_plane_floor_mm'])*20,neg+pos)
            self.assertEqual(number(weak['per_side_upper_bound_mm'])*20,min(map(sum,corners)))
            r = weak['replay'][i]
            self.assertEqual(number(r['negative_mm'])+number(r['positive_mm']),number(weak['sum_mm']))
            self.assertIsNone(row['fixed_shift_window_mm'])
        self.assertLess(number(q['fixed'][0]['best_fixed_plane_floor_mm']),number(weak['per_side_upper_bound_mm']))

    def test_known_datum_only_and_tangent_interval(self):
        a,k = case()
        q = review(a,k,.9,pick(0))
        row, = q['fixed']
        self.assertEqual(q['attention'][0]['kind'],'fixed_stock')
        self.assertEqual(q['attention'][0]['anchor_mm'],0)
        self.assertEqual(len(q['opposing']['replay']),1)
        center = number(row['best_fixed_plane_floor_mm'])
        from process_chain import fmt
        test = review(a,k,fmt(center),pick(0))['fixed'][0]
        x,y = test['fixed_shift_window_mm']
        self.assertEqual(x,y)
        self.assertFalse(review(a,k,.8,pick(0))['attention'])

    def test_witness_is_signed_and_shared_widths_remain_independent(self):
        s,p = proof()
        for q in s['measurements'][2:4]:
            q.update(name='width',representative='width')
        a,k = case()
        a['axial'],a['opposing'],_ = _axial(s,p)
        k = {_axial_key(q):q for q in s['measurements']}
        out = review(a,k,1.5)
        rows = [t for t in out['opposing']['terms'] if t['name']=='width']
        self.assertEqual(len({r['key'] for r in rows}),2)
        self.assertEqual(out['attention'][0]['names'].count('width'),1)
        self.assertEqual(out['opposing']['sum_mm'],'1.9')
        a['opposing']['sum']['limiting_sizes_mm']['e']='81.7'
        with self.assertRaises(ValueError):
            review(a,k,1.5)

    def test_tied_shoulders_have_separate_witnesses_in_one_alert(self):
        stations = [dict(face=i,coordinate=x,normal=n)
                    for i,(x,n) in enumerate([(0,-1),(8,-1),(14,-1),(44,1)])]
        controls = [dict(faces=[0,r['face']],ends=[0,r['coordinate']],name='c'+str(r['face']),
                         reference=False,printed_mm=str(r['coordinate'])) for r in stations[1:]]
        pairs = {p['face']:dict(stock_mm=1,finished_mm=p['coordinate']-p['normal']) for p in stations}
        a,k = case()
        for order in (stations,stations[::-1]):
            a['axial'],a['opposing'],_ = _axial(dict(stations=order,measurements=controls),pairs)
            q = review(a,{r['name']:r for r in controls},1)
            issue, = q['attention']
            self.assertEqual(issue['faces'],[1,2,3])
            self.assertEqual(issue['names'],['c1','c2','c3'])
            cases = [q['opposing'],*q['tied']]
            self.assertEqual([c['negative']['station_mm'] for c in cases],[8,14])
            self.assertEqual([[v['value_mm'] for v in c['terms']] for c in cases],
                             [['8.2','43.7'],['14.2','43.7']])
            self.assertEqual([c['sum_mm'] for c in cases],['1.5','1.5'])

    def test_root_bounds_and_transition_are_selected_by_face(self):
        a,k = case()
        limits = [dict(anchor_mm=b['anchor_mm'],anchor_face=b['anchor_face'],status='size_only',
                       radial_mm=['0.75','1.4'],limiting_station_mm=2) for b in a['axial']]
        limits[1]['status'] = 'transition_changes'
        limits[2]['radial_mm'][0] = '0.49'
        a['deferred'] = [dict(name='d',face=8,nominal_mm='1',diameter_mm='18',
                              fixed_shoulders_and_radius_mm=['0.9','1.1'],root=dict(limits=limits))]
        out = review(a,k,.5)
        self.assertTrue(out['deferred'][0]['unknown'] and out['deferred'][0]['below_target'])
        self.assertEqual(out['deferred'][0]['worst'][0]['anchor_mm'],35)
        self.assertEqual(out['deferred'][0]['unsupported_anchors'],[1])
        out = review(a,k,.5,pick(0))
        self.assertFalse(out['attention'])
        self.assertEqual(out['deferred'][0]['lower_mm'],'0.75')
        out = review(a,k,.5,pick(9))
        self.assertIsNone(out['deferred'][0]['lower_mm'])
        self.assertTrue(out['deferred'][0]['unknown'])
