from unittest import TestCase, skipUnless
from unittest.mock import patch, Mock
from study_union import fused, volume, simplified_section
from section_planes import _bounds

try:
    from OCP.gp import gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
except ImportError:BRepPrimAPI_MakeBox=None


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class Material(TestCase):
    def setUp(self):
        self.a=BRepPrimAPI_MakeBox(6.,8.,4.).Shape()
        self.b=BRepPrimAPI_MakeBox(gp_Pnt(6.,0.,0.),3.,7.,4.).Shape()
        self.whole=fused(self.a,self.b,disjoint=True)

    def test_end_faces_and_material(self):
        self.assertAlmostEqual(volume(self.whole),(6*8+3*7)*4)
        self.assertEqual(tuple(round(x) for x in _bounds(self.whole)[1]),(9,8,4))

    def test_retry_only_when_lost(self):
        with patch('study_union._join',side_effect=[self.a,self.whole]) as join:
            self.assertIs(fused(self.a,self.b),self.whole)
            self.assertEqual(join.call_count,2)
            self.assertIs(join.call_args.args[0],self.b)
        self.assertAlmostEqual(volume(self.a),192.)
        self.assertAlmostEqual(volume(self.b),84.)

    def test_both_lost_and_falsely_disjoint(self):
        with patch('study_union._join',side_effect=[self.a,self.b]):
            with self.assertRaises(ValueError):fused(self.a,self.b)
        inner=BRepPrimAPI_MakeBox(2.,3.,4.).Shape()
        self.assertAlmostEqual(volume(fused(self.a,inner)),192.)
        with self.assertRaises(ValueError):fused(self.a,inner,disjoint=True)

    def test_simplification_is_optional(self):
        op=Mock()
        op.Shape.side_effect=[self.whole,self.b]
        self.assertIs(simplified_section(op),self.whole)
        op.Shape.side_effect=[self.a]
        op.SimplifyResult.side_effect=RuntimeError('open wire')
        self.assertIs(simplified_section(op),self.a)
        op.IsDone.return_value=False
        with self.assertRaises(ValueError):simplified_section(op)
