"""Run from the repository root with python -m unittest discover -s tests."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "solidworks-drawing" / "scripts"))
import review_plan as plan
import sw_drawing as sw


class ReadabilityTests(unittest.TestCase):
    def setUp(self):
        self.example = plan.example()

    def test_independent_thread_depth_and_through_pilot(self):
        result = plan.review(self.example)
        self.assertFalse(result["issues"])
        fit = result["placement"][0]
        self.assertEqual((fit["digits"], fit["arrows"]), ("inside", "outside"))
        angle = result["circles"][0]["circle"]
        self.assertAlmostEqual(angle["diameter"], 76, 5)
        self.assertTrue(angle["uniform"])

    def test_readme_review(self):
        from hole_example import compare
        result = compare()
        self.assertCountEqual(result["draft_issues"], [
            ["missing", "s3"], ["layer_mismatch", 1, "s1"], ["layer_mismatch", 1, "s2"]])
        callout, = result["proposed_callouts"]
        self.assertEqual(callout["count"], 3)
        self.assertEqual(callout["bore"], dict(diameter=4.2, end="through"))
        self.assertEqual(callout["thread"], dict(size="M5", end="partial", depth=8.5))
        self.assertEqual(result["pitch_circle_mm"], 76)
        self.assertFalse(result["remaining_issues"])
        self.assertFalse(result["manufacturing_approved"])

    def test_missed_hole(self):
        c = self.example["callouts"][0]
        c["members"].pop()
        self.assertEqual(plan.review(self.example)["issues"], [["count", 1], ["missing", "s3"]])

    def test_repeated_and_unknown(self):
        self.example["callouts"][0]["members"].extend(["s2","missing_id"])
        report = plan.review(self.example)["issues"]
        self.assertIn(["repeated","s2"], report)
        self.assertIn(["unknown",1,"missing_id"], report)

    def test_partial_tap_is_not_through(self):
        self.example["callouts"][0]["thread"] = dict(size="M5", end="through")
        issues = plan.review(self.example)["issues"]
        self.assertEqual(len(issues), 3)
        self.assertEqual(issues[0][0], "layer_mismatch")

    def test_pilot_must_have_its_own_termination(self):
        self.example["callouts"][0]["bore"] = dict(diameter=4.2,end="blind",depth=11)
        self.assertIn(["layer_mismatch", 1, "s1"],plan.review(self.example)["issues"])
        with self.assertRaises(ValueError):
            plan.termination(dict(end="through",depth=11),("through","blind"))

    def test_interleaved_holes(self):
        self.example["holes"].append(dict(id="p", entry="front", operation="locate", ring="r",
                       xy=[0.,38.],bore=dict(diameter=5.,end="blind",depth=9.)))
        self.example["callouts"].append(dict(members=["p"], count=1,
                       bore=dict(diameter=5.,end="blind",depth=9.)))
        report = plan.review(self.example)
        pitch, = report["circles"]
        self.assertFalse(pitch["circle"]["uniform"])
        self.assertTrue(pitch["groups"][0]["uniform"])
        self.assertIsNone(pitch["groups"][1]["uniform"])
        self.assertFalse(report["issues"])

    def test_cannot_group_different_operations(self):
        self.example["holes"][0]["operation"]="aux"
        self.assertIn(["mixed_operations_or_faces",1], plan.review(self.example)["issues"])

    def test_two_points_need_real_axis(self):
        with self.assertRaises(ValueError):
            plan.pitch_circle([(2,3),(8,3)],.001)
        valid = plan.pitch_circle([(2,3),(8,3)],.001,[5,3])
        self.assertEqual(valid["diameter"],6.)
        with self.assertRaises(ValueError):
            plan.pitch_circle([(2,3),(8,3)],.001,[4,3])

    def test_degenerate_and_not_circular(self):
        for points in ([(2,3),(7,3),(8,3)], [(1,0),(0,1),(-1,0),(0,-2)]):
            with self.assertRaises(ValueError):
                plan.pitch_circle(points, .001)

    def test_counterbore_does_not_inherit_pilot_end(self):
        c = self.example["callouts"][0]
        c["counterbore"]=dict(diameter=8,depth=2)
        self.assertTrue(plan.review(self.example)["issues"])
        c["counterbore"]["diameter"]=3.9
        with self.assertRaises(ValueError):
            plan.review(self.example)

    def test_layout_can_require_external_digits(self):
        spec=deepcopy(self.example["dimensions"][0])
        spec["text_width"]=6.1
        self.assertEqual(plan.dimension_fit(spec)["digits"],"try_other_lane_or_end")
        for value in (0.,float("nan"),-1.0):
            with self.assertRaises(ValueError):
                plan.dimension_fit(dict(spec,scale=value))


class LocalSafetyTests(unittest.TestCase):
    def test_busy_instance_stays_untouched(self):
        with self.assertRaises(sw.DrawingError):
            sw.execute(SimpleNamespace(GetDocumentCount=1), SimpleNamespace())

    def test_output_folder_never_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            part,template=path/"sample.sldprt",path/"blank.drwdot"
            part.write_bytes(b"synthetic input for path check")
            template.touch()
            api=SimpleNamespace(GetDocumentCount=0, GetDocumentDependencies2=lambda *args: None)
            args=SimpleNamespace(mode="draft",part=part,template=template,out=path)
            with self.assertRaises(FileExistsError):
                sw.execute(api,args)
            self.assertEqual(part.read_bytes(),b"synthetic input for path check")
            self.assertEqual(len(list(path.iterdir())),2)

    def test_dependency_stops_before_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            part=Path(directory)/"fixture.sldprt"
            part.touch()
            api=SimpleNamespace(GetDocumentCount=0, GetDocumentDependencies2=lambda *args:["ref"])
            with self.assertRaises(sw.DrawingError):
                sw.execute(api,SimpleNamespace(part=part))


if __name__ == "__main__":
    unittest.main()
