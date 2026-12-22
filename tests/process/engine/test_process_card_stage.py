"""Independent transcriptions must agree at the specified operation and step."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def op(name, *steps):
    return dict(id=name, locate=['base'], clamp=['pad'], inspect_from=['base'],
                steps=list(steps))


def drill(name, d, **opts):
    return dict(feature=name, method='drill', diameter=d, entry='top', **opts)


def item(name='B', key='P', d=(9, 9.1), role='control', **extra):
    return dict(operation=name, feature=key, element='hole', role=role,
                values=dict(entry='top', diameter=list(d), end='through'), **extra)


def plan(*claims):
    route = dict(units='mm', planes=dict(base='-Z', top='+Z', pad='+X'),
                 stock=dict(base=dict(kind='plane'), pad=dict(kind='plane'),
                            top={'kind': 'plane', 'from': 'base', 'size': [20, 21]},
                            shaft=dict(kind='shaft', diameter=[40, 40.1])),
                 operations=[
                     op('M', {'method': 'face', 'feature': 'top', 'from': 'base',
                              'size': [19, 19.1]}),
                     op('B', drill('P', [9, 9.1], end='through', xy=[-2, 5]),
                        drill('Q', [6, 6.1], end='blind', depth=[13, 14])),
                     op('A', dict(feature='P', method='ream', entry='top',
                                  diameter=[9.5, 9.52], max_offset=.03),
                        dict(feature='Q', method='tap', entry='top', size='M7',
                             end='partial', depth=[9, 10])),
                     op('K', dict(method='turn', feature='shaft', max_offset=0,
                                  diameter=[38.1, 38.2]))])
    return dict(method='card_stage', basis='卡组-1', route=route,
                items=list(claims) or [item()])


class StageCardTests(TestCase):
    def test_verify_control_and_retained_context_without_change(self):
        r = plan(item(), item(name='K', d=(9.5, 9.52), role='context'))
        original = deepcopy(r)
        out = recheck(r)
        self.assertEqual(original, r)
        self.assertEqual(recheck(r), out)
        self.assertFalse(out['released'] or out['approved'] or out['applied'])
        self.assertEqual(out['status'], 'review_only')
        self.assertEqual(out['unresolved'], [])
        self.assertEqual(out['items'][1]['methods'], [])

    def test_cannot_copy_future_hole_or_final_diameter_to_rough_stage(self):
        r = plan(item(), item(name='M'), item(d=(9.5, 9.52)), item(name='A'))
        out = recheck(r)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['unresolved'], [2, 3, 4])
        a, b, c = out['items'][1:]
        self.assertEqual(a['issues'], ['element_absent'])
        self.assertEqual(a['other_matches'][0]['operation'], 'B')
        self.assertEqual(b['issues'], ['diameter'])
        self.assertEqual(b['other_matches'], [
            dict(when='later', operation='A', step=1, method='ream')])
        self.assertEqual(c['other_matches'], [
            dict(when='earlier', operation='B', step=1, method='drill')])

    def test_single_setup_drill_then_ream(self):
        d = plan(item(step=1), item(), item(d=(9.5, 9.52), step=1), item(step=2))
        ops = d['route']['operations']
        ops[1]['steps'].append(ops[2]['steps'].pop(0))
        out = recheck(d)
        self.assertEqual(out['unresolved'], [2, 3, 4])
        a, b, c, e = out['items']
        self.assertEqual(a['methods'], ['drill'])
        self.assertEqual(b['methods'], ['drill', 'ream'])
        self.assertEqual(b['other_matches'][0]['when'], 'earlier')
        self.assertEqual(c['other_matches'][0]['step'], 3)
        self.assertEqual(e['issues'], ['different_feature'])

    def test_pilot_does_not_imply_tapped_layer(self):
        pilot = dict(operation='A', feature='Q', element='hole', role='control',
                     values=dict(diameter=[6, 6.1], entry='top', end='blind', depth=[13, 14]))
        thread = dict(operation='A', feature='Q', element='thread', role='control',
                      values=dict(entry='top', size='M7', end='partial', depth=[9, 10]))
        wrong = deepcopy(thread)
        wrong['values']['depth'] = [13, 14]
        d = plan(pilot, dict(pilot, role='context'), thread, dict(thread, operation='B'), wrong)
        out = recheck(d)
        self.assertEqual(out['unresolved'], [1, 4, 5])
        a, b, c, e, f = out['items']
        self.assertEqual(a['issues'], ['role'])
        self.assertTrue(b['pilot_only'])
        self.assertEqual(c['methods'], ['tap'])
        self.assertEqual(e['other_matches'][0]['step'], 2)
        self.assertEqual(f['issues'], ['depth'])

    def test_counterbore_is_not_through_diameter(self):
        shoulder = dict(operation='K', feature='P', element='counterbore', role='control',
                        values=dict(entry='top', diameter=[12, 12.1], depth=[3, 3.2]))
        d = plan(shoulder, item(name='K', role='context', d=(9.5, 9.52)),
                 item(name='K', d=(12, 12.1)))
        d['route']['operations'][-1]['steps'].append(
            dict(method='counterbore', feature='P', **shoulder['values']))
        out = recheck(d)
        self.assertEqual(out['unresolved'], [3])
        self.assertEqual(out['items'][2]['issues'], ['role', 'diameter'])
        self.assertEqual(out['items'][2]['other_matches'], [])

    def test_different_entrance_location_or_tolerance(self):
        a, b, c = item(), item(), item()
        a['values']['entry'] = 'base'
        b['values']['xy'] = [-2, -5]
        c['values']['diameter'] = [9, '9.100000000000000001']
        out = recheck(plan(a, b, c))
        self.assertEqual([x['issues'] for x in out['items']], [['entry'], ['xy'], ['diameter']])
        self.assertFalse(any(x['other_matches'] for x in out['items']))

    def test_plane_reference_and_shaft_stock(self):
        top = dict(operation='M', feature='top', element='plane', role='control',
                   values={'from': 'base', 'size': [19, 19.1]})
        od = dict(operation='K', feature='shaft', element='shaft', role='control',
                  values=dict(diameter=[40, 40.1]))
        d = plan(top, dict(top, values={'from': 'pad', 'size': [19, 19.1]}), od)
        out = recheck(d)
        self.assertEqual(out['unresolved'], [2, 3])
        self.assertEqual(out['items'][1]['issues'], ['from'])
        self.assertEqual(out['items'][2]['other_matches'], [
            dict(when='earlier', origin='stock')])

    def test_route_failure_is_not_an_empty_match(self):
        d = plan(item(), item(name='A'))
        d['route']['operations'][2]['steps'][0]['diameter'] = [8, 8.1]
        out = recheck(d)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['items'], [])
        self.assertEqual(out['unresolved'], [1, 2])
        self.assertEqual(out['failed'], 'A')

    def test_unrecognized_claims_are_not_ignored(self):
        for patch in (dict(operation='?'), dict(step=0), dict(step=True), dict(step=9),
                      dict(step=1, role='context'), dict(role='later'), dict(guess=1),
                      dict(element='outer'), dict(values={}),
                      dict(values=dict(item()['values'], depth=[1, 2])),
                      dict(values=dict(item()['values'], xy=[1])),
                      dict(values=dict(item()['values'], diameter=[9, 8]))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                recheck(plan(dict(item(), **patch)))
        for patch in (dict(items=[]), dict(basis=''), dict(allow=True)):
            with self.assertRaises(ValueError):
                recheck(dict(plan(), **patch))
