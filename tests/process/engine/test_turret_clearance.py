"""合成孔口、尺寸数字和引线的空间校核。"""
from math import dist, hypot
import unittest
from turret_clearance import plan_dimensions, project_moves


def make_case(cx, cy, dia, scale, side):
    """改变孔径、孔号、文字朝向及比例，无需套用实件尺寸。"""
    r = dia*scale/2
    point = [cx+r, cy, 2.]
    g = {"demo": {381: [381, "c", cx, cy, dia, 360., 2., point, point, [0, 0, 0]]}}
    views = {"demo": {"scale": scale, "type": 7}}
    bar = cx+side*(r+10)
    end = bar+side*19
    u, v = bar-cx, 4.
    length = hypot(u, v)
    row = dict(n="native", t=4, type=6, p=[(bar+end)/2, cy+6, 0], value=dia,
               text=[["<MOD-DIAM>", min(bar, end)+1, cy+4, 0, 3.5, 0],
                     [str(dia), min(bar, end)+5, cy+4, 0, 3.5, 0]],
               line=[[cx+r*u/length, cy+r*v/length, bar, cy+4], [bar, cy+4, end, cy+4]])
    line = [min(bar, end)-3, cy+6, max(bar, end)+4, cy+6]
    return g, views, {"demo": [row, dict(n="guide", t=6, line=[line])]}, {"demo": {"native": [381]}}


class VaryingGeometry(unittest.TestCase):
    def test_relocated_mirrored_rescaled(self):
        for cx, cy, dia, scale, side in [(150, 300, 34., 1., 1), (350, 440, 70., .5, -1),
                                           (570, 280, 15., 2., -1)]:
            with self.subTest(dia=dia):
                args = make_case(cx, cy, dia, scale, side)
                result = plan_dimensions(*args)
                mark, = result["moves"]
                self.assertEqual(mark["edge"], 381)
                self.assertGreater(side*(mark["xy"][0]-cx), 0.)
                self.assertAlmostEqual(dist(mark["point"], (cx, cy)), dia*scale/2)
                replay = project_moves(args[2], result["moves"])
                self.assertFalse(plan_dimensions(args[0], args[1], replay, args[3])["moves"])

    def test_cannot_escape_limits_or_exclusions(self):
        args = make_case(200., 300., 34., 1., 1)
        res = plan_dimensions(*args, exclusions=[(180, 240, 290, 370)], limits=(100, 260, 300, 340))
        self.assertFalse(res["moves"])
        self.assertEqual(res["unresolved"][0]["reason"], "no_clear_site")


if __name__ == "__main__":
    unittest.main()
