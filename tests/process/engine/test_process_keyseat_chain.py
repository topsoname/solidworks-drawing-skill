"""Keyseat chain limits and readback share the original cut and diameter."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chain import bounds, number, pair
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_compare import bore, keyway, report
from .test_process_shaft import plan, shaft
from .test_process_stage import sleeve
from .test_process_vee import route


def identity():
    return dict(terms=[['depth', 1], ['span', 1], ['diameter', -1]],
                bind=dict(depth=['outgoing', 'K', 'depth'], span=['outgoing', 'K', 'across_shaft'],
                          diameter=['outgoing', 'shaft', 'diameter']), target=[0, 0])


def difference(metric, body):
    return dict(terms=[['before', 1], ['after', -1], ['d1', '-.5'], ['d2', '.5']],
                bind=dict(before=['incoming', 'K', metric], after=['outgoing', 'K', metric],
                          d1=['incoming', body, 'diameter'], d2=['outgoing', body, 'diameter']))


class KeyseatChainTests(TestCase):
    def test_slot_depth_binds_the_floor_instead_of_a_drill_point(self):
        for d in [route(), plan()]:
            a, b = d['operations']
            a['chains'] = dict(closure=identity())
            b['chains'] = dict(closure=identity(), radial=dict(difference('depth', 'shaft'), target=[0, 0]))
            original = deepcopy(d)
            rows = review(d)['operations']
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['chains']['closure']['closed'], ['0', '0'])
            self.assertEqual(rows[1]['chains']['radial']['closed'], ['0', '0'])
            self.assertEqual(d, original)
            report = sequence(d, [shaft(), shaft(floor=9.93), shaft(28.016, 9.93)], same_frame=True)
            self.assertEqual(report['status'], 'review_only', report.get('reason'))
            first, last = report['operations']
            c = first['measured_chains']['closure']
            self.assertEqual(c['readings'], dict(depth='4.295', span='24.155', diameter='28.45'))
            self.assertEqual(last['measured_chains']['closure']['readings']['depth'], '4.078')
            for row in (first, last):
                for result in row['measured_chains'].values():
                    self.assertEqual(result['closed'], ['0', '0'])

    def test_across_bore_shares_the_same_floor_during_enlargement(self):
        d = sleeve()
        check = difference('across_bore', 'h')
        d['operations'][1]['chains'] = dict(change=check)
        check['target'] = [-.01, .01]
        outer = dict(bore(20.), rev=False)
        r = stage(d, 'finish', report(outer, *keyway()), report(outer, *keyway(8.2)), same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(r['chains']['change']['closed'], ['-0.01', '0.01'])
        self.assertEqual(r['measured_chains']['change']['closed'], ['0', '0'])
        check['target'][0] = '-.009999999999999999'
        self.assertEqual(review(d)['failed'], 'finish')

    def test_later_grinding_only_adds_its_own_axis_shift(self):
        d = route()
        a, finish = d['operations']
        rough = dict(deepcopy(finish), id='rough', steps=[
            dict(method='turn', feature='shaft', max_offset=.02, diameter=[28.15, 28.25])])
        d['operations'].insert(1, rough)
        finish['steps'][0]['max_offset'] = .003
        finish['chains'] = dict(radial=difference('across_shaft', 'shaft'),
                                floor=dict(terms=[['old', -1], ['new', 1]],
                                           bind=dict(old=['incoming', 'K', 'axis_to_floor'],
                                                     new=['outgoing', 'K', 'axis_to_floor'])))
        result = review(d)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        for row in result['operations'][-1]['chains'].values():
            self.assertEqual(row['closed'], ['-0.003', '0.003'])
            k = row['shared_keyseats']['K']
            self.assertEqual(k['shift_allowance'], '0.003')
            self.assertEqual(k['original_floor_factor'], '0')

    def test_unknown_with_negative_coefficient_and_an_external_range(self):
        d = plan()
        c = identity()
        c.update(solve='adjust', target=[.04, .09], ranges=dict(fixture=[.01, .02]), increment=.01)
        c['terms'] += [['fixture', 1], ['adjust', -2]]
        d['operations'][0]['chains'] = dict(check=c)
        r = stage(d, 'slot', shaft(), shaft(floor=9.93), same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        q = r['chains']['check']
        self.assertEqual(q['permitted'], ['-0.035', '-0.015'])
        self.assertEqual(q['on_grid'], ['-0.03', '-0.02'])
        self.assertEqual(q['closed'], ['0.05', '0.08'])
        self.assertEqual(r['measured_chains']['check']['other_links'], ['0.01', '0.02'])

    def test_width_and_diameter_do_not_cancel_a_different_cylinder(self):
        d = plan()
        c = identity()
        c['bind']['diameter'] = ['outgoing', 'h', 'diameter']
        c['target'] = [16.4, 16.5]
        d['operations'][0]['chains'] = dict(closure=c)
        d['operations'][1]['chains'] = dict(width=dict(
            terms=[['old', 1], ['new', -1]], target=[0, 0],
            bind=dict(old=['incoming', 'K', 'width'], new=['outgoing', 'K', 'width'])))
        a, b = review(d)['operations']
        self.assertEqual(a['chains']['closure']['closed'], ['16.4', '16.5'])
        self.assertEqual(b['chains']['width']['closed'], ['0', '0'])

    def test_arbitrary_coefficients_match_independent_corners(self):
        for mode in ['depth', 'across_shaft', 'vee']:
            d = plan()
            a, b = [op['steps'][0] for op in d['operations']]
            if mode == 'across_shaft':
                del a['depth']
                a['across_shaft'] = [24.09, 24.21]
            if mode == 'vee':
                a.update(depth=[4.2, 4.4], vee_setting=dict(opening='+Y', included_deg=60,
                                                          height=[38.375, 38.385]))
                d['operations'][0]['locate'] = ['shaft']
            del b['slot_target']
            b.update(max_offset=.006)
            d['operations'][1]['chains'] = dict(mix=dict(
                terms=[['first', 2], ['second', -3], ['third', '.5'], ['width', '.15']],
                bind=dict(first=['incoming', 'K', 'depth'], second=['outgoing', 'K', 'across_shaft'],
                          third=['outgoing', 'K', 'axis_to_floor'], width=['incoming', 'K', 'width'])))
            result = review(d)['operations'][1]['chains']['mix']
            values = []
            metric = a['vee_setting']['height'] if mode == 'vee' else a[mode]
            for d1, d2, x, w, shift in product(bounds([28.4, 28.5]), bounds(b['diameter']),
                                                bounds(metric), bounds(a['width']), bounds([-.006, .006])):
                f = {'depth': d1/2-x, 'across_shaft': x-d1/2, 'vee': x-d1}[mode]
                y = f+shift
                values.append(2*(d1/2-f)-3*(d2/2+y)+y/2+number(.15)*w)
            self.assertEqual(result['closed'], pair((min(values), max(values))))

    def test_independent_rounding_cannot_break_the_diameter_identity(self):
        d = plan()
        d['operations'][0]['chains'] = dict(i=identity())
        for diameter, floor in [(28.450005, 9.93), (28.4500003, 9.9325433),
                                (28.45000001, 9.9300005)]:
            r = stage(d, 'slot', shaft(diameter), shaft(diameter, floor), same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(r['measured_chains']['i']['closed'], ['0', '0'])
