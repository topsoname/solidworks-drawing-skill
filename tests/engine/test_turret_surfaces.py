"""检查同一加工面在多个视图中的标注位置。"""
from copy import deepcopy
import math
import unittest
from turret_surfaces import analyze_surfaces


def variant(width, scale, rgb, offset, grade="0.8"):
    """参数化另一个台阶件。模型长宽、图幅坐标与面号均不取自刀塔箱。"""
    x, y = offset
    # 两个视图绕 X 轴相差 90°。面 823 在两视图中分别以不同实边投影。
    views = {
        "left": dict(type=7, scale=scale, ref="NEW.SLDPRT", config="cut",
                     mat=[1, 0, 0, 0, 0, -1, 0, 1, 0, .05, .05, 0, scale]),
        "section": dict(type=2, scale=scale, ref="NEW.SLDPRT", config="cut",
                        mat=[1, 0, 0, 0, 1, 0, 0, 0, 1, x/1000, y/1000, 0, scale]),
    }
    faces = [dict(j=i, ft="step", props=[sign, 0, 0], fc=rgb,
                  code=[4001, 450., [u, 0, 0, u, 15, 30]]) for
             i, sign, u in [(117, -1, width), (823, 1, 0)]]
    geo = {
        "left": {8: [8, "l", 50, 50, 50, 50+30*scale, 0, 0, [0, 0, 0], [0, 0, 30]]},
        "section": {j: [j, "l", x+u*scale, y, x+u*scale, y+15*scale,
                          30*scale, 30*scale, [u, 0, 30], [u, 15, 30]]
                    for j, u in [(46, 0), (511, width)]},
    }
    adj = {"left": {8: [823]}, "section": {46: [823], 511: [117]}}
    rows = {
        "left": [dict(n="surface", t=7, p=[50, 35, 0], kind=1, cnt=1, targets=[8],
                      text=[[grade, 55, 33, 0, 3.5, math.pi/2]])],
        "section": [dict(n="position", t=4, type=2, tol=4, value=width, p=[x+10, y-50, 0],
                         text=[[str(width), x+8, y-50, 0, 3.5, 0]],
                         line=[[x, y, x, y-52], [x+width*scale, y, x+width*scale, y-52],
                               [x, y-50, x+width*scale, y-50]])],
    }
    return geo, adj, faces, views, rows, {"section": {"position": [46, 511]}}


class SurfaceVariants(unittest.TestCase):
    def test_new_part_and_idempotence(self):
        for width, scale, color, offset in [(150, .5, [229]*3, (350, 120)),
                                             (73.5, 1.0, [255]*3, (165, 140)),
                                             (25, 2.0, [242, 245, 246], (260, 220))]:
            with self.subTest(scale=scale):
                args = variant(width, scale, color, offset)
                if color != [255]*3:
                    self.assertFalse(analyze_surfaces(*args)["finishes"])
                out = analyze_surfaces(*args, light_rgb=[color])
                p, = out["finishes"]
                self.assertEqual(p["ra"], "0.8")
                site, = p["sites"]
                self.assertEqual((site["view"], site["edge"], site["face"]), ("section", 46, 823))
                self.assertEqual(site["xy"][0], offset[0])
                row = args[4]["left"].pop()
                row.update(targets=[46], p=[*site["xy"], 0])
                args[4]["section"].append(row)
                self.assertFalse(analyze_surfaces(*args, light_rgb=[color])["finishes"])

    def test_stale_binding_missing_evidence_or_obstruction(self):
        base = variant(88, .6, [255]*3, (300, 150))
        for condition in ("config", "depth", "projection", "adjacent", "support", "value",
                          "reference", "override", "compound", "inside_detail", "occluded"):
            with self.subTest(condition=condition):
                args = deepcopy(base)
                geo, adj, faces, v, a, s = args
                if condition == "config":
                    v["section"]["config"] = "raw"
                elif condition == "depth":
                    geo["section"][46][6] += .5
                elif condition == "projection":
                    geo["section"][46][2] += .5
                elif condition == "adjacent":
                    adj["section"][46] = [117]
                elif condition == "support":
                    s["section"]["position"] = [511]
                elif condition == "value":
                    a["section"][0]["value"] += 1
                elif condition == "reference":
                    a["section"][0]["ref"] = True
                elif condition == "override":
                    a["section"][0]["over"] = True
                elif condition == "compound":
                    a["left"][0]["cnt"] = 2
                elif condition == "inside_detail":
                    v["section"]["type"] = 3
                exclusions = [(299, 90, 312, 150)] if condition == "occluded" else []
                self.assertFalse(analyze_surfaces(*args, exclusions=exclusions)["finishes"])


if __name__ == "__main__":
    unittest.main()
