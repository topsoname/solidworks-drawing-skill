"""The back face, last full thread and tool tip are different stations."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from .test_process_route import TAP, drill, op, route


def plan(blind=False, through=False, **overrides):
    pilot = drill(end='blind', depth=[12, 12.5], point_angle=[118, 118]) if blind else drill()
    spec = dict(tool='T7', basis='axial measurements on T7', thread_size=TAP['size'],
                application='either', lead_in=[3.1, 3.3], projection=[.1, .2], min_gap=.7)
    if not blind:
        spec['clear_below'] = [6.9, 7.3]
    step = dict(TAP, tap_travel=spec)
    if through:
        step['end'] = 'through'
        del step['depth']
        spec.update(min_full_exit=1.5, application='through_only')
    spec.update(overrides)
    d = route(op('pilot', pilot), op('thread', step))
    d['planes'] = dict(top='+Z', base='-Z')
    return d


def checked(d):
    original = deepcopy(d)
    result = review(d)
    if d != original or result['status'] != 'review_only':
        raise AssertionError(result.get('reason'))
    return result['operations'][-1]['changes'][0]['tap_travel']


class TappingTests(TestCase):
    def test_effective_thread_does_not_include_lead_or_projection(self):
        d = plan(blind=True, tip_from_entry=[10.5, 11.2])
        result = checked(d)
        self.assertEqual(result['tip_to_full'], ['3.2', '3.5'])
        self.assertEqual(result['tip_window'], ['10.5', '11.2'])
        self.assertEqual(result['full_from_entry'], ['7', '8'])
        self.assertEqual(result['remaining'], ['0.8', '2'])
        self.assertNotIn('full_exit', result)
        first, second = review(d)['operations']
        self.assertNotIn('thread', first['outgoing']['h'])
        hole = second['outgoing']['h']
        self.assertEqual(hole['thread'], dict(size=TAP['size'], end='partial', depth=['7', '8']))
        self.assertNotIn('tap_travel', hole)
        self.assertEqual(hole['depth'], ['12', '12.5'])

    def test_blind_limit_stops_at_the_cylinder_not_the_cone(self):
        single = checked(plan(blind=True, min_gap=1.5))
        self.assertEqual(single['tip_window'], ['10.5', '10.5'])
        self.assertEqual(single['limit'], 'pilot_cylinder_end')
        self.assertEqual(single['status'], 'window_only')
        self.assertNotIn('tip_from_entry', single)
        self.assertEqual(review(plan(blind=True, min_gap='1.50000001'))['failed'], 'thread')

    def test_through_pilot_does_not_allow_a_through_only_tap_to_stop_inside(self):
        self.assertEqual(review(plan(application='through_only'))['status'], 'hold')
        result = checked(plan(application='partial_only', clear_below=[0, 0],
                              tip_from_entry=[11, 11.2]))
        self.assertEqual((result['pilot_end'], result['thread_end']), ('through', 'partial'))
        self.assertEqual(result['tip_beyond_back'], ['-20.2', '-19.8'])
        self.assertEqual(result['remaining'], ['19.8', '20.2'])
        self.assertNotIn('full_exit', result)

    def test_partial_profile_with_projecting_tip_uses_the_actual_backing(self):
        d = plan(tip_from_entry=[10.5, 11.2])
        d['stock']['top']['size'] = [9, 9.2]
        report = checked(d)
        self.assertEqual(report['tip_beyond_back'], ['1.3', '2.2'])
        self.assertEqual(report['full_from_entry'], ['7', '8'])
        self.assertEqual(report['remaining'], ['4.7', '6'])
        d['operations'][-1]['steps'][0]['tap_travel']['clear_below'] = [2.899, 3]
        self.assertEqual(review(d)['failed'], 'thread')

    def test_full_exit_uses_thick_part_and_backing_uses_thin_part(self):
        d = plan(through=True, tip_from_entry=[36.2, 37.2])
        found = checked(d)
        self.assertEqual(found['status'], 'input_checked')
        self.assertEqual(found['tip_window'], ['36.2', '37.2'])
        self.assertEqual(found['full_exit'], ['1.5', '3'])
        self.assertEqual(found['remaining'], ['0.7', '2.3'])
        self.assertFalse(found['released'])
        self.assertNotIn('depth', review(d)['operations'][-1]['outgoing']['h']['thread'])
        for stops in ([36.199999, 37], [36.2, 37.200001]):
            self.assertEqual(review(plan(through=True, tip_from_entry=stops))['failed'], 'thread')

    def test_hold_only_the_affected_step_without_guessing_tool_dimensions(self):
        for kwargs in [dict(thread_size='M10'), dict(basis=''), dict(tool=''),
                       dict(application='partial_only'), dict(application='generic'),
                       dict(lead_in=[0, 1]), dict(projection=[-1, 0]), dict(min_gap=0),
                       dict(min_full_exit=-1), dict(clear_below=[-1, 0]), dict(rpm=1)]:
            r = review(plan(through=True, **kwargs))
            self.assertEqual((r['failed'], len(r['operations'])), ('thread', 1))
        for field in ('clear_below', 'min_full_exit', 'projection', 'lead_in', 'basis', 'thread_size'):
            d = plan(through=True)
            del d['operations'][-1]['steps'][0]['tap_travel'][field]
            self.assertEqual(review(d)['failed'], 'thread')
        for d in (plan(), plan(through=True)):
            del d['planes']
            self.assertEqual(review(d)['status'], 'hold')
        for d in (plan(blind=True, clear_below=[0, 0]), plan(min_full_exit=1)):
            self.assertEqual(review(d)['status'], 'hold')
        d = plan()
        d['operations'][0]['steps'][0]['tap_travel'] = {}
        self.assertEqual(review(d)['failed'], 'pilot')
