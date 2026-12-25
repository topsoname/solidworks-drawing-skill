"""Independent analytic controls for partial-length arms and pierced plates."""
from copy import deepcopy
from itertools import permutations, product
from unittest import TestCase

from process_blank_check import compare_outline, sheet
from process_open_slots import openings
from process_plate_chain import verify_routes
from process_slot_scheme import dimension_scheme
from test_process_open_slots import match, solid


def model(**kw):
    return solid(**dict(dict(count=1,short=5.,c=0.,
        holes=[(18.,24.,4.),(18.,32.,4.),(29.,24.,4.),(29.,32.,4.),(8.,27.,3.)]),**kw))


def datums(**kw):
    return dict(dict(origin='+X',row='+Y',positioning='common',depth_positioning='chain'),**kw)


def scheme_for(**kw):
    stock = sheet(model(),'+Z')
    return dimension_scheme(stock,openings(stock),datums(**kw))


def read(scheme):
    observed = []
    for i,s in enumerate(scheme['controls']):
        role = s['role']
        if role not in ('locate','spacing','arm','bore'):
            continue
        row = dict(role=role,value=s['value_mm'],axis=s.get('axis'),name='D'+str(i))
        if role in ('locate','spacing'):
            row.update(tips=[[0.,x] if row['axis']==1 else [x,0.] for x in s['ends']],
                       rims=[group[0] for group in s['candidates'] if group])
            if role=='locate':
                row['datum'] = s['ends'][0]
        elif role=='arm':
            row.update(short=s['edges'][0],opposite=s['ends'][1])
        else:
            row.update(rim=s['members'][0],quantity=s['quantity'],suffix=s['suffix'])
        observed.append(row)
    return observed


class PlateChain(TestCase):
    def test_short_arm_and_full_bores_transform_with_the_real_planes(self):
        total = 0
        for perm,signs,leg in product(permutations(range(3)),product((1,-1),repeat=3),(0.,1.5)):
            def transform(p):
                return [s*p[i] for i,s in zip(perm,signs)]
            for sign in '-+':
                normal = sign+'XYZ'[perm.index(2)]
                t = sheet(model(c=leg,transform=transform),normal)
                shape = openings(t)
                self.assertEqual(len(t['holes']),5)
                self.assertEqual([a['length'] for a in shape['arms']],[33.])
                self.assertEqual((shape['mouth_count'],shape['corner_count']), (2,4) if leg else (0,0))
                axis = ['XYZ'[perm.index(i)] for i in (0,1)]
                spec = datums(origin='+'+axis[0],row='-'+axis[1])
                p = dimension_scheme(t,shape,spec)
                self.assertEqual(len(p['links']),5)
                self.assertEqual(sorted(map(len,p['components'])),[1,5])
                total += 1
        self.assertEqual(total,192)

    def test_holes_share_only_their_true_coordinate(self):
        p = scheme_for()
        self.assertTrue(verify_routes(p,read(p))['complete'])
        measures = [(s['role'],s['value_mm']) for s in p['controls']]
        self.assertEqual(measures,[('overall',36.),('overall',38.),('thickness',7.),
            ('locate',7.),('locate',18.),('locate',28.),('locate',6.),('spacing',5.),
            ('spacing',3.),('spacing',8.),('arm',33.),('bore',4.),('bore',3.),
            ('width',8.),('radius',4.)])
        diameters = [s for s in p['controls'] if s['role']=='bore']
        self.assertEqual([s['quantity'] for s in diameters],[4,1])
        self.assertEqual([s['suffix'] for s in diameters],['贯穿','贯穿'])
        self.assertEqual(len(set(ref for item in diameters for ref in item['members'])),5)

    def test_wrong_datum_same_printed_value_or_lost_link(self):
        plan = scheme_for()
        rows = read(plan)
        origin = next(r for r in rows if r['role']=='locate' and r['value']==18.)
        self.assertEqual(origin['datum'],36.)
        origin['datum']=0.
        self.assertFalse(verify_routes(plan,rows)['complete'])
        for role in ('arm','locate','bore','spacing'):
            rows = read(plan)
            extra = next(r for r in rows if r['role']==role)
            self.assertFalse(verify_routes(plan,rows+[deepcopy(extra)])['complete'])
            rows.remove(extra)
            self.assertFalse(verify_routes(plan,rows)['complete'])
        for key,x in (('quantity',1),('suffix',''),('rim','same_diameter_elsewhere')):
            rows = read(plan)
            q = next(r for r in rows if r.get('quantity')==4)
            q[key]=x
            self.assertFalse(verify_routes(plan,rows)['complete'])

    def test_common_basis_and_chain_have_different_intervals(self):
        p = scheme_for()
        rows = read(p)
        q = scheme_for(depth_positioning='common')
        self.assertFalse(verify_routes(q,rows)['complete'])
        self.assertTrue(verify_routes(q,read(q))['complete'])
        for r in rows:
            if r['role']=='spacing':
                r['tips']=[[-8.,y] for x,y in r['tips']]
        bad=verify_routes(p,rows)
        self.assertFalse(bad['complete'])
        self.assertEqual(bad['checkpoints'][0]['kind'],'plate_chain_break')
        split=dict(axis=1,station=32.,reason='avoid_opening',separation_mm=8.)
        self.assertTrue(verify_routes(p,rows,[split])['complete'])
        self.assertFalse(verify_routes(p,rows,[dict(split,station=24.)])['complete'])

    def test_unequal_return_or_holes_on_one_model_only(self):
        a = model()
        b = model(h=5.,digest='b')
        t,obs = compare_outline(a,b,match(),'+Z')
        self.assertEqual(obs['through_holes'],5)
        shape = openings(t)
        for input_data in (dict(origin='-X',row='+Y',positioning='common'),
                           datums(depth_positioning='automatic')):
            with self.assertRaises(ValueError):
                dimension_scheme(t,shape,input_data)
        for changed in (dict(short=6.),dict(holes=[]),dict(holes=[(18.,24.,5.)])):
            with self.assertRaises(ValueError):
                compare_outline(a,model(h=5.,digest='b',**changed),match(),'+Z')

    def test_an_unrelated_step_does_not_count_as_an_arm(self):
        for leg in (0.,1.5):
            stock = sheet(model(c=leg),'+Z')
            arm, = openings(stock)['arms']
            stock['walls'][arm['flat']]['props'][1] *= -1.
            with self.assertRaises(ValueError):
                openings(stock)
