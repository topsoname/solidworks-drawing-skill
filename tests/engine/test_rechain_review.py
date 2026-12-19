"""用虚构的尺寸树检验双向换链、受控关系与同投影不同深度。"""
import unittest

from rechain_review import plan_rechain, verify_rechain
from turret_proof import VERSION


def proof(side=1, *, updated=False):
    def dim(name, a, b, lane):
        lo, hi = sorted([a*side, b*side])
        return dict(view="Front", name=name, kind=4, visible=1,
                    text=[[str(b-a), 3.]], placement=[[[0., lane], 0.]],
                    position=[(hi+lo)/4, lane], lines=[[[lo/2, lane], [hi/2, lane]]],
                    targets=[["vertex", [p, 2., 0.]] for p in (lo, hi)],
                    dimension=dict(type=2, hole=False, fields=[""]*4, tolerance=dict(type=0),
                                   value=(b-a)/1000, precision=0, arc=[0, 0], axis="h"))
    base = dim("p", 0, 9, 8)
    if updated:
        items = [base, dim("u", 9, 16, 8), dim("v", 16, 33, 8)]
    else:
        items = [base, dim("q", 0, 16, 18), dim("r", 0, 33, 28)]
    transform = [1., 0., 0., 0., 1., 0., 0., 0., 1., 0., 0., 0., .5]
    return dict(version=VERSION, model=dict(name="demo", sha256="a"*64),
                sheet=dict(name="page", properties=[1]), views={"Front": {"transform": transform}},
                records=items, auxiliary=[])


class ReplacementTests(unittest.TestCase):
    def verify(self, before, after):
        return verify_rechain(before, after, "Front", ["p", "r", "q"], {"q": "u", "r": "v"})

    def test_reverse_and_forward(self):
        for side in (1, -1):
            before, after = proof(side), proof(side, updated=True)
            plan = plan_rechain(before, "Front", ["q", "p", "r"])
            self.assertEqual([j["span_mm"] for j in plan["jobs"]], [7, 17])
            self.assertEqual(self.verify(before, after), 2)

    def test_false_neighbour(self):
        after = proof(updated=True)
        after["records"][1]["targets"][0][1][2] += 1.
        with self.assertRaises(ValueError):
            self.verify(proof(), after)

    def test_protected_or_linked_dimension(self):
        before = proof()
        before["records"][1]["dimension"]["tolerance"]["type"] = 1
        with self.assertRaises(ValueError):
            plan_rechain(before, "Front", ["p", "q", "r"])
        before = proof()
        before["records"].append(dict(view="Front", kind=5, name="Box", targets=[["dimension", "q"]]))
        with self.assertRaises(ValueError):
            plan_rechain(before, "Front", ["p", "q", "r"])

    def test_absent_joint(self):
        after = proof(updated=True)
        segment = after["records"][2]
        segment["position"][1] += 2.
        for pt in segment["lines"][0]:
            pt[1] += 2.
        with self.assertRaises(ValueError):
            self.verify(proof(), after)


if __name__ == "__main__":
    unittest.main()
