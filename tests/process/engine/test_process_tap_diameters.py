"""The tapping drill, the pre-tap hole and the finished crest do different jobs."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from .test_process_route import drill, op, route
from .test_process_tapping import plan


def limits(mode='cut'):
    return dict(tool='T1' if mode == 'cut' else 'T2', material='test material',
                mode=mode, thread_size='M10×1.5', thread_class='6H',
                basis='given process specification', minor_basis='given final limits',
                pilot_limits=[8.45, 8.6] if mode == 'cut' else [9.25, 9.35],
                minor_limits=[8.4, 8.65])


def inspection():
    return dict(basis='inspection sheet', feature='h', thread_size='M10×1.5', thread_class='6H',
                minor=dict(instrument='pins', range=[8.5, 8.56]),
                thread=dict(instrument='thread gauge', go_conforms=True, no_go_conforms=True))


def example(mode='cut', report=False):
    spec = limits(mode)
    if report:
        spec['inspection'] = inspection()
    step = dict(method='tap', feature='h', entry='top', end='through', size='M10×1.5',
                tap_diameters=spec)
    pilot = dict(drill(), diameter=[8.48, 8.51] if mode == 'cut' else [9.29, 9.31])
    return route(op('pilot', pilot), op('finish', step))


def tap(data):
    return data['operations'][1]['steps'][0]


def run(data):
    saved = deepcopy(data)
    result = review(data)
    if data != saved:
        raise AssertionError('modified route')
    return result


def final(data):
    result = run(data)
    if result['status'] != 'review_only':
        raise AssertionError(result['reason'])
    return result['operations'][-1]


def details(data):
    return final(data)['changes'][-1]['tap_diameters']


def chain(phase, kind):
    return dict(terms=[['d', 1]], bind=dict(d=[phase, 'h', kind]))


class TapDiametersTests(TestCase):
    def assertHeld(self, data, word='', stage='finish'):
        report = run(data)
        self.assertEqual(report['status'], 'hold')
        self.assertEqual(report['failed'], stage)
        self.assertIn(word, report['reason'])
        self.assertNotIn('thread', report['operations'][0]['outgoing']['h'])

    def test_same_thread_two_tools_different_pilots(self):
        for mode, before, low, high in [('cut', ['8.48', '8.51'], '0.03', '0.09'),
                                        ('form', ['9.29', '9.31'], '0.04', '0.04')]:
            data = example(mode)
            result = details(data)
            self.assertEqual(result['pilot'], before)
            self.assertEqual((result['lower_margin'], result['upper_margin']), (low, high))
            self.assertEqual(result['unverified'], ['minor', 'thread'])
            self.assertFalse(result['released'])
            out = final(data)['outgoing']['h']
            self.assertEqual(out['diameter'], before)
            self.assertEqual(out['thread']['minor_diameter'], ['8.4', '8.65'])
            self.assertEqual(out['thread']['mode'], mode)
            self.assertNotIn('inspection', out['thread'])
            other = 'form' if mode == 'cut' else 'cut'
            tap(data)['tap_diameters'] = limits(other)
            self.assertHeld(data, '攻前底孔')

    def test_closed_limits_check_both_ends_without_rounding(self):
        for mode in ('cut', 'form'):
            lower, upper = limits(mode)['pilot_limits']
            data = example(mode)
            pilot = data['operations'][0]['steps'][0]
            pilot['diameter'] = [lower, upper]
            result = details(data)
            self.assertEqual([result[k] for k in ('lower_margin', 'upper_margin')], ['0', '0'])
            for values in ([lower-.001, upper], [lower, upper+.001]):
                pilot['diameter'] = values
                self.assertHeld(data, '未完全落入')

    def test_finished_diameter_cannot_be_read_from_the_old_pilot(self):
        data = example('form', report=True)
        op2 = data['operations'][1]
        op2['chains'] = dict(m=chain('outgoing', 'diameter'))
        self.assertHeld(data, '攻后')
        op2['chains'] = dict(m=chain('outgoing', 'thread_minor_diameter'),
                             p=chain('incoming', 'diameter'))
        checks = final(data)['chains']
        self.assertEqual(checks['p']['bound_ranges']['d'], ['9.29', '9.31'])
        self.assertEqual(checks['m']['bound_ranges']['d'], ['8.4', '8.65'])
        del tap(data)['tap_diameters']
        self.assertHeld(data, 'thread_minor_diameter')
        op2['chains'] = dict(m=chain('outgoing', 'diameter'))
        self.assertHeld(data, '攻后')
        del op2['chains']
        self.assertEqual(final(data)['outgoing']['h']['thread'], dict(end='through', size='M10×1.5'))

    def test_incoming_thread_is_still_threaded_on_later_operations(self):
        data = example()
        data['operations'].append(op('next', drill('g', [60, 0]), chains=dict(m=chain('incoming', 'diameter'))))
        self.assertHeld(data, '攻后', 'next')
        data['operations'][-1]['chains']['m'] = chain('incoming', 'thread_minor_diameter')
        self.assertEqual(final(data)['chains']['m']['bound_ranges']['d'], ['8.4', '8.65'])

    def test_thread_and_crest_records_are_independent(self):
        for mode in ('form', 'cut'):
            data = example(mode, True)
            record = tap(data)['tap_diameters']['inspection']
            self.assertEqual(details(data)['unverified'], [])
            for which in ('minor', 'thread'):
                previous = record.pop(which)
                self.assertEqual(details(data)['unverified'], [which])
                record[which] = previous
            del record['thread']
            del record['minor']
            self.assertHeld(data, '缺少')

    def test_go_and_no_go_are_inspector_decisions_not_entry_lengths(self):
        data = example(report=True)
        record = tap(data)['tap_diameters']['inspection']
        record['minor'] = dict(record['thread'], instrument='plain gauge')
        proof = details(data)
        self.assertEqual(proof['unverified'], [])
        self.assertNotIn('range', proof['inspection']['minor'])
        for kind in ('thread', 'minor'):
            for field in ('go_conforms', 'no_go_conforms'):
                for value in (False, 1, 'true', None):
                    record[kind][field] = value
                    self.assertHeld(data, '符合')
                record[kind][field] = True
        record['thread'] = dict(instrument='pins', range=[8.5, 8.55])
        self.assertHeld(data)

    def test_limits_and_readings_stay_separate(self):
        for mode in ('form', 'cut'):
            data = example(mode, True)
            record = tap(data)['tap_diameters']['inspection']
            record['minor']['range'] = [8.5, 8.65]
            self.assertEqual(details(data)['inspection']['minor']['range'], ['8.5', '8.65'])
            for values in ([8.399, 8.45], [8.55, 8.651], [8.5, 8.4], [0, 0]):
                record['minor']['range'] = values
                self.assertHeld(data)
        data = example('cut', True)
        tap(data)['tap_diameters']['inspection']['minor']['range'] = [8.41, 8.44]
        self.assertHeld(data, '切削底孔')
        data = example('form', True)
        tap(data)['tap_diameters']['minor_limits'] = [8.4, 9.4]
        tap(data)['tap_diameters']['inspection']['minor']['range'] = [9.32, 9.34]
        self.assertHeld(data, '牙顶')

    def test_no_mixed_jobs_pitches_or_classes(self):
        for key, value in [('feature', 'another'), ('thread_size', 'M10×1'), ('thread_class', '7H'),
                           ('basis', '')]:
            data = example('cut', True)
            tap(data)['tap_diameters']['inspection'][key] = value
            self.assertHeld(data)
        for key, value in [('thread_size', 'M10'), ('thread_class', ''), ('mode', 'guess'),
                           ('tool', ''), ('basis', ''), ('material', ''), ('minor_basis', None),
                           ('pilot_limits', [0, 8.65]), ('minor_limits', [8, 10])]:
            data = example('cut')
            tap(data)['tap_diameters'][key] = value
            self.assertHeld(data)
        for key in limits():
            data = example()
            del tap(data)['tap_diameters'][key]
            self.assertHeld(data)
        data = example()
        tap(data)['size'] = tap(data)['tap_diameters']['thread_size'] = 'M10×0'
        self.assertHeld(data, '螺距')

    def test_incompatible_criteria_need_review_even_with_a_wide_tool_range(self):
        for mode in ('form', 'cut'):
            data = example(mode)
            spec = tap(data)['tap_diameters']
            spec['pilot_limits'] = [8.2, 9.4]
            data['operations'][0]['steps'][0]['diameter'] = [8.37, 8.67]
            self.assertHeld(data, '小径')

    def test_check_uses_the_last_cut_before_tapping(self):
        data = example()
        data['operations'][0]['steps'][0]['diameter'] = [8, 8.1]
        data['operations'][1]['steps'].insert(0, dict(method='bore', feature='h', entry='top',
                                                    max_offset=0, diameter=[8.5, 8.52]))
        self.assertEqual(details(data)['pilot'], ['8.5', '8.52'])
        data['operations'][1]['steps'][0]['tap_diameters'] = limits()
        self.assertHeld(data, '攻丝工步')

    def test_axial_travel_and_diameter_must_match_the_same_cutting_tool(self):
        data = plan(blind=True)
        step = tap(data)
        step['tap_diameters'] = dict(limits(), tool='T7', thread_size=step['size'],
                                      minor_limits=[9.65, 9.9], pilot_limits=[9.7, 9.8])
        proof = final(data)['changes'][0]
        self.assertEqual(proof['tap_diameters']['tool'], proof['tap_travel']['tool'])
        for change in (dict(tool='T8'), dict(mode='form')):
            trial = deepcopy(data)
            tap(trial)['tap_diameters'].update(change)
            self.assertHeld(trial, '同一支切削', 'thread')

    def test_metric_workpiece_class_is_not_an_external_thread_or_a_tool_limit(self):
        for size, tolerance in [('M10x1.5', '6g'), ('M10', '5g6g'), ('M10×1.5-6H', '7H'),
                                ('M10×1.5-6g', '6H'), ('M10×1.5', 'D7'), ('M10-6H/6g', '6H')]:
            data = example()
            tap(data)['size'] = size
            tap(data)['tap_diameters'].update(thread_size=size, thread_class=tolerance)
            self.assertHeld(data)
        for size, tolerance in [('M10X1.5', '6H'), ('M10', '6H'), ('M10-6H-S-LH', '6H'),
                                ('M10×1.5-5H6H', '5H6H')]:
            data = example()
            tap(data)['size'] = size
            tap(data)['tap_diameters'].update(thread_size=size, thread_class=tolerance)
            self.assertEqual(details(data)['thread_class'], tolerance)

    def test_unknown_thread_series_never_selects_a_drill_from_the_name(self):
        data = example()
        tap(data)['size'] = '3/8-24 UNF'
        tap(data)['tap_diameters'].update(thread_size='3/8-24 UNF', thread_class='2B')
        self.assertEqual(details(data)['pilot_limits'], ['8.45', '8.6'])
        del tap(data)['tap_diameters']['pilot_limits']
        self.assertHeld(data, 'pilot_limits')
