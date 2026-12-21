"""Texture transcription is separate from geometry, profilometry and CAD creation."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_coating import model, steps
from .test_process_compare import bore
from .test_process_milling import case, verify
from .test_process_stage import plan, plate, sleeve
from .test_process_turning import bar, blank, finish, profile


def requirement(**edits):
    data = dict(standard='GB/T 131-2006', removal='required',
                lower=['Ra', .2], upper=['Ramax', 1.25])
    data.update(edits)
    return dict(basis='工序示例 18 · 外观要求', requirement=data)


class TextureTests(TestCase):
    def test_read_both_limits_without_applying_one_rule_to_the_other(self):
        data = case()
        face = requirement()
        face['copy'] = dict(feature='face', indication=dict(face['requirement'], lower=['Ra', '0.20']))
        data['operations'][0]['surface_texture'] = dict(face=face)
        frozen = deepcopy(data)
        report = verify(data)
        self.assertEqual(report['status'], 'review_only', report.get('reason'))
        actual = report['surface_texture']['face']
        self.assertEqual(data, frozen)
        self.assertEqual(actual['model_geometry'], dict(end='+Z', coordinate=36))
        self.assertTrue(actual['copy_checked'])
        self.assertFalse(actual['annotation_verified'] or actual['roughness_measured'] or report['released'])
        self.assertEqual(actual['requirement']['lower']['rule'], '16_percent')
        self.assertEqual(actual['requirement']['upper']['rule'], 'maximum')
        self.assertEqual(actual['requirement']['upper']['limit_um'], '1.25')

    def test_an_equal_value_does_not_prove_the_side_rule_feature_or_symbol(self):
        data = case()
        record = requirement()
        original = record['requirement']
        data['operations'][0]['surface_texture'] = dict(face=record)
        for feature, shown in [('stop', original), ('face', dict(original, removal='unspecified')),
                               ('face', dict(original, upper=['Ra', 1.25])),
                               ('face', dict(original, lower=['Ramax', .2])),
                               ('face', dict(original, lower=['Ra', '0.200000000000000001'])),
                               ('face', {k: v for k, v in original.items() if k != 'lower'})]:
            with self.subTest(feature=feature, shown=shown):
                record['copy'] = dict(feature=feature, indication=shown)
                result = verify(data)
                self.assertEqual(result['status'], 'hold')
                self.assertIn('转录', result['reason'])

    def test_lower_only_through_bore_does_not_set_an_upper_limit(self):
        data = plan()
        record = requirement(lower=['Rz', 2.5])
        del record['requirement']['upper']
        data['operations'][0]['surface_texture'] = dict(h=record)
        result = stage(data, 'A', plate(), plate(bore(4.87)), same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        item = result['surface_texture']['h']
        self.assertNotIn('upper', item['requirement'])
        self.assertEqual(item['model_geometry']['diameter'], 9.74)
        self.assertFalse(item['copy_checked'])

    def test_distinct_shoulder_and_journal_survive_datum_changes(self):
        data = profile()
        data['operations'] = data['operations'][:2]
        data['operations'][0]['surface_texture'] = dict(j1=requirement(), C=requirement())
        data['operations'][1]['surface_texture'] = dict(C=requirement(upper=['Ra', .63]))
        report = sequence(data, [blank(), bar(), finish()], same_frame=True)
        self.assertEqual(report['status'], 'review_only', report.get('reason'))
        first, second = [op['surface_texture'] for op in report['operations']]
        self.assertEqual(first['j1']['model_geometry']['diameter'], 16)
        self.assertEqual(first['j1']['model_geometry']['span'], [37, 56])
        self.assertEqual(first['C']['model_geometry']['coordinate'], 37)
        self.assertEqual(second['C']['model_geometry']['coordinate'], 36.75)
        self.assertEqual(second['C']['method'], 'grind_face')
        self.assertNotIn('j1', second)

    def test_do_not_apply_previous_surface_to_new_coating_or_to_later_grind(self):
        data = steps()
        a, b = data['operations'][:2]
        a['surface_texture'] = dict(shaft=requirement(removal='prohibited'))
        b['surface_texture'] = dict(shaft=requirement(removal='required'))
        result = stage(data, a['id'], model(), model(65.1), same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(result['surface_texture']['shaft']['method'], 'coat')
        a['surface_texture']['shaft'] = requirement()
        self.assertIn('涂覆', review(data)['reason'])
        a['surface_texture']['shaft'] = requirement(removal='unspecified')
        b['surface_texture']['shaft'] = requirement(removal='prohibited')
        self.assertEqual(review(data)['failed'], b['id'])
        self.assertIn('禁止去料', review(data)['reason'])

    def test_no_inference_from_unrelated_features_or_ambiguous_wall(self):
        data = sleeve()
        data['operations'][1]['surface_texture'] = dict(h=requirement())
        self.assertIn('键槽', review(data)['reason'])
        data = profile()
        data['operations'][0]['surface_texture'] = dict(s=requirement())
        self.assertIn('本序', review(data)['reason'])
        data['operations'][0]['surface_texture'] = dict(j1=requirement(removal='prohibited'))
        self.assertIn('禁止去料', review(data)['reason'])

    def test_read_only_the_requested_edition_and_supported_parameters(self):
        data = case()
        for invalid in (dict(standard='GB/T 131-1993'), dict(standard='GB/T 48124.1-2026'),
                        dict(standard='ISO 21920-1:2021'), dict(removal='circle'), dict(upper=['Ra', True]),
                        dict(upper=['Rz', 1.25]), dict(upper=['Ra', .1]), dict(upper=['Ra', 'NaN']),
                        dict(upper=['Rz_max', 5]), dict(lower=[]), dict(all_around=True)):
            with self.subTest(invalid=invalid):
                data['operations'][0]['surface_texture'] = dict(face=requirement(**invalid))
                self.assertEqual(review(data)['status'], 'hold')
