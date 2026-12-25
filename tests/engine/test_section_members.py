import unittest
from pathlib import Path
from unittest.mock import patch
from section_members import inspect_solids,prepare
import check_stack
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from section_planes import _bounds
    from study_union import volume
except ImportError:BRepPrimAPI_MakeBox=None


def box(y,dy,x=-5):
    return BRepPrimAPI_MakeBox(gp_Pnt(x,y,-2),10,dy,4).Shape()


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional STEP')
class SectionMembers(unittest.TestCase):
    def setUp(self):
        self.models={'casing':box(-2,10),'rear':box(9,7,4),'head':box(-12,5),
                     'pin':box(0,8,11)}
        self.item=dict(id='A',kind='section_members',view='F',at=4,
                       roles={'casing':'housing','pin':dict(role='pin',point=[12,4,0],direction=[1,0,0])})

    def test_restore_hidden_candidates_instead_of_cut_instances_only(self):
        report,scene=prepare(dict(self.item,projected=['pin','casing','head']),self.models)
        self.assertEqual(report['repair'],dict(add=['rear'],remove=['head']))
        self.assertEqual(report['issues'],['projection_members_changed'])
        self.assertEqual(list(scene),['casing','rear','pin'])
        self.assertIs(scene['rear'],self.models['rear'])
        self.assertIs(scene['pin'],self.models['pin'])
        self.assertAlmostEqual(volume(scene['casing']),160.)
        self.assertAlmostEqual(volume(self.models['casing']),400.)
        again=inspect_solids(dict(self.item,projected=list(scene)),self.models)
        self.assertEqual(again['issues'],[])
        self.assertEqual(again['repair'],dict(add=[],remove=[]))

    def test_reverse_swaps_far_side_not_station(self):
        report,scene=prepare(dict(self.item,view='B'),self.models)
        self.assertEqual(report['rear'],['head'])
        self.assertEqual(report['removed'],['rear'])
        self.assertEqual(report['whole'],['pin'])
        self.assertAlmostEqual(volume(scene['casing']),240.)
        self.assertAlmostEqual(_bounds(scene['casing'])[1][1],4.)

    def test_face_on_plane_by_its_material_side(self):
        self.models.update(front_touch=box(3,1,40),back_touch=box(4,1,40))
        r=inspect_solids(self.item,self.models)
        self.assertEqual(r['issues'],[])
        self.assertIn('back_touch',r['rear'])
        self.assertIn('front_touch',r['removed'])

    def test_fail_closed_on_missing_cut_purpose_but_skip_uncut_background_roles(self):
        del self.item['roles']['pin']
        r,scene=prepare(self.item,self.models)
        self.assertFalse(scene)
        self.assertEqual(r['unresolved'],['pin'])
        self.assertEqual(r['issues'],['pin:confirm_function'])
        self.item['roles']['pin']='tooth'
        with self.assertRaises(ValueError):prepare(self.item,self.models)

    def test_reveal_keeps_base_projection_and_marks_pending(self):
        self.item['roles']['pin']['reveal']=['cross_bore']
        r,scene=prepare(self.item,self.models)
        self.assertEqual(r['local'],dict(pin=['cross_bore']))
        self.assertIn('pin:local_reveal',r['issues'])
        self.assertIs(scene['pin'],self.models['pin'])

    def test_empty_cut_not_released(self):
        r,scene=prepare(dict(self.item,at=18),self.models)
        self.assertEqual(r['issues'],['plane_misses_all_instances'])
        self.assertFalse(scene)

    def test_step_cli_and_complete_occurrences(self):
        data=dict(section=self.item,models={k:k+'.step' for k in self.models})
        with patch('step_preflight.read_solid',side_effect=lambda p:(self.models[p.stem],None)):
            self.assertEqual(check_stack.solve(data,Path('.'))['rear'],['rear'])
            with self.assertRaises(ValueError):check_stack.solve(dict(data,also=True),Path('.'))
        for bad in [dict(projected=['rear','rear']),dict(view='iso'),dict(roles={'absent':'piece'}),
                    dict(projected=['ghost']),dict(at=True),dict(view=None)]:
            with self.assertRaises(ValueError):inspect_solids(dict(self.item,**bad),self.models)
