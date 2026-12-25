"""Synthetic finished sources. No fabrication approval, even with consistent inputs."""
from copy import deepcopy
from math import pi
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase

from process_source import _checked_mass, _drawing, _mark, geometry, overview, summarize
from .test_process_blank import part


def specimen():
    p = part(2)
    for i, face in enumerate(p['faces']):
        face['j'] = i
    return NS(**p)


VOLUME = 2*(20*12+14*pi)


def call(m):
    return m() if callable(m) else m


def dimension(typ=2, override=False, hole=False, dangling=False, value=.002):
    di = NS(Type2=typ, GetOverride=override, ShowParenthesis=False, IsHoleCallout=hole,
            GetDimension2=lambda i: NS(SystemValue=value, Tolerance=NS(Type=0)) if not i else None)
    data = NS(GetTextCount=2, GetTextAtIndex=lambda i: ['2.35', '留磨量'][i])
    return NS(GetName='D7', GetType=4, GetSpecificAnnotation=di, IsDangling=dangling, GetDisplayData=data)


class RoughSourceTests(TestCase):
    def test_volume_and_both_sketch_free_profiles(self):
        obj = specimen()
        copy = deepcopy(obj)
        ref = geometry(obj, obj.strip_contours, VOLUME, .004, 'mock')
        self.assertEqual(obj, copy)
        section, = ref['prismatic_sections']
        self.assertEqual(section['thickness_mm'], 2)
        self.assertAlmostEqual(section['net_area_mm2'], VOLUME/2, places=5)
        self.assertEqual(section['round_openings'][0]['center'], {'X': 18, 'Y': 6})
        self.assertEqual(len(section['round_openings']), 1)
        self.assertEqual(len(ref['cylindrical_axes']), 2)
        self.assertEqual(ref['cylindrical_axes'][1]['walls'][0]['side'], 'outer')
        self.assertFalse(ref['cylindrical_axes'][1]['walls'][0]['complete'])
        self.assertNotIn('rough_diameter', ref)
        self.assertEqual(ref['model_mass_kg'], .004)
        self.assertEqual(summarize(ref, None)['flags'], [dict(reason='model_only')])

    def test_volume_and_outer_loop_mismatch_stop_confident_thickness(self):
        obj = specimen()
        with self.assertRaisesRegex(ValueError, '体积'):
            geometry(obj, obj.strip_contours, VOLUME+2.)
        obj.strip_contours['-Z'].pop()
        with self.assertRaisesRegex(ValueError, '轮廓'):
            geometry(obj, obj.strip_contours, VOLUME)

    def test_equal_diameters_at_separate_axes_and_different_axial_stages(self):
        obj = specimen()
        w = deepcopy(obj.faces[4])
        w.update(j=20, code=[4002, 8*pi, [16, 4, 3, 20, 8, 5]])
        p = deepcopy(w)
        p['j'] = 21
        p['props'][0] += 6
        p['code'][2][0] += 6
        p['code'][2][3] += 6
        obj.faces.extend([p, w])
        r = geometry(obj, {}, VOLUME)
        self.assertEqual(len(r['cylindrical_axes']), 3)
        axis = r['cylindrical_axes'][0]
        self.assertEqual([a['span'] for a in axis['walls']], [[0, 2], [3, 5]])
        self.assertFalse(r['prismatic_sections'])
        obj.faces.reverse()
        self.assertEqual(geometry(obj, {}, VOLUME)['cylindrical_axes'], r['cylindrical_axes'])

    def test_override_exposed_and_model_value_not_silently_replaced(self):
        mark = _mark(dimension(override=True), 'Sheet 1', 'left', call)
        self.assertEqual(mark['display'], ['2.35', '留磨量'])
        self.assertEqual(mark['model_mm'], 2.)
        self.assertEqual(mark['primary_si'], .002)
        result = summarize(dict(material='sample', model_mass_kg=.01), dict(marks=[mark]))
        self.assertEqual(result['flags'], [dict(reason='override', mark_index=0)])
        self.assertFalse(result['released'] or result['approved'])

    def test_never_guess_a_hole_depth_angle_or_chamfer_length(self):
        for ann in [dimension(hole=True), dimension(3), dimension(10)]:
            value = _mark(ann, 'p1', 'a', call)
            self.assertNotIn('model_mm', value)
        self.assertTrue(value['unmeasured'])

    def test_missing_information_stays_visible_even_if_drawing_is_present(self):
        ann = dimension(dangling=True)
        ann.GetDisplayData = None
        ann.GetSpecificAnnotation.GetDimension2 = lambda i: None
        row = _mark(ann, 's', 'v', call)
        r = summarize({}, dict(marks=[row]))
        self.assertEqual({x['reason'] for x in r['flags']},
                         {'material_unknown', 'mass_unknown', 'unmeasured', 'empty_display', 'dangling'})
        self.assertEqual(r['status'], 'review_only')

    def test_note_never_counts_as_a_measured_size(self):
        ann = NS(GetType=6, GetName='note', IsDangling=False,
                 GetSpecificAnnotation=NS(GetText='两件同磨'))
        r = _mark(ann, 's', None, call)
        self.assertEqual(r['note'], '两件同磨')
        self.assertNotIn('primary_si', r)

    def test_mass_read_order_units_default_density_and_cross_check(self):
        calls = []

        class Props:
            @property
            def Mass(self):
                calls.append('mass')
                return .0156

            @property
            def Volume(self):
                calls.append('volume')
                return .000002

            Density = 7800.
            UseSystemUnits = True

        props = Props()
        status = NS(value=0)
        values = [0., 0., 0., .000002000001, .0004, .0156000078]

        def check(mode, code, selection):
            self.assertEqual((mode, code, selection), (2, status, False))
            return values

        ext = NS(CreateMassProperty=props, GetMassProperties2=check)
        api = NS(v=lambda: status)
        self.assertEqual(_checked_mass(api, ext, .000002), (.0156, 'checked'))
        self.assertEqual(calls, ['mass', 'volume'])
        props.UseSystemUnits = False
        self.assertEqual(_checked_mass(api, ext, .000002), (None, 'units'))
        props.UseSystemUnits = True
        status.value = 2
        self.assertEqual(_checked_mass(api, ext, .000002), (None, 'calculation'))
        status.value = 0
        props.Density = 1.
        self.assertEqual(_checked_mass(api, ext, .000002), (None, 'unit_density'))
        props.Density = 7800.
        self.assertEqual(_checked_mass(api, ext, .000003), (None, 'inconsistent'))
        values[5] = .025
        self.assertEqual(_checked_mass(api, ext, .000002), (None, 'inconsistent'))
        values[5] = float('nan')
        self.assertEqual(_checked_mass(api, ext, .000002), (None, 'invalid'))
        self.assertEqual(_checked_mass(api, NS(), .000002), (None, 'unavailable'))

    def test_overview_keeps_sources_but_not_title_block(self):
        obj = specimen()
        model = geometry(obj, obj.strip_contours, VOLUME)
        ref = dict(kind=6, sheet='A', view=None, name='n')
        marks = [dict(ref, note='校对人'), dict(ref, note='技 术 条 件\n毛坯时效'),
                 _mark(dimension(override=True), 'B', 'left', call)]
        report = summarize(model, dict(marks=marks))
        saved = deepcopy(report)
        r = overview(report)
        self.assertEqual([m['mark_index'] for m in r['requirements']], [1, 2])
        self.assertNotIn('校对人', str(r))
        self.assertEqual(r['model']['sections'][0]['thickness_mm'], 2)
        self.assertEqual(r['overrides'][0]['view'], 'left')
        self.assertEqual(r['overrides'][0]['model_mm'], 2)
        self.assertFalse(r['approved'] or r['released'])
        self.assertEqual(report, saved)
        self.assertFalse(overview(summarize(model, None))['requirements'])

    def _source_hints(self, marks):
        obj = specimen()
        model = geometry(obj, obj.strip_contours, VOLUME)
        report = summarize(model, dict(marks=marks))
        saved = deepcopy(report)
        result = overview(report)
        self.assertEqual(report, saved)
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['approved'] or result['released'])
        return result

    def test_match_and_pilot_notes_keep_context_without_assigning_work(self):
        ref = dict(kind=6, sheet='2', view=None, name='N1')
        text = '销孔装配时配 钻、配\n铰。另一侧不许配钻。'
        marks = [dict(ref, note=text), dict(ref, name='N2', note='仅钻底孔，合箱后再镗')]
        a, b = self._source_hints(marks)['requirements']
        self.assertEqual(a, dict(mark_index=0, sheet='2', view=None, name='N1', text=text,
                                 route_terms=['装配时', '配钻', '配铰']))
        self.assertEqual(b['route_terms'], ['仅钻', '合箱后'])

    def test_fragmented_hole_callout_with_override(self):
        mark = _mark(dimension(hole=True, override=True, dangling=True), '3', 'end', call)
        mark['display'] = ['2×', '销孔', '预', '钻', '留', '铰']
        result = self._source_hints([mark])
        hint, = result['requirements']
        self.assertEqual(hint['text'], ' '.join(mark['display']))
        self.assertEqual(hint['route_terms'], ['预钻', '留铰'])
        self.assertEqual(hint['view'], 'end')
        self.assertEqual(result['overrides'][0]['mark_index'], hint['mark_index'])
        self.assertEqual([f['reason'] for f in result['flags'] if 'mark_index' in f],
                         ['dangling', 'override'])

    def test_no_combination_across_notes_or_tool_names(self):
        marks = [dict(kind=6, sheet='1', view=None, name=str(i), note=note) for i, note in enumerate(
            ('装配作业指导书', '不同钻头', '装配铰链', '装配钻模板', '配', '铰', '装配图', '销孔',
             '装配时注意方向', '装配后运动平稳'))]
        self.assertFalse(self._source_hints(marks)['requirements'])

    def test_qualifiers_and_negations_are_reviewed_verbatim(self):
        for raw, expected in (('安装后与盖板一起加工', ['安装后', '一起加工']),
                              ('拆开后镗孔', ['拆开后']),
                              ('装配后进行配合加工', ['装配后', '配合加工']),
                              ('不配作。上面配磨', ['配作', '配磨']),
                              ('先留实料，暂不加工', ['留实料', '暂不加工']),
                              ('装入定位销后合镗两孔', ['定位销后', '合镗']),
                              ('不钻通，后序加工', ['不钻通', '后序加工']),
                              ('调质，精磨', None)):
            with self.subTest(text=raw):
                mark = dict(kind=6, sheet='1', view='v', name='A', note=raw)
                hint, = self._source_hints([mark])['requirements']
                self.assertEqual(hint['text'], raw)
                self.assertEqual(hint.get('route_terms'), expected)

    def test_check_all_views_and_restore_original_sheet_on_error(self):
        part = Path(__file__).resolve()
        configuration = NS(Name='actual')
        model = NS(GetPathName=str(part), ConfigurationManager=NS(ActiveConfiguration=configuration))
        v = NS(GetName2='side', GetNextView=None, ReferencedDocument=model,
               ReferencedConfiguration='actual', Type=4, ScaleDecimal=.5,
               GetAnnotations=[dimension()])
        frame = NS(GetNextView=v, GetAnnotations=[])
        state = NS(GetName='page2')
        changes = []

        def activate(page):
            state.GetName = page
            changes.append(page)
            return True

        doc = NS(GetCurrentSheet=state, GetSheetNames=['page1', 'page2'], ActivateSheet=activate,
                 Extension=NS(NeedsRebuild2=False), GetFirstView=frame)
        result = _drawing(doc, part, 'actual', call)
        self.assertEqual([v['sheet'] for v in result['marks']], ['page1', 'page2'])
        self.assertEqual(changes, ['page1', 'page2'])
        with self.assertRaisesRegex(ValueError, '三维'):
            _drawing(doc, part.parent, 'actual', call)
        self.assertEqual(state.GetName, 'page2')
        v.ReferencedConfiguration = 'another'
        with self.assertRaisesRegex(ValueError, '配置'):
            _drawing(doc, part, 'actual', call)
        self.assertEqual(state.GetName, 'page2')
        doc.Extension.NeedsRebuild2 = True
        with self.assertRaisesRegex(ValueError, '重建'):
            _drawing(doc, part, 'actual', call)
        self.assertEqual(state.GetName, 'page2')
