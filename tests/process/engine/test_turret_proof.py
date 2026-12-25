"""原生工程图跨目录核对。使用 COM 替身，没有连接 SW、打开旧图或读取项目模型。"""
from copy import deepcopy
from math import pi
import json
from types import SimpleNamespace as Obj
import unittest

import test_turret_verify as demo
from turret_proof import ProofError, VerifyError, compare, take, deviation_issues


class FreeformFace:
    GetArea = .0000063
    GetBox = (0., 0., 0., .007, .007, .001)
    GetUVBounds = (0., 1., 0., 1.)
    FaceInSurfaceSense = True
    bias = 0.
    contour = .001

    def GetSurface(self):
        return Obj(Identity=4006, Evaluate=self.evaluate)

    def evaluate(self, u, v, du, dv):
        return (.007*u, .007*v, .001*u*v + self.bias, 0., 0., 1.)

    def GetEdges(self):
        return (Obj(GetCurve=Obj(Identity=3005, CircleParams=None,
                                 Evaluate2=lambda u, n: (.007*u, self.contour*u*(1-u), 0.)),
                    GetCurveParams3=Obj(StartPoint=(0., 0., 0.), EndPoint=(.007, 0., 0.),
                                        UMinValue=0., UMaxValue=1.)),)


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.f = f = demo.VerifyTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.doc.GetCurrentSheet.GetTemplateName = 'frame-A0.slddrt'
        f.view.Type = 6
        f.view.GetSectionLineInfo2 = (1., 0., 1., 0., .05, .20, 0., .45, .2, 0.)
        self.font = Obj(TypeFaceName='标注字体', CharHeight=.0035, WidthFactor=1., Bold=False, Italic=False)
        f.note.GetTextFormat = lambda i: self.font
        f.note.GetSpecificAnnotation.PropertyLinkedText = '$PRPSHEET:"材料"'
        self.bs = FreeformFace()
        self.cut = Obj(GetCurveParams2=(.025, .08, .02, .123, .08, .02, .0, .098),
                       GetCurve=Obj(Identity=3001), GetTwoAdjacentFaces2=(self.bs, f.face))
        self.point = Obj(X=.042, Y=.02, Z=.072)
        self.section = self.view('A-A', 2, f.view, [
            demo.Annotation(4, 'RD1', [self.cut, self.point], ['40'], demo.Dimension(False))])
        self.silhouette = Obj(GetStartPoint=Obj(ArrayData=(.02, .04, 0.)),
                              GetEndPoint=Obj(ArrayData=(.02, .1, 0.)),
                              GetCurve=Obj(Identity=3001), GetFace=f.face)
        self.detail = self.view('局部 C', 3, self.section, [
            demo.Annotation(4, 'RD1', [self.silhouette, f.edge], ['40'], demo.Dimension(False))])
        self.silhouette.GetView = self.detail
        self.circle = Obj(GetName='局部范围', GetDetailView=self.detail, GetLabel='C',
                          GetStyle=2, GetDisplay=0, GetLeaderInfo=(.1, .2, 0., .09, .04, 0.))
        self.section.GetDetailCircles = [self.circle]
        for ann in (f.other, self.section.GetAnnotations[0], self.detail.GetAnnotations[0]):
            ann.GetSpecificAnnotation.tol.Type = 0
        f.view.GetNextView = self.section
        self.section.GetNextView = self.detail
        self.ref = json.loads(json.dumps(self.read(), ensure_ascii=False))

    def view(self, name, kind, parent, annotations):
        return demo.View(GetName2=name, Type=kind, GetBaseView=parent,
                         ReferencedDocument=self.f.view.ReferencedDocument,
                         ReferencedConfiguration='默认', GetAnnotations=annotations,
                         ModelToViewTransform=deepcopy(self.f.view.ModelToViewTransform),
                         GetSketch=Obj(GetSketchSegments=()), GetNextView=None)

    def read(self):
        return take(self.f.doc, self.f.path, demo.call)

    def test_multilevel_relocated_and_order_independent(self):
        f = self.f
        path = f.path.parent / '异目录' / f.path.name
        path.parent.mkdir()
        path.write_bytes(f.path.read_bytes())
        f.path = path
        f.view.ReferencedDocument.GetPathName = str(path)
        f.view.GetAnnotations.reverse()
        f.view.GetNextView, self.detail.GetNextView, self.section.GetNextView = self.detail, self.section, None
        f.dim.Type2 = 2
        self.assertEqual(compare(self.ref, self.read()), 8)
        self.assertEqual(self.ref['views']['局部 C']['parent'], 'A-A')
        self.assertEqual(self.ref['views']['A-A']['parent'], '主视')
        path.write_bytes(b'other part')
        with self.assertRaisesRegex(VerifyError, 'model'):
            compare(self.ref, self.read())

    def test_section_profile_geometry_leader_and_title_are_not_ignored(self):
        f = self.f
        for obj, key, value, needle in (
                (self.bs, 'bias', .000004, 'A-A/RD1/targets'),
                (self.bs, 'contour', .0011, 'A-A/RD1/targets'),
                (self.point, 'Z', .071, 'A-A/RD1/targets'),
                (self.circle, 'GetLeaderInfo', (.1, .2, 0., .08, .04, 0.), 'details'),
                (f.view, 'GetSectionLineInfo2', (1., 0., 2.), 'section_lines'),
                (f.note.GetSpecificAnnotation, 'PropertyLinkedText', '材料', '图签'),
                (self.font, 'WidthFactor', .88, '图签'),
                (self.silhouette.GetEndPoint, 'ArrayData', (.02, .1, .001), '局部 C/RD1/targets'),
                (f.sf, 'GetLeaderStyle', 4, 'style'),
                (f.sf, 'tip', [.1, .2, .4, .04, .08, 0.], 'leaders'),
                (f.dim.tol, 'GetMaxValue', .00002, 'tolerance'),
                (f.gt.display, 'text', ['位置度', '0.02', 'A'], '位置度'),
                (f.doc.GetCurrentSheet, 'GetTemplateName', 'different.slddrt', 'template')):
            with self.subTest(key=key):
                old = getattr(obj, key)
                try:
                    setattr(obj, key, value)
                    with self.assertRaisesRegex(VerifyError, needle):
                        compare(self.ref, self.read())
                finally:
                    setattr(obj, key, old)

    def test_anonymous_geometry_has_actionable_error_for_each_failed_binding(self):
        self.f.ann.GetAttachedEntities3[1] = Obj(GetTypeName2='不可判定的实体')
        self.f.ann.GetAttachedEntityTypes = (1, 99)
        self.detail.GetAnnotations[0].GetAttachedEntities3[1] = None
        with self.assertRaises(ProofError) as raised:
            self.read()
        reasons = raised.exception.reasons
        self.assertEqual(len(reasons), 2)
        self.assertIn('主视/RD1', reasons[0])
        self.assertIn('不可判定的实体', reasons[0])
        self.assertIn('GetAttachedEntityTypes=(1, 99)', reasons[0])
        self.assertIn('局部 C/RD1', reasons[1])
        self.assertIn('NULL', reasons[1])

    def test_unsupported_freeform_without_actual_shape_fails(self):
        self.bs.GetUVBounds = None
        with self.assertRaisesRegex(ProofError, '4006.*GetUVBounds'):
            self.read()

    def test_wrong_parent_wrong_view_hidden_or_missing_native_reference(self):
        f = self.f
        for obj, key, value, needle in (
                (self.section, 'GetBaseView', self.detail, '循环引用'),
                (self.section, 'GetBaseView', None, '母视图'),
                (self.silhouette, 'GetView', self.section, '轮廓边'),
                (f.native, 'GetAnnotation', deepcopy(f.callout), '异视图'),
                (f.ann, 'IsDangling', True, '悬空'),
                (f.dim, 'GetOverride', True, '覆盖值'),
                (f.native, 'GetHoleCalloutVariables', [], '孔向导'),
                (f.doc, 'GetSheetNames', ('图纸1', '另页'), '单页')):
            with self.subTest(key=key):
                old = getattr(obj, key)
                try:
                    setattr(obj, key, value)
                    with self.assertRaisesRegex(VerifyError, needle):
                        self.read()
                finally:
                    setattr(obj, key, old)

    def test_arc_conditions_must_stay_with_the_same_entity(self):
        self.f.dim.dm.GetArcEndCondition = lambda i: i
        before = self.read()
        self.f.ann.GetAttachedEntities3.reverse()
        with self.assertRaisesRegex(VerifyError, 'arc'):
            compare(before, self.read())
        self.f.dim.dm.GetArcEndCondition = lambda i: 3-i
        self.assertEqual(compare(before, self.read()), 8)

    def test_multiple_hundred_dimensions_reuse_only_this_views_objects(self):
        f = self.f
        for i in range(400):
            f.view.GetAnnotations.append(demo.Annotation(4, f'径向{i}', [f.hole],
                                                       ['3-M8'], demo.Dimension(True)))
        old = f.hole.reads
        before, after = self.read(), self.read()
        self.assertEqual(compare(before, after), 408)
        self.assertEqual(f.hole.reads - old, 2)
        after['records'].pop()
        with self.assertRaisesRegex(ProofError, '一一对应'):
            compare(before, after)

    def test_unverified_document_or_truncated_receipt_never_passes(self):
        for edit in ({'version': 1}, {'auxiliary': []}, {'records': []}, {'views': {}}):
            with self.subTest(field=next(iter(edit))):
                with self.assertRaises(VerifyError):
                    compare(self.ref, dict(self.ref, **edit))
        self.f.doc.GetFirstView.GetNextView = None
        with self.assertRaisesRegex(VerifyError, '未找到'):
            self.read()

    def test_rebuild_status_missing_title_and_circular_dimension_are_rejected(self):
        self.f.doc.Extension = Obj(NeedsRebuild2=1)
        with self.assertRaisesRegex(VerifyError, '需重建'):
            self.read()
        self.f.doc.Extension.NeedsRebuild2 = 0
        self.f.note.GetSpecificAnnotation.GetText = '#REF!'
        with self.assertRaisesRegex(VerifyError, '属性链接'):
            self.read()
        self.f.note.GetSpecificAnnotation.GetText = '技术要求'
        self.f.callout.GetAttachedEntities3 = [self.f.native]
        with self.assertRaisesRegex(VerifyError, '循环引用'):
            self.read()

    def test_more_than_one_placement_cannot_mask_a_changed_dimension_font(self):
        self.f.ann.GetTextFormatCount = 1
        font = deepcopy(self.font)
        self.f.ann.GetTextFormat = lambda index: font
        before = self.read()
        font.TypeFaceName = '另一种字体'
        with self.assertRaisesRegex(VerifyError, 'RD1/font'):
            compare(before, self.read())

    def test_empty_section_placeholders_need_explicit_zero_count(self):
        section = self.view('G-G', 2, self.f.view, [])
        self.detail.GetNextView = section
        section.GetDetailCircles = [None]
        with self.assertRaisesRegex(VerifyError, '反向索引'):
            self.read()
        section.GetDetailCircleCount2 = 0
        proof = self.read()['views']['G-G']
        self.assertEqual(proof['empty_detail_slots'], 1)
        self.assertEqual(proof['details'], [])
        section.GetDetailCircleCount2 = 1
        with self.assertRaisesRegex(VerifyError, '计数'):
            self.read()

    def test_null_detail_can_only_use_a_matching_native_reverse_link(self):
        self.circle.GetDetailView = None
        self.circle.GetView = self.section
        self.section.GetDetailCircleCount2 = 1
        with self.assertRaisesRegex(VerifyError, '反向索引'):
            self.read()
        self.detail.GetDetail = self.circle
        read = self.read()
        detail = read['views'][self.section.GetName2]['details'][0]
        self.assertEqual(detail['child'], self.detail.GetName2)
        self.assertEqual(detail['evidence'], 'verified_reverse_link')
        self.detail.GetDetail = Obj(GetName='另一个圆', GetLabel='C', GetView=self.section)
        with self.assertRaisesRegex(VerifyError, '反向索引'):
            self.read()

    def test_foreign_circle_requires_a_verified_actual_owner(self):
        self.circle.GetView = self.section
        other = self.view('另一个剖面', 2, self.f.view, [])
        other.GetDetailCircles = [Obj(GetName=self.circle.GetName, GetLabel='C', GetView=self.section)]
        self.detail.GetNextView = other
        saved = self.read()['views'][other.GetName2]['details'][0]
        self.assertEqual(saved['evidence'], 'verified_other_owner')
        other.GetDetailCircles[0].GetLabel = 'Z'
        with self.assertRaisesRegex(VerifyError, '实际所有者'):
            self.read()

    def test_deleted_group_slots_not_dangling_only_when_natively_confirmed(self):
        mark = self.f.center
        other = deepcopy(self.f.hole)
        other.GetCurve.CircleParams = (.06, .02, .08, 0., 0., 1., .004)
        mark.GetAttachedEntities3 = [self.f.hole, None, other]
        mark.GetAttachedEntityCount3 = 3
        mark.GetAttachedEntityTypes = (1, 0, 1)
        with self.assertRaisesRegex(ProofError, '原生组'):
            self.read()
        actual = Obj(IsGrouped=True, GroupCount=3, HasDetachCenterMark=False,
                     Style=3,RotationAngle=0.,Size=.003,Gap=.001,ConnectionLines=1,
                     CenterLineFont=True,ShowLines=False,
                     IsDetached=lambda i: False, IsDeleted=lambda i: i == 1,
                     GetPosition=lambda i: (.04+i*.01, .08, .08))
        mark.GetSpecificAnnotation = actual
        saved = self.read()
        entry = next(row for row in saved['auxiliary'] if row['kind'] == 13)
        self.assertEqual(len(entry['targets']), 2)
        self.assertEqual(entry['center_set']['deleted'], [1])
        self.assertEqual(compare(saved, self.read()), 8)
        for field, value in [('IsDetached', lambda i: i == 0), ('IsDeleted', lambda i: i == 2),
                             ('HasDetachCenterMark', True), ('GroupCount', 2)]:
            with self.subTest(field=field):
                old = getattr(actual, field)
                try:
                    setattr(actual, field, value)
                    with self.assertRaises(ProofError):
                        self.read()
                finally:
                    setattr(actual, field, old)
        mark.GetAttachedEntityTypes = (1, 1, 0)
        with self.assertRaisesRegex(ProofError, '空附着类型'):
            self.read()

    def test_actual_tolerance_height_checks_sign_numeric_and_font_follow(self):
        row = dict(view='剖面', name='RD', kind=4,
                   dimension=dict(tolerance=dict(type=8, follow=True)),
                   text=[['<MOD-DIAM>', 3.5], ['52 ', 3.5], ['K6', 2.45], [' ', 1.],
                         ['+', 3.5], ['-', 3.5], ['0.004', 3.5], ['0.015', 3.5]])
        self.assertEqual(deviation_issues([row]), [])
        for i in (4, 5, 6, 7):
            row['text'][i][1] = 2.45
            self.assertTrue(deviation_issues([row]))
            row['text'][i][1] = 3.5
        row['dimension']['tolerance'].update(type=4)
        for displayed in ([['R8', 3.5], ['±0.01', 3.5]], [['90°±0.1°', 3.5]]):
            row['text'] = displayed
            self.assertEqual(deviation_issues([row]), [])
        row['dimension']['tolerance']['follow'] = False
        self.assertTrue(deviation_issues([row]))
        self.f.ann.display.GetTextHeightAtIndex = lambda i: 2.45 if i > 0 else 3.5
        with self.assertRaisesRegex(ProofError, '主尺寸字高'):
            self.read()

    def test_raw_format_and_chamfer_secondary_measurement(self):
        legacy = dict(t=4, n='D1', view='主视', tol=4,
                      text=[['25', 10, 20, 0, 3.5, 0], ['±0.05', 16, 20, 0, 2.45, 0]])
        self.assertIn('主视/D1', deviation_issues([legacy])[0])
        legacy['text'][1][4] = 3.5
        self.assertEqual(deviation_issues([legacy]), [])
        chamfer = self.f.other.GetSpecificAnnotation
        chamfer.Type2 = 10
        chamfer.dm.SystemValue = pi/4
        secondary = Obj(SystemValue=.005, Tolerance=Obj(Type=0))
        chamfer.GetDimension2 = lambda index: secondary if index else chamfer.dm
        before = self.read()
        secondary.SystemValue = .007
        with self.assertRaisesRegex(ProofError, 'secondary/value'):
            compare(before, self.read())


if __name__ == '__main__':
    unittest.main()
