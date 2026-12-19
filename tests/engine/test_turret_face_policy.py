"""纯几何和文字的形位控制检查。"""
from math import cos, sin
import unittest

import turret_face_policy as fp


class GeometryTests(unittest.TestCase):
    def test_rotated_control_and_embedded_datum(self):
        words = ["<IGTOL-PARA>", "0.01", "F", "G"]
        for angle in (0, 1.5707963, -1.5707963, .63):
            points = [((x*cos(angle)-y*sin(angle)+1., y*cos(angle)+x*sin(angle)+4.), angle)
                      for x, y in [(0., 10.), (9., 10.1), (20., 10.1), (0., 3.)]]
            ctrl, labels = fp._gdt_rows(dict(text=[[s, 3.5] for s in words], placement=points))
            self.assertEqual(ctrl, [words[:3]])
            self.assertEqual(labels, ["G"])

    def test_both_ends_and_multiple_surfaces_do_not_collapse(self):
        common = dict(view="v", dimension="d", text="3.2")
        rows = [dict(**common, name=n, faces=[i]) for n, i in (("a", 0), ("b", 1))]
        rows += [dict(**common, name="c", faces=[1, 2]),
                 dict(**common, name="d", faces=[0], issue="stale_projection")]
        self.assertEqual(fp._groups(rows), ([], []))

    def test_unrelated_position_frame_does_not_cover_pad(self):
        prior = dict(A1=[1], A2=[2], B=[3], B_opposite=[], C_candidates=[],
                     pads=[dict(face=i, holes=[dict(face=i*10, diameter=11., kind="counterbored",
                                                    larger_steps=[i*10+1])]) for i in (1, 2)])
        frames = [dict(name="a", controls=[["<IGTOL-POSI>", "d"]], faces=[31])]
        self.assertEqual(fp._mounting(prior, [], frames)["unverified_holes"], [10, 20])
        frames[0]["faces"] = [21]
        self.assertEqual(fp._mounting(prior, [], frames)["unverified_holes"], [10])

    def test_same_ra_with_different_symbol_is_not_same_requirement(self):
        marks = [dict(view="v", name=str(i), symbol=i, faces=[0], text="3.2") for i in (1, 2)]
        conflicts, duplicates = fp._groups(marks)
        self.assertFalse(duplicates)
        self.assertEqual(conflicts[0]["action"], "verify_surface_zones")
