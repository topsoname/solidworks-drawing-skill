"""Current stage only. A later step never adds features to an earlier drawing."""
from copy import deepcopy
from unittest import TestCase

from process_route import review


def op(name, *steps, **kw):
    return dict(id=name, steps=list(steps), locate=['base', 'side'], clamp=['tab'],
                inspect_from=['base'], **kw)


def drill(name='h', xy=None, **kw):
    return dict(method='drill', feature=name, xy=[0, 0] if xy is None else xy, entry='top',
                diameter=[9.7, 9.8], **(kw or dict(end='through')))


def route(*ops):
    stock = {k: dict(kind='plane') for k in ('base', 'side', 'top', 'tab')}
    stock['top'].update({'from': 'base', 'size': [31, 31.2]})
    return dict(units='mm', stock=stock, operations=list(ops))


FACE = {'method': 'face', 'feature': 'top', 'from': 'base', 'size': [30, 30.05]}
REAM = dict(method='ream', feature='h', entry='top', diameter=[10, 10.02], max_offset=.03)
TAP = dict(method='tap', feature='h', entry='top', size='M11×1.25', end='partial', depth=[7, 8])


class ProcessTests(TestCase):
    def test_physical_state_precedes_control_and_snapshots_do_not_drift(self):
        data = route(op('face', FACE), op('pilot', drill()), op('finish', REAM))
        frozen = deepcopy(data)
        result = review(data)
        self.assertEqual(data, frozen)
        self.assertFalse(result['released'])
        a, b, c = result['operations']
        self.assertNotIn('h', a['outgoing'])
        self.assertEqual(a['changes'][0]['stock'], ['0.95', '1.2'])
        self.assertEqual(b['outgoing']['h']['diameter'], ['9.7', '9.8'])
        self.assertEqual(c['changes'][0]['radial_stock'], ['0.07', '0.19'])
        self.assertEqual(c['control'], {'h': ['ream']})
        self.assertIn('top', c['context_only'])
        self.assertEqual(c['outgoing']['h']['diameter'], ['10', '10.02'])

    def test_only_incoming_surfaces_can_locate(self):
        d = route(op('1', drill()), op('2', REAM))
        d['operations'][0]['locate'].append('h')
        result = review(d)
        self.assertEqual((result['failed'], result['pending'], result['operations']), ('1', ['2'], []))

    def test_missing_reference_does_not_invent_part(self):
        for kind in ('locate', 'clamp', 'inspect_from'):
            d = route(op('1', drill()))
            d['operations'][0][kind] = ['unknown']
            self.assertEqual(review(d)['status'], 'hold')

    def test_separate_inspection_and_clamping(self):
        d = route(op('1', drill()))
        d['operations'][0]['inspect_from'] = ['h']
        result = review(d)['operations'][0]
        self.assertEqual(result['inspect_from'], ['h'])
        self.assertNotIn('h', result['locate'])
        d['operations'][0]['clamp'] = ['base']
        d['operations'][0]['steps'] = [dict(FACE, feature='base', **{'from': 'top'})]
        self.assertEqual(review(d)['status'], 'hold')

    def test_same_operation_multiple_steps_preserve_intermediate_state(self):
        r = review(route(op('a', drill(), REAM)))['operations'][0]
        self.assertEqual(r['control'], {'h': ['drill', 'ream']})
        self.assertEqual(r['changes'][0]['result']['diameter'][1], '9.8')

    def test_cut_rolls_back_on_missing_pilot_bad_offset_or_insufficient_material(self):
        for bad in (dict(REAM, max_offset=.1), dict(REAM, max_offset=-.01),
                    dict(REAM, diameter=[9, 9.5]), dict(REAM, entry='base'),
                    dict(REAM, allowance=[.08, .3]), dict(REAM, feature='absent'),
                    {k: v for k, v in REAM.items() if k != 'max_offset'}):
            with self.subTest(step=bad):
                r = review(route(op('p', drill(), bad), op('q', FACE)))
                self.assertEqual(r['status'], 'hold')
                self.assertEqual(r['operations'], [])
                self.assertEqual(r['pending'], ['q'])

    def test_od_uses_reverse_direction_and_worst_eccentricity(self):
        d = route(op('A', dict(method='grind_od', feature='s', diameter=[40, 40.01], max_offset=.01)))
        d['stock']['s'] = dict(kind='shaft', diameter=[40.2, 40.4])
        row = review(d)['operations'][0]
        self.assertEqual(row['changes'][0]['radial_stock'], ['0.085', '0.21'])

    def test_through_pilot_does_not_become_through_tap(self):
        result = review(route(op('a', drill()), op('b', TAP)))
        a, b = result['operations']
        self.assertNotIn('thread', a['outgoing']['h'])
        layer = b['outgoing']['h']
        self.assertEqual(layer['end'], 'through')
        self.assertEqual(layer['thread']['end'], 'partial')
        self.assertEqual(layer['thread']['depth'], ['7', '8'])
        self.assertEqual(b['control'], {'h': ['tap']})

    def test_each_partial_layer_uses_the_minimum_current_wall(self):
        counter = dict(method='counterbore', feature='h', entry='top',
                       diameter=[12, 13], depth=[30, 31])
        bad = [op('A', drill(end='blind', depth=[30, 31.1])), op('A', drill(), counter),
               op('A', drill(), dict(TAP, depth=[30, 31]))]
        for action in bad:
            d = dict(route(action), planes=dict(top='+Z', base='-Z'))
            self.assertEqual(review(d)['status'], 'hold')
        d = dict(route(op('A', FACE, drill(), TAP)), planes=dict(top='+Z', base='-Z'))
        checks = review(d)['operations'][0]['depths']['h']
        self.assertEqual(checks, dict(thread=dict(wall=['30', '30.05'], min_clearance='22')))
        del d['planes']
        self.assertEqual(review(d)['operations'][0]['depths']['h']['thread']['status'], 'wall_unknown')

    def test_opposite_face_cut_rechecks_preexisting_partial_layers(self):
        back = dict(FACE, feature='base', **{'from': 'top'})
        d = route(op('A', drill(), dict(TAP, depth=[29.9, 30.1])), op('B', back))
        d['planes'] = dict(top='+Z', base='-Z')
        d['operations'][1]['locate'] = ['top', 'side']
        self.assertEqual(review(d)['failed'], 'B')
        back['size'] = [30.5, 30.6]
        r = review(d)['operations'][1]
        self.assertEqual(r['depths']['h']['thread']['min_clearance'], '0.4')
        self.assertEqual(r['changes'][0]['stock'], ['0.4', '0.7'])
        back['size'] = [31.5, 32]
        self.assertEqual(review(d)['status'], 'hold')

    def test_nonparallel_face_dimension_and_axial_keyseat_are_rejected(self):
        d = dict(route(op('A', drill())), planes=dict(top='+Z', base='-X'))
        self.assertEqual(review(d)['status'], 'hold')
        d['planes']['base'] = '-Z'
        d['operations'][0]['steps'].append(dict(method='keyseat', feature='k', bore='h',
                                                direction='+Z', width=[2, 3], across_bore=[11, 12]))
        self.assertEqual(review(d)['status'], 'hold')

    def test_no_depth_from_lost_origin(self):
        steps = [drill(end='blind', depth=[10, 11]), FACE]
        self.assertEqual(review(route(op('a', *steps)))['status'], 'hold')
        self.assertEqual(review(route(op('a', drill(), TAP, FACE)))['status'], 'hold')

    def test_pilot_and_secondary_ends_checked_separately(self):
        pilot = drill(end='blind', depth=[8, 9])
        counter = dict(method='counterbore', feature='h', diameter=[14, 15],
                       entry='top', depth=[1, 2])
        for step in (TAP, dict(TAP, end='through'), dict(counter, depth=[6, 8]),
                     dict(counter, diameter=[9.8, 12]), dict(TAP, entry='base')):
            self.assertEqual(review(route(op('a', pilot, step)))['status'], 'hold')
        row = review(route(op('a', pilot, counter)))['operations'][0]['outgoing']['h']
        self.assertEqual(row['counterbore']['depth'], ['1', '2'])
        self.assertEqual(row['depth'], ['8', '9'])

    def test_rejects_guessing_and_conflicting_fields(self):
        for step in (dict(drill(), depth=[4, 5]), drill(end='blind'), dict(drill(), hint=5),
                     dict(drill(), diameter=[7, 4]), dict(drill(), method='unknown')):
            self.assertEqual(review(route(op('a', step)))['status'], 'hold')
        for data in (dict(route(op('a', drill())), units='inch'), route(), route(op('a', FACE), op('a', drill()))):
            with self.assertRaises(ValueError):
                review(data)

    def test_chain_uses_stage_dimensions_and_cannot_drift_from_the_route(self):
        spec = dict(terms=[['first', 1], ['last', -1]],
                    bind=dict(first=['incoming', 'top', 'size'], last=['outgoing', 'top', 'size']),
                    target=[.95, 1.2])
        face = dict(FACE)
        data = route(op('A', face, chains={'removed': spec}))
        check = review(data)['operations'][0]['chains']['removed']
        self.assertEqual(check['closed'], ['0.95', '1.2'])
        self.assertEqual(check['bound_ranges']['last'], ['30', '30.05'])
        face['size'] = [30.01, 30.07]
        self.assertEqual(review(data)['status'], 'hold')

    def test_chain_cannot_relabel_or_override_bound_dimensions(self):
        spec = dict(terms=[['a', 1], ['b', -1]], target=[0, 2])
        link = ['outgoing', 'h', 'diameter']
        for bad in (dict(bind=dict(a=link, b=link)),
                    dict(bind=dict(a=link, b=['incoming', 'h', 'diameter'])),
                    dict(bind=dict(a=link), ranges=dict(a=[10, 11], b=[5, 6])),
                    dict(bind=dict(a=link, b=['outgoing', 'h', 'depth'])),
                    dict(bind=dict(a=link, b=['outgoing', 'h', 'xy']))):
            r = review(route(op('A', drill(), chains={'bad': dict(spec, **bad)})))
            self.assertEqual(r['status'], 'hold')

    def test_chain_only_measures_the_specified_hole_layer(self):
        spec = dict(terms=[['pilot', 1], ['tap', -1]],
                    bind=dict(pilot=['incoming', 'h', 'depth'], tap=['outgoing', 'h', 'thread_depth']))
        data = route(op('A', drill(end='blind', depth=[11, 12])), op('B', TAP, chains={'gap': spec}))
        self.assertEqual(review(data)['operations'][-1]['chains']['gap']['closed'], ['3', '5'])

    def test_unattainable_chain_blocks_this_stage(self):
        spec = dict(terms=[['d', 1], ['k', -1]], ranges=dict(d=[10, 11]), solve='k', target=[2, 2.1])
        r = review(route(op('a', drill()), op('b', REAM, chains={'offset': spec})))
        self.assertEqual((r['failed'], len(r['operations'])), ('b', 1))

    def test_circle_reuses_design_geometry_but_separates_operations(self):
        steps = [drill(n, xy=p) for n, p in zip('abc', [[6, 0], [0, 6], [-6, 0]])]
        group = dict(members=['a', 'b', 'c'], tolerance=.001)
        d = route(op('p', *steps, groups=[group]))
        circle = review(d)['operations'][0]['groups'][0]['circle']
        self.assertEqual(circle['diameter'], 12)
        self.assertFalse(circle['uniform'])
        steps[2]['entry'] = 'base'
        self.assertEqual(review(d)['status'], 'hold')
        self.assertEqual(review(route(op('1', steps[0]), op('2', *steps[1:], groups=[group])))['status'], 'hold')

    def test_two_holes_need_axis_evidence(self):
        data = dict(members=['a', 'b'], tolerance=.001)
        d = route(op('1', drill()), op('2', drill('a', [6, 0]), drill('b', [-6, 0]), groups=[data]))
        self.assertEqual(review(d)['status'], 'hold')
        data['axis'] = 'h'
        self.assertEqual(review(d)['operations'][-1]['groups'][0]['circle']['diameter'], 12)
