"""Declared additive operations and material left after a later cylindrical grind."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_compare import compare
from process_edges import matches
from process_route import review
from process_stage import stage
from .test_process_compare import bore, report
from .test_process_stage import sleeve


def model(od=65, size=38):
    r = od/2
    s = report(dict(bore(r), rev=False), bore(size/2))
    for i, z in enumerate((0, 10)):
        f = s['faces'][i]
        f['code'][2] = [-r, -r, z, r, r, z]
        f['props'] = [0, 0, 2*i-1]
        f['code'][1] = pi*(r*r-size*size/4)
    return s


def steps():
    d = sleeve()
    d['stock']['shaft']['diameter'] = [64.95, 65.01]
    d['stock']['h']['diameter'] = [37.99, 38.05]
    d['operations'] = []
    for name, key, stock, final in [('od', 'shaft', [65.04, 65.12], [65.02, 65.03]),
                                    ('id', 'h', [37.88, 37.96], [37.97, 37.98])]:
        params = dict(locate=['base', 'h' if name == 'od' else 'shaft'], clamp=['top'],
                      inspect_from=[key], highlight='red_thick')
        coat = dict(method='coat', feature=key, thickness=[.045, .055], diameter=stock)
        grind = dict(method='grind_'+name, feature=key, diameter=final,
                     max_offset=.001, remaining=[.004, .041])
        if name == 'od':
            params['shaft_view'] = 'top'
        else:
            grind['entry'] = 'top'
        d['operations'].append(dict(id='layer_'+name, steps=[coat], **params))
        d['operations'].append(dict(id='finish_'+name, steps=[grind], **params))
    return d


class CoatingTests(TestCase):
    def test_substrate_derived_from_both_tolerance_extremes(self):
        d = steps()
        d['operations'] = d['operations'][:1]
        d['stock']['shaft']['diameter'] = [27.905, 27.92]
        coat = d['operations'][0]['steps'][0]
        coat.update(thickness=[.025, .040], diameter=[27.955, 28])
        c = review(d)['operations'][0]['changes'][0]
        self.assertEqual(c['permitted_substrate'], ['27.905', '27.92'])
        self.assertEqual(c['result']['diameter'], ['27.955', '28'])
        for size in ([27.904, 27.920], [27.905, 27.921]):
            d['stock']['shaft']['diameter'] = size
            self.assertIn('反算范围', review(d)['reason'])
        coat['diameter'] = [27.98, 28]
        self.assertIn('层厚波动', review(d)['reason'])

    def test_as_applied_thickness_is_radial_and_after_grind_shares_one_substrate(self):
        d = steps()
        frozen = deepcopy(d)
        p = review(d)
        self.assertEqual(p['status'], 'review_only')
        self.assertEqual(d, frozen)
        self.assertEqual([op['changes'][0]['result']['diameter'] for op in p['operations']],
                         [['65.04', '65.12'], ['65.02', '65.03'], ['37.88', '37.96'], ['37.97', '37.98']])
        for i in (0, 2):
            c, g = [p['operations'][n]['changes'][0] for n in (i, i+1)]
            self.assertEqual(c['result']['coating']['remaining'], ['0.045', '0.055'])
            self.assertEqual(g['result']['coating']['remaining'], ['0.004', '0.041'])
            self.assertEqual(g['radial_stock'], ['0.004', '0.051'])
            self.assertEqual(g['result']['coating']['cumulative_offset'], '0.001')
        self.assertEqual(p['operations'][2]['changes'][0]['diametral_change'], ['-0.11', '-0.09'])

    def test_no_breakthrough_or_declared_residual_violations(self):
        for i, diameter in ((1, [65.012, 65.03]), (3, [37.97, 37.988])):
            d = steps()
            grind = d['operations'][i]['steps'][0]
            grind['remaining'] = [.005, .041]
            self.assertIn('磨后层厚', review(d)['reason'])
            grind['diameter'] = diameter
            self.assertIn('基体', review(d)['reason'])
        d = steps()
        del d['operations'][0]
        d['stock']['shaft']['diameter'] = [65.04, 65.12]
        self.assertIn('未提供涂覆层', review(d)['reason'])

    def test_multiple_grinds_accumulate_offset_but_not_shared_stock_error(self):
        d = steps()
        d['operations'] = d['operations'][:2]
        coat, grind = d['operations']
        coat['steps'][0].update(thickness=[.09, .11], diameter=[65.13, 65.23])
        second = deepcopy(grind)
        second['id'] = 'last'
        second['steps'][0]['remaining'] = [.003, .042]
        grind['steps'][0].update(diameter=[65.06, 65.08], remaining=[.024, .066])
        d['operations'].append(second)
        r = review(d)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        layer = r['operations'][-1]['outgoing']['shaft']['coating']
        self.assertEqual(layer['cumulative_offset'], '0.002')
        self.assertEqual(layer['remaining'], ['0.003', '0.042'])

    def test_hold_when_growth_is_unplanned_and_check_each_actual_step(self):
        d = steps()
        models = [model(), model(65.1), model(65.025), model(65.025, 37.9),
                  model(65.025, 37.975)]
        for i, op in enumerate(d['operations']):
            a, b = models[i:i+2]
            bare = compare(a, b, same_frame=True)
            self.assertEqual(bare['status'], 'hold' if i%2 == 0 else 'review_only')
            result = stage(d, op['id'], a, b, same_frame=True)
            self.assertEqual(result['status'], 'review_only', result.get('reason'))
            self.assertFalse(result['released'])
            change, = result['geometry']['cylinders']['changed']
            if i%2 == 0:
                self.assertEqual(change['nominal_radial_build'], .05)
                self.assertEqual(change['coating'], 'shaft' if i == 0 else 'h')
            else:
                self.assertEqual(change['nominal_radial_change'], .0375)
            mark, = result['edge_plan']
            self.assertEqual(mark['role'], 'outside' if i < 2 else 'mouth')
            self.assertEqual(mark['entry'], '+Z')

    def test_valid_final_diameter_alone_does_not_prove_thickness(self):
        d = steps()
        for a, b, name in [(model(64.95), model(65.12), 'layer_od'),
                           (model(65.01), model(65.04), 'layer_od'),
                           (model(65.025, 38.05), model(65.025, 37.88), 'layer_id')]:
            hold = stage(d, name, a, b, same_frame=True)
            self.assertEqual(hold['status'], 'hold')
            self.assertIn('实体半径变化', hold['reason'])
        # Growing OD as planned does not excuse loss of diameter in an unclaimed bore.
        self.assertEqual(stage(d, 'layer_od', model(), model(65.1, 37.99),
                               same_frame=True)['status'], 'hold')
        self.assertEqual(stage(d, 'layer_od', model(), model(65.1), same_frame=False)['status'], 'hold')

    def test_outer_rim_not_the_bore_or_far_end(self):
        d, part = steps(), model(65.1)
        d['operations'][0]['shaft_view'] = 'base'
        result = stage(d, 'layer_od', model(), part, same_frame=True)
        mark, = result['edge_plan']
        end, opposite, outer, inner = part['faces']
        edge = [0, 'c', 0, 0, 65.1, 360, 0, [], [], [0, 0, 0]]
        self.assertTrue(matches(mark, edge, [end, outer]))
        self.assertFalse(matches(mark, edge, [opposite, outer]))
        self.assertFalse(matches(mark, edge, [end, inner]))
        self.assertFalse(matches(mark, edge, [end, dict(outer, rev=True)]))
        del d['operations'][0]['shaft_view']
        self.assertEqual(review(d)['status'], 'hold')
        d['operations'][0]['shaft_view'] = 'top'
        d['planes']['top'] = '+X'
        self.assertEqual(review(d)['status'], 'hold')

    def test_hold_unsupported_coats_and_ambiguous_operations(self):
        for edit in ('negative', 'closed', 'repeat', 'compound', 'wrong', 'same_cycle',
                     'after', 'slot', 'end', 'blind', 'tolerance'):
            d = steps()
            outer, turn, inner, grind = d['operations']
            step = inner['steps'][0]
            if edit == 'negative':
                step['thickness'] = [0, .01]
            if edit == 'closed':
                step['thickness'] = [19, 20]
            if edit == 'repeat':
                grind['steps'] = [step]
            if edit == 'compound':
                inner['steps'].insert(0, dict(method='counterbore', entry='top', feature='h',
                                              diameter=[41, 42], depth=[2, 3]))
            if edit == 'wrong':
                step['feature'] = 'top'
            if edit == 'same_cycle':
                inner['steps'].extend(grind['steps'])
            if edit == 'after':
                turn['steps'][0]['method'] = 'turn'
            if edit == 'slot':
                grind['steps'] = sleeve()['operations'][0]['steps']
            if edit == 'end':
                step['entry'] = 'top'
            if edit == 'blind':
                d['stock']['h'].update(end='blind', depth=[1, 2])
            if edit == 'tolerance':
                step['diameter'] = [37.88, 37.9599]
            self.assertEqual(review(d)['status'], 'hold', edit)
