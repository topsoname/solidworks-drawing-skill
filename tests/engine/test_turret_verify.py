"""离线检验挂接对象读回与异目录比较，模拟 runner.call 的 COM 返回方式。"""
from copy import deepcopy
import json
from math import tau
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest

from turret_verify import VerifyError, compare, snapshot


def call(x):
    return x() if type(x).__name__ == 'method' else x


class Face:
    GetArea = .01
    GetBox = (0., 0., .08, .10, .10, .08)
    Normal = (0., 0., 1.)
    reads = 0

    def GetSurface(self):
        self.reads += 1
        return Obj(Identity=4001)


class Edge:
    def __init__(self, face, hole=False):
        self.faces = [face]
        self.reads = 0
        self.GetCurve = Obj(Identity=3002, CircleParams=(.04, .08, .08, 0., 0., 1., .004)) \
            if hole else Obj(Identity=3001)
        self.GetCurveParams3 = Obj(StartPoint=(.044, .08, .08),
                                   EndPoint=(.044 if hole else .08, .08, .08),
                                   UMinValue=0., UMaxValue=tau if hole else .036)

    def GetTwoAdjacentFaces2(self):
        self.reads += 1
        return self.faces


class Display:
    def __init__(self, text):
        self.text = text
        self.GetTextCount = len(text)
        self.GetLineCount = 1
        self.height = .0035
        self.line = [0., 0., 0., 0., .03, .06, 0., .13, .06, 0.]

    def GetTextAtIndex(self, i):
        return self.text[i]

    def GetTextHeightAtIndex(self, i):
        return self.height

    def GetLineAtIndex3(self, i):
        return self.line


class Annotation:
    IsDangling = False
    GetPosition = (.11, .22, 0.)
    GetLeaderStyle = 1
    GetLeaderCount = 0

    def __init__(self, kind, name, targets, text, obj=None):
        self.GetType, self.GetName = kind, name
        self.GetAttachedEntities3 = targets
        self.GetAttachedEntityCount3 = len(targets)
        self.GetSpecificAnnotation = obj
        self.display = Display(text)
        self.tip = [.04, .08, 0.]

    def GetLeaderPointsAtIndex(self, i):
        return self.tip

    def GetDisplayData(self):
        return self.display


class Dimension:
    GetPrimaryPrecision2 = 2
    ShowParenthesis = False
    GetOverride = False
    ArrowSide = 1
    SolidLeader = True
    GetLowerText = ''
    GetLinkedText = ''

    def __init__(self, hole):
        self.IsHoleCallout = hole
        self.Type2 = 6 if hole else 11
        self.fields = {1: '3-M8', 5: '3-<hw-threaddesc>'} if hole else {}
        self.GetHoleCalloutVariables = [Obj(VariableName='hw-threaddesc', VariableType=41)]
        self.tol = Obj(Type=0 if hole else 2, GetMinValue=-.00002,
                       GetMaxValue=.00001, GetFontUseDimension=True)
        self.dm = Obj(SystemValue=.008 if hole else .04, Tolerance=self.tol,
                      GetArcEndCondition=lambda index: 0)

    def GetText(self, index):
        return self.fields.get(index, '')

    def GetDimension2(self, index):
        return self.dm


class View(Obj):
    @property
    def GetVisibleComponents(self):
        raise AssertionError('校核不能遍历全部可见组件')

    def GetVisibleEntities2(self, *args):
        raise AssertionError('校核不能遍历全部可见边')


class VerifyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / '测试件.SLDPRT'
        self.path.write_bytes(b'part1')
        self.face = Face()
        self.edge, self.hole = Edge(self.face), Edge(self.face, True)
        self.line = Obj(GetType=0, ConstructionGeometry=True,
                        GetStartPoint2=Obj(X=.01, Y=.02, Z=.03),
                        GetEndPoint2=Obj(X=.09, Y=.02, Z=.03))
        self.arc = Obj(GetType=1, ConstructionGeometry=True,
                       GetStartPoint2=Obj(X=.07, Y=.02, Z=.03),
                       GetEndPoint2=Obj(X=.07, Y=.02, Z=.03),
                       GetCenterPoint2=Obj(X=.05, Y=.02, Z=.03), GetRadius=.02)
        self.dim, self.native = Dimension(False), Dimension(True)
        self.ann = Annotation(4, 'RD1', [self.edge, self.line], ['40', '+0.01', '-0.02'], self.dim)
        self.callout = Annotation(4, 'RD2', [self.hole], ['3-M8'], self.native)
        self.native.GetAnnotation = self.callout
        self.gt = Annotation(5, '位置度', [self.native], ['<IGTOL-POSI>', '0.03', 'A'])
        self.sf = Annotation(7, '表面', [self.face], ['3.2'], Obj(GetSymbolType=1,
            GetDirectionOfLay=0,GetSymbolAllAround=False,GetSymbolSurfaceTexture=-1,
            Grinding=False,GOSTNotation=False,GetText=lambda i:'3.2' if i==5 else ''))
        self.sf.GetLeaderCount = 1
        self.datum = Annotation(2, '基准', [self.edge], ['A'])
        self.note = Annotation(6, '说明', [], [], Obj(GetText='技术要求', PropertyLinkedText='技术要求'))
        self.center = Annotation(13, '中心', [self.hole], [],
                  Obj(Style=2,IsGrouped=False,GroupCount=1,HasDetachCenterMark=False,
                      RotationAngle=0.,Size=.003,Gap=.001,ConnectionLines=0,
                      CenterLineFont=True,ShowLines=False,GetPosition=lambda i:(.04,.08,.08)))
        self.datum_point = Obj(GetPoint=(.04, .08, .08))
        self.other = Annotation(4, 'RD3', [self.arc, self.datum_point], ['40'], Dimension(False))
        self.view = View(GetName2='主视', Type=4, ReferencedDocument=Obj(GetPathName=str(self.path)),
                         ReferencedConfiguration='默认',
                         ModelToViewTransform=Obj(ArrayData=[1., 0., 0., 0., 1., 0., 0., 0., 1.,
                                                            .08, .12, .02, .5]),
                         GetSketch=Obj(GetSketchSegments=[self.line, self.arc]),
                         GetAnnotations=[self.ann, self.gt, self.datum, self.callout,
                                         self.sf, self.center, self.other], GetNextView=None)
        self.sheet = View(GetAnnotations=[self.note], GetNextView=self.view)
        self.doc = Obj(GetFirstView=self.sheet, GetCurrentSheet=Obj(
            GetName='图纸1', GetProperties2=(11., 12., 1., 2., 1., 1.189, .841, 1.)),
            GetSheetNames=('图纸1',))
        self.ref = json.loads(json.dumps(self.read(), ensure_ascii=False))

    def read(self):
        return snapshot(self.doc, self.path, call)

    def test_relocated_view_no_full_geometry_walk(self):
        path = self.path.parent / '异目录' / self.path.name
        path.parent.mkdir()
        path.write_bytes(self.path.read_bytes())
        self.path = path
        self.view.ReferencedDocument.GetPathName = str(path)
        self.view.GetAnnotations.reverse()
        self.view.GetSketch.GetSketchSegments.reverse()
        self.dim.Type2 = 2
        self.ann.GetAttachedEntities3.reverse()
        self.assertEqual(compare(self.ref, self.read()), 6)
        self.assertEqual(len(self.ref['auxiliary']), 2)
        path.write_bytes(b'part2')
        with self.assertRaisesRegex(VerifyError, '模型'):
            compare(self.ref, self.read())

    def test_wrong_depth_same_projected_center_and_adjacent_face(self):
        original = self.hole.GetCurve.CircleParams
        self.hole.GetCurve.CircleParams = (*original[:2], .075, *original[3:])
        with self.assertRaisesRegex(VerifyError, 'RD2.*targets'):
            compare(self.ref, self.read())
        self.hole.GetCurve.CircleParams = original
        self.face.GetArea += .0001
        with self.assertRaisesRegex(VerifyError, 'targets'):
            compare(self.ref, self.read())

    def test_shared_edges_read_once_per_view_and_again_after_rebuild(self):
        self.assertEqual((self.face.reads, self.edge.reads, self.hole.reads), (1, 1, 1))
        self.assertEqual(compare(self.ref, self.read()), 6)
        self.assertEqual((self.face.reads, self.edge.reads, self.hole.reads), (2, 2, 2))

    def test_native_type_value_tolerance_hole_expression_and_symbol_changes(self):
        for obj, key, changed, symptom in [
            (self.dim, 'Type2', 12, 'dimension'),
            (self.dim.dm, 'SystemValue', .04001, 'dimension'),
            (self.dim.tol, 'GetMinValue', -.00003, 'dimension'),
            (self.dim.tol, 'GetFontUseDimension', False, 'dimension'),
            (self.dim, 'ShowParenthesis', True, 'dimension'),
            (self.ann.display, 'height', .002, 'text'),
            (self.native, 'fields', {1: '3-M8', 5: '3-M8'}, 'dimension'),
            (self.native.GetHoleCalloutVariables[0], 'VariableType', 28, 'dimension'),
            (self.callout.display, 'text', ['5-M8'], 'text'),
            (self.gt.display, 'text', ['<IGTOL-POSI>', '0.04', 'A'], '位置度'),
            (self.sf.GetSpecificAnnotation, 'GetSymbolType', 2, 'symbol'),
            (self.sf.GetSpecificAnnotation, 'GetDirectionOfLay', 5, 'process'),
            (self.sf.GetSpecificAnnotation, 'GetSymbolAllAround', True, 'process'),
            (self.sf.GetSpecificAnnotation, 'GetText', lambda i:'milled' if i==2 else '', 'process'),
            (self.sf, 'tip', [.07, .08, 0.], 'tips'),
            (self.datum_point, 'GetPoint', (.05, .08, .08), 'RD3'),
            (self.arc, 'GetRadius', .022, '草图'),
            (self.line.GetEndPoint2, 'Z', .032, '草图'),
            (self.view, 'ReferencedConfiguration', '另一配置', '视图'),
            (self.note.GetSpecificAnnotation, 'GetText', '更改', '辅助标注'),
        ]:
            with self.subTest(key=key):
                old = getattr(obj, key)
                try:
                    setattr(obj, key, changed)
                    with self.assertRaisesRegex(VerifyError, symptom):
                        compare(self.ref, self.read())
                finally:
                    setattr(obj, key, old)

    def test_unsafe_or_missing_binding_fails_before_acceptance(self):
        for obj, key, value in [
            (self.ann, 'IsDangling', True),
            (self.ann, 'GetAttachedEntities3', [self.edge, None]),
            (self.ann, 'GetAttachedEntities3', [self.edge, object()]),
            (self.ann, 'GetAttachedEntityCount3', 1),
            (self.dim, 'GetOverride', True),
            (self.native, 'GetHoleCalloutVariables', []),
            (self.native, 'GetAnnotation', deepcopy(self.callout)),
            (self.view, 'ReferencedDocument', None),
            (self.view, 'GetAnnotations', [self.ann, self.ann]),
            (self.view, 'GetAnnotations', [self.gt]),
            (self.view, 'GetAnnotations', []),
            (self.doc, 'GetSheetNames', ['图纸1', '图纸2']),
            (self.dim.dm, 'SystemValue', float('nan')),
        ]:
            with self.subTest(key=key):
                old = getattr(obj, key)
                try:
                    setattr(obj, key, value)
                    with self.assertRaises(VerifyError):
                        self.read()
                finally:
                    setattr(obj, key, old)

    def test_missing_additional_and_wrong_reference(self):
        changed = self.read()
        changed['records'].pop()
        for left, right in ((self.ref, changed), (changed, self.ref), ({}, self.ref)):
            with self.assertRaises(VerifyError):
                compare(left, right)
        alternate = self.path.parent / '同名' / self.path.name
        alternate.parent.mkdir()
        alternate.write_bytes(self.path.read_bytes())
        self.view.ReferencedDocument.GetPathName = str(alternate)
        with self.assertRaisesRegex(VerifyError, '引用'):
            self.read()


if __name__ == '__main__':
    unittest.main()
