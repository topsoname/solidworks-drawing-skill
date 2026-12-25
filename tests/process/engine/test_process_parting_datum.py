"""Recover both cut planes, preserving the common kerf at either sign of Z."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_chain import bounds, pair
from process_parting import parting, plan


def spec(**kw):
    return dict(units='mm', axial=dict(basis='F', toward_bar='-Z', **kw))


def examples():
    return dict(lengths={'stock': [230, 230]}, pieces=3, projection=[70, 71],
                face_loss=[.4, .6], kerf=[3.8, 4.2], min_grip=18, clearance=3)


class Separation(TestCase):
    def test_contact_and_tool_travel_are_not_the_same_reference(self):
        d = spec(pass_end=[-45, -45], end_facing=dict(length=[40, 40]))
        x = parting(d)
        self.assertEqual(x['pass_reach'], ['45', '45'])
        self.assertEqual(x['after_facing'], ['40', '40'])
        self.assertEqual(x['status'], 'hold')
        self.assertEqual(x['checkpoints'][0]['kind'], 'missing_cut')
        self.assertNotIn('to_remove', x)
        d['cut_length'] = [42, 42]
        y = parting(d)
        self.assertEqual(y['source'], 'stated')
        self.assertEqual(y['to_remove'], ['2', '2'])
        self.assertFalse(y['released'])

    def test_same_piece_by_three_edges_in_either_direction(self):
        for s, (edge, station) in product((-1, 1), [('piece', 61), ('centre', 63), ('bar', 65)]):
            d = spec(cut=dict(station=[station*s]*2, reference=edge),
                     end_facing=dict(length=[60]*2, remove=[1]*2))
            d['axial']['toward_bar'] = '-Z' if s<0 else '+Z'
            d['kerf'] = [4]*2
            before = deepcopy(d)
            r = parting(d)
            self.assertEqual(d, before)
            self.assertEqual(r['status'], 'review_only')
            self.assertEqual(r['cut_length'], ['61']*2)
            self.assertEqual(r['far_edge'], ['65']*2)
            self.assertEqual(r['to_remove'], ['1']*2)
            self.assertFalse(r['released'])

    def test_endpoints_enumerated_with_one_width_per_case(self):
        for sign, (edge, share) in product((-1, 1), [('piece', 0), ('centre', Fraction(1,2)), ('bar', 1)]):
            d = spec(cut=dict(station=sorted([sign*65.9,sign*66.1]), reference=edge))
            d['axial']['toward_bar'] = '-Z' if sign<0 else '+Z'
            d.update(examples())
            row = parting(d)
            planes = [(z-k*share, z+k*(1-share), z+k*(1-share)+f)
                      for z,k,f in product(bounds([65.9,66.1]),bounds(d['kerf']),bounds(d['face_loss']))]
            cut, far, advance = [pair([min(col),max(col)]) for col in zip(*planes)]
            self.assertEqual(row['cut_length'], cut)
            self.assertEqual(row['separation']['far_edge'], far)
            self.assertEqual(row['pitch'], advance)
            if edge=='bar':
                self.assertEqual(row['pitch'], ['66.3', '66.7'])
                self.assertEqual(row['status'], 'review_only')
                self.assertEqual(row['by_source']['stock']['last_stock'], ['96.6', '97.4'])
            else:
                self.assertEqual(row['status'], 'hold')

    def test_batch_keeps_same_kerf_correlation_at_last_part(self):
        d = spec(cut=dict(station=[-66.1,-65.9], reference='bar'))
        d.update(examples(),initial_trim=[0,0],batch=dict(quantity=6,reserve_after_cut=29.9))
        del d['pieces']
        row = parting(d)
        self.assertEqual(row['status'], 'review_only')
        self.assertEqual(row['pitch'], ['66.3', '66.7'])
        stock = row['by_source']['stock']
        self.assertEqual(stock['material_capacity'],3)
        self.assertEqual(stock['bars_required'],2)
        self.assertEqual(stock['last_bar']['remnant'], ['29.9','31.1'])
        d['batch']['reserve_after_cut']=29.91
        self.assertEqual(parting(d)['by_source']['stock']['bars_required'],3)

    def test_correlated_after_facing_and_explicit_removal(self):
        d = spec(end_facing=dict(length=[59.9,60.1],remove=[.95,1.05]))
        row = parting(d)
        self.assertEqual(row['source'],'facing_chain')
        self.assertEqual(row['cut_length'],['60.85','61.15'])
        self.assertEqual(row['to_remove'],['0.95','1.05'])
        d['cut_length']=[60.85,61.15]
        explicit=parting(d)
        self.assertEqual(explicit['to_remove'],['0.75','1.25'])
        self.assertEqual(explicit['checkpoints'][0]['kind'],'end_removal')

    def test_shortage_and_conflicting_planes_never_release(self):
        d = spec(cut=dict(station=[-60,-60],reference='piece'),
                 end_facing=dict(length=[60,60.1],remove=[.1,.5]))
        d['cut_length']=[60.5,61]
        r=parting(d)
        self.assertEqual(r['status'],'hold')
        self.assertEqual({q['kind']for q in r['checkpoints']},
                         {'short_length','declared_length','end_removal'})
        self.assertFalse(r['released'])

    def test_width_optional_only_at_the_workpiece_edge(self):
        d=spec(cut=dict(station=[-60,-60],reference='piece'))
        r=parting(d)
        self.assertEqual(r['status'],'review_only')
        self.assertNotIn('far_edge',r)
        for ref in ('centre','bar'):
            d['axial']['cut']['reference']=ref
            d['cut_length']=[60,60]
            row=parting(d)
            self.assertEqual(row['status'],'hold')
            self.assertEqual(row['checkpoints'][0]['kind'],'missing_kerf')
            self.assertNotIn('far_edge',row)

    def test_bad_sign_and_impossible_piece(self):
        for station, key in [([1,2], 'direction'), ([-3,-2], 'piece_length')]:
            d=spec(cut=dict(station=station,reference='bar'))
            d['kerf']=[4,4]
            r=parting(d)
            self.assertEqual(r['status'],'hold')
            self.assertIn(key,[q['kind']for q in r['checkpoints']])

    def test_plan_and_downstream_inputs_use_actual_piece_band(self):
        ax=spec(cut=dict(station=[-66.1,-65.9],reference='bar'))['axial']
        args=dict(examples(),axial=ax)
        r=plan(args,[61.5,62.5])
        self.assertEqual(r['cut_length'],['61.7','62.3'])
        self.assertEqual(r['pitch'],['66.3','66.7'])
        self.assertEqual(r['separation']['declared_length'],['61.5','62.5'])
        self.assertEqual(plan(args,[61.8,62.5])['status'],'hold')

    def test_transferred_length_only_from_piece_side(self):
        from test_process_pickup import example
        d=example()
        ref=parting(d)
        del d['cut_length']
        d.update(spec(cut=dict(station=[-44,-44],reference='bar')),kerf=[4,4])
        r=parting(d)
        self.assertEqual(r.pop('separation')['cut_length'],['40','40'])
        self.assertEqual(ref,r)

    def test_invalid_fields_or_double_charge(self):
        for term in [dict(basis=' '),dict(toward_bar='Z'),dict(station=[-47,-47]),
                     dict(end_facing=dict(length=[32,32],remove=[-1,1])),
                     dict(cut=dict(station=[-55,-55],reference=[])),
                     dict(cut=dict(station=[-55,-55],reference='left')),
                     dict(cut=dict(station=[-55,-55],reference='bar',basis='other'))]:
            d=spec()
            d['axial'].update(term)
            with self.assertRaises(ValueError): parting(d)
        d=spec(cut=dict(station=[-64,-64],reference='piece'))
        with self.assertRaises(ValueError):
            parting(dict(d,kerf=[4,4],combined_loss=[6,6]))
        with self.assertRaises(ValueError):
            plan(dict(examples(),axial=d['axial'],cut_length=[64,64]),[64,64])
