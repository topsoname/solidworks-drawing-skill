"""纯内存装配与多页工程图。所有尺寸、名称和轴系均为人工构造。"""
import json
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import assembly_review as assembly
import drawing_review as drawing
from turret_bore_policy import parse_callout
from turret_face_policy import _gdt_rows


def part(name, bore):
    radius, z = .003125, .008
    plane = NS(GetSurface=NS(Identity=4001), GetArea=.0002, Normal=(0., 0., 1. if bore else -1.),
               GetBox=(-.011, -.012, 0., .011, .012, 0.), FaceInSurfaceSense=False)
    cylinder = NS(GetSurface=NS(Identity=4002, CylinderParams=(0., 0., 0., 0., 0., 1., radius)),
                  GetBox=(-radius, -radius, 0., radius, radius, z),
                  GetArea=math.tau*radius*z, FaceInSurfaceSense=bore)
    faces = [plane, cylinder]
    doc = NS(GetPathName=str(Path(name).absolute()), FirstFeature=None,
             ConfigurationManager=NS(ActiveConfiguration=NS(Name="工作配置")),
             GetCustomInfoValue=lambda scope, key: "支座" if bore else "伺服电机",
             GetBodies2=lambda kind, hidden: [NS(GetFaces=faces)])
    return doc, faces


def assembly_case():
    doc, local = part("case.sldprt", True)
    member, remote = part("insert.sldprt", False)
    # 整个装配绕 y 轴转 90°，同时平移。附着的两个圆柱在自身坐标系中都沿 z 轴。
    xf = [0., 0., -1., 0., 1., 0., 1., 0., 0., .2, -.3, .4, 1., 0., 0., 0.]

    def occurrence(label, doc):
        return NS(GetPathName=doc.GetPathName, GetModelDoc2=doc, Name2=label,
                  ReferencedConfiguration="工作配置", Transform2=NS(ArrayData=list(xf)),
                  GetBox=lambda *_: (.2, -.312, .389, .208, -.288, .411))

    own = occurrence("支承件", doc)
    peer = occurrence("配对件", member)

    def constraint(i):
        refs = [NS(ReferenceComponent=own, Reference=local[i]),
                NS(ReferenceComponent=peer, Reference=remote[i])]
        return NS(Type=i, GetMateEntityCount=2, MateEntity=refs.__getitem__)

    own.GetMates = [constraint(0), constraint(1)]
    items = [peer, own]
    asm = NS(ConfigurationManager=NS(ActiveConfiguration=NS(Name="装配配置")),
             GetComponents=lambda _: items)
    return asm, items, doc.GetPathName


class Drawing:
    def __init__(self):
        self.doc, faces = part("blank.sldprt", True)
        self.Extension = NS(NeedsRebuild2=0)
        self.GetSheetNames = ["先", "后"]
        self.current = "后"
        self.pages = {}
        edge = NS(GetCurveParams3=NS(StartPoint=(-.011, -.012, 0.), EndPoint=(.011, -.012, 0.)),
                  GetCurve=NS(Identity=3001), GetTwoAdjacentFaces2=[faces[0], None])
        for page in self.GetSheetNames:
            self.pages[page] = NS(GetName2="局部", GetNextView=None, ReferencedDocument=self.doc,
                                  ReferencedConfiguration="工作配置", GetReferencedModelName=self.doc.GetPathName,
                                  ModelToViewTransform=NS(ArrayData=assembly._IDENTITY), ScaleDecimal=1.,
                                  GetOutline=(-.011, -.012, .011, .012), Type=4, GetVisibleComponents=[object()],
                                  GetVisibleEntities2=lambda *_: [edge], GetAnnotations=[], Position=(0., 0.))

    @property
    def GetCurrentSheet(self):
        return NS(GetName=self.current)

    @property
    def GetFirstView(self):
        return NS(GetNextView=self.pages[self.current])

    def ActivateSheet(self, name):
        self.current = name
        return True


class AssemblyCaptureTests(unittest.TestCase):
    def test_assembly_coordinates_return_to_part_axes(self):
        asm, _, path = assembly_case()
        evidence = assembly.capture_assembly(asm, path)
        result = assembly.analyze_assembly(json.loads(json.dumps(evidence)))
        self.assertEqual(len(evidence["mates"]["mates"]), 2)
        self.assertEqual(len(result["axes"]), 1)
        self.assertEqual(tuple(result["axes"][0]["direction"]), (0., 0., 1.))
        item, = [g for g in result["groups"] if g["role"] == "motor_register"]
        self.assertEqual(item["direct_mates"], [1])
        self.assertEqual(item["diameter"], 6.25)
        self.assertIsNone(item["fit"])
        self.assertFalse(result["fixture"]["complete"])

    def test_repeated_instance_needs_explicit_choice(self):
        asm, items, path = assembly_case()
        repeated = NS(**dict(vars(items[1]), Name2="支承件副本", GetMates=[]))
        items.append(repeated)
        with self.assertRaises(ValueError):
            assembly.capture_assembly(asm, path)
        result = assembly.capture_assembly(asm, path, instance="支承件")
        self.assertEqual(result["instance"], "支承件")

    def test_bad_configuration_or_scale(self):
        asm, items, path = assembly_case()
        items[1].ReferencedConfiguration = "其它"
        with self.assertRaises(ValueError):
            assembly.capture_assembly(asm, path)
        asm, items, path = assembly_case()
        items[1].Transform2.ArrayData[12] = 2.
        with self.assertRaises(ValueError):
            assembly.capture_assembly(asm, path)

    def test_ambiguous_instance_in_mate_rejected(self):
        asm, _, path = assembly_case()
        evidence = assembly.capture_assembly(asm, path)
        evidence["mates"]["mates"][0]["entities"][0]["name"] = "另一实例"
        with self.assertRaises(ValueError):
            assembly.analyze_assembly(evidence)

    def test_no_contact_without_axial_overlap(self):
        asm, items, path = assembly_case()
        items[0].Transform2.ArrayData[9] += .03
        report = assembly.analyze_assembly(assembly.capture_assembly(asm, path))
        self.assertEqual(report["axes"], [])

    def test_other_instance_cannot_supply_mate(self):
        asm, items, path = assembly_case()
        second = NS(**dict(vars(items[0]), Name2="另一配对件"))
        items.append(second)
        items[0].Transform2 = NS(ArrayData=list(second.Transform2.ArrayData))
        items[0].Transform2.ArrayData[9] += .03
        result = assembly.analyze_assembly(assembly.capture_assembly(asm, path))
        item, = [g for g in result["groups"] if g["role"] == "motor_register"]
        self.assertEqual(item["instances"], ["另一配对件"])
        self.assertEqual(item["direct_mates"], [])
        self.assertTrue(any("同轴配合" in q["reason"] for q in result["review"]))


class DrawingCaptureTests(unittest.TestCase):
    def test_same_view_name_on_different_sheets(self):
        doc = Drawing()
        evidence = drawing.capture_drawing(doc, doc.doc.GetPathName)
        self.assertEqual(doc.current, "后")
        self.assertEqual(len(evidence["policy"]["items"]), 2)
        result = drawing.audit_drawing(json.loads(json.dumps(evidence)))
        self.assertEqual(result["faces"]["summary"]["views"], 2)
        self.assertEqual(result["bores"]["summary"]["native"], 0)
        evidence["geometry"].pop()
        with self.assertRaises(ValueError):
            drawing.audit_drawing(evidence)

    def test_reject_wrong_part_and_restore_active_sheet(self):
        doc = Drawing()
        doc.pages["先"].ReferencedDocument = part("other.sldprt", True)[0]
        with self.assertRaises(ValueError):
            drawing.capture_drawing(doc, doc.doc.GetPathName)
        self.assertEqual(doc.current, "后")

    def test_needs_rebuild_does_not_produce_a_clean_review(self):
        doc = Drawing()
        doc.Extension.NeedsRebuild2 = 1
        with self.assertRaises(ValueError):
            drawing.review_drawing(doc, doc.doc.GetPathName)

    def test_combined_frame_and_numbered_datum(self):
        symbols = ["<IGTOL-POSI>", "A1-A2", "B", "A1"]
        mark = dict(text=[(t, 2.) for t in symbols],
                    placement=[((i*4., 0. if i < 3 else -5.), 0.) for i in range(4)])
        controls, labels = _gdt_rows(mark)
        self.assertEqual(controls, [symbols[:3]])
        self.assertEqual(labels, ["A1"])
        doc = Drawing()
        evidence = drawing.capture_drawing(doc, doc.doc.GetPathName)
        key = next(iter(evidence["reference"]["先"]["ann"]))
        mark.update(name="公差框", kind=5, view=key, visible=1)
        evidence["reference"]["先"]["ann"][key].append(dict(t=5, n="公差框", text=mark["text"]))
        evidence["policy"]["items"][key]["ann"]["公差框"] = mark
        report = drawing.audit_drawing(evidence)
        self.assertEqual(report["faces"]["checks"]["undefined_datums"], ["A2", "B"])

    def test_native_hole_quantity(self):
        for text in ("3-M5", "3-<MOD-DIAM>7", "3×M5", "3 - Rc1/8", "3-<HOLE-SPOT>⌀7"):
            self.assertEqual(parse_callout(text)["count"], 3, text)
        self.assertEqual(parse_callout("7-0.05")["count"], 1)


if __name__ == "__main__":
    unittest.main()


import unittest as _angle_suite

class AngularReadback(_angle_suite.TestCase):
    def test_review_passes_current_sheet_document_to_angle_reader(self):
        from unittest.mock import patch
        from types import SimpleNamespace as NS
        import drawing_review
        import turret_native
        from angular_text import fixed_text
        doc = NS(Extension=NS(GetUserPreferenceInteger=lambda group,kind: 2 if (group,kind)==(372,201) else -1))
        ann = NS(GetType=4, GetSpecificAnnotation=NS(GetUseDocBrokenLeader=True,GetText=lambda i:''))
        def display(context,key,annotation):
            self.assertIs(context.m,doc)
            return dict(fixed=fixed_text(annotation.GetSpecificAnnotation,context.m))
        with patch.object(turret_native,'display',display):
            self.assertTrue(drawing_review._native(ann,'front',doc)['fixed'])
