"""Independent synthetic projections. All coordinates in common model mm."""
import importlib.util
from pathlib import Path
from unittest import TestCase,skipUnless
from orthogonal_cells import _valid,reconstruct
from view_envelope import prepare,segments,discrepancy


def border(*p):
    return list(zip(p,p[1:]+p[:1]))


def rectangle(a,b):
    return border((0,0),(a,0),(a,b),(0,b))


def data(open_top=False):
    def side(w,u,v):
        q=border((0,0),(w,0),(w,18),(v,18),(v,11),(u,11),(u,18),(0,18))
        if not open_top:
            q.extend([((0,18),(w,18)),((u,18),((u+v)/2,18))])
        return dict(visible=q,hidden=[((0,11),(u,11)),((v,11),(w,11))])
    plan=rectangle(43,32)
    for x,t in ((0,8),(43,31)):
        for y,u in ((0,9),(32,21)):
            plan.extend([((x,u),(t,u)),((t,u),(t,y))])
    return dict(F=side(43,8,31),R=side(32,9,21),U=dict(visible=plan,hidden=[]))


def alternatives():
    line=border((0,0),(20,0),(20,10),(10,10),(10,20),(0,20))
    return dict(F=dict(visible=line),U=dict(visible=line+[((10,0),(10,10))]))


def search(obs,**options):
    return reconstruct(prepare(obs,.001)[0],.001,**options)


class Reconstruction(TestCase):
    def test_two_extra_top_strokes_do_not_turn_a_recess_into_a_solid(self):
        out=search(data())
        self.assertEqual(out['state'],'conflict')
        self.assertEqual(out['questioned_spans'],2)
        self.assertEqual(len(out['options']),1)
        self.assertEqual(len(out['options'][0]),5)
        self.assertFalse(search(data(),diagnose=0)['options'])
        self.assertEqual(search(data(True))['state'],'unique_on_grid')

    def test_omitted_hidden_is_not_explicitly_empty(self):
        obs=alternatives()
        self.assertEqual(search(obs)['state'],'ambiguous')
        self.assertEqual(search(obs,budget=1)['state'],'budget')
        obs['F']['hidden']=[]
        self.assertEqual(search(obs)['state'],'conflict')
        del obs['F']['hidden']
        obs['U']['hidden']=[]
        self.assertEqual(search(obs)['state'],'unique_on_grid')
        obs['U']['hidden']=[((0,10),(10,10))]
        self.assertEqual(search(obs)['state'],'unique_on_grid')

    def test_invalid_inputs_are_not_closed_with_hidden_lines(self):
        obs=data()
        obs['U']['visible'].pop(0)
        with self.assertRaises(ValueError):search(obs)
        obs=alternatives()
        obs['F']['visible'][0]=((0,0),(25,0))
        with self.assertRaises(ValueError):search(obs)
        obs=alternatives()
        obs['F']['hidden']=[((0,0),(10,0))]
        with self.assertRaises(ValueError):search(obs)
        with self.assertRaises(ValueError):prepare(dict(F=obs['F'],B=obs['U']),.01)
        obs=alternatives()
        obs['F']['visible'].append(((10,10),(10.00001,10)))
        with self.assertRaises(ValueError):search(obs)

    def test_edge_and_point_contact_are_not_one_solid(self):
        self.assertFalse(_valid({(0,0,0),(1,1,0)}))
        self.assertFalse(_valid({(0,0,0),(1,1,1)}))
        self.assertTrue(_valid({(0,0,0),(1,0,0)}))
        # Connected below, non-manifold at the vertical edge.
        self.assertFalse(_valid({(0,0,0),(1,0,0),(1,1,0),(0,0,1),(1,1,1)}))

    def test_count_one_stroke_once_after_duplicate_overprint(self):
        e=segments([dict(a=(8,3),b=(12,3),visible=False),
                    dict(a=(10,3),b=(16,3),visible=True)])
        self.assertEqual(len(e),2)
        src=dict(visible=[((9,3),(18,3)),((16,3),(18,3))],hidden=[((8,3),(9,3))])
        d=discrepancy(src,e,.01)
        self.assertEqual(d['length'],3)
        self.assertEqual(len(d['missing_or_changed']),2)


@skipUnless(importlib.util.find_spec('OCP'),'requires cadquery-ocp')
class ProjectAgain(TestCase):
    @staticmethod
    def solve(info):
        p=Path(__file__).resolve().parents[2]/'skills/solidworks-drawing/scripts/recover_views.py'
        spec=importlib.util.spec_from_file_location('_exercise',p)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.solve(info,isometric=True)

    def test_reprojection_separates_repair_proposal_and_result(self):
        out,ink=self.solve(dict(given=data(),output=['B','L','D']))
        self.assertEqual(out['state'],'conflict')
        self.assertIsNone(ink)
        self.assertEqual(out['candidates']['1']['discrepancy_mm'],35)
        out,ink=self.solve(dict(given=data(True),output=['B','L','D']))
        self.assertEqual(out['state'],'unique_on_grid')
        self.assertIn('<svg',ink)
        model=out['candidates']['1']
        self.assertEqual(model['discrepancy_mm'],0)
        self.assertEqual(len(model['views']['L']['hidden']),2)
        self.assertEqual(len(model['views']['D']['hidden']),8)

    def test_missing_information_suggests_new_probe_not_an_answer(self):
        out,ink=self.solve(dict(given=alternatives()))
        self.assertEqual(out['state'],'ambiguous')
        self.assertTrue(out['inspect'])
        self.assertFalse(out['unseparated'])
        self.assertIsNone(ink)
        self.assertEqual(len(out['candidates']),2)

    def test_wedge_cannot_be_represented_by_voxels(self):
        f=border((0,0),(22,0),(12,14),(0,14))
        u=rectangle(22,9)+[((12,0),(12,9))]
        out,ink=self.solve(dict(given=dict(F=dict(visible=f),U=dict(visible=u)),output=['L']))
        self.assertEqual(out['state'],'consistent_envelope')
        self.assertEqual(out['candidates']['1']['discrepancy_mm'],0)
        self.assertIn('<svg',ink)
        u.append(((2,2),(4,4)))
        err,ink=self.solve(dict(given=dict(F=dict(visible=f),U=dict(visible=u))))
        self.assertEqual(err['state'],'review')
        self.assertIsNone(ink)

    def test_partial_bevel_depth_from_a_different_view(self):
        front=dict(visible=rectangle(42,22)+[((0,8),(13,22))],hidden=[])
        side=dict(visible=rectangle(25,22)+[((0,8),(9,8)),((9,8),(9,22))],hidden=[])
        top=dict(visible=rectangle(42,25)+[((0,9),(13,9)),((13,9),(13,0))],hidden=[])
        bad,ink=self.solve(dict(given=dict(F=front,R=side,U=top)))
        self.assertIsNone(ink)
        self.assertEqual(bad['state'],'review')
        self.assertEqual(bad['candidates']['1']['checks']['R']['missing_or_changed'][0]['observed'],'hidden')
        side['hidden']=side['visible'][4:]
        side['visible']=side['visible'][:4]
        out,ink=self.solve(dict(given=dict(F=front,R=side,U=top)))
        self.assertEqual(out['scope'],'extruded_cuts')
        self.assertEqual(out['state'],'consistent_envelope')
        option=out['candidates']['1']
        self.assertEqual(option['discrepancy_mm'],0)
        self.assertEqual(len(option['cuts']),1)
        self.assertIn('<svg',ink)

    def test_internal_opening_passes_through_a_wedge(self):
        front=dict(visible=border((0,0),(30,0),(30,18),(15,18),(0,8)),
                   hidden=[((17,0),(17,18)),((25,0),(25,18))])
        top=dict(visible=rectangle(30,22)+[((15,0),(15,22))]
                 +border((17,3),(25,3),(25,16),(17,16)),hidden=[])
        out,ink=self.solve(dict(given=dict(F=front,U=top)))
        self.assertIsNotNone(ink)
        self.assertEqual(out['candidates']['1']['cuts'][0]['span'],(None,None))
        self.assertEqual(out['candidates']['1']['discrepancy_mm'],0)

    def test_independent_reconstruction_flags_a_missing_hidden_return(self):
        rows=data(True)
        rows['F']['hidden'].clear()
        out,ink=self.solve(dict(given=rows))
        self.assertEqual(out['state'],'conflict')
        self.assertIsNone(ink)
        model=out['candidates']['1']
        self.assertEqual(model['recheck_view'],'F')
        self.assertEqual(len(model['checks']['F']['extra']),2)

    def test_two_different_slopes_do_not_swap_at_the_projected_crossing(self):
        intersection=(270/23,227/23)
        f=dict(visible=border((0,0),(30,0),(30,19),intersection,(0,13))
               +[((0,4),intersection)],hidden=[(intersection,(30,5))])
        r=dict(visible=border((0,0),(18,0),(18,13),(7,13),(7,19),(0,19))
               +[((7,13),(7,5)),((7,5),(18,5))],
               hidden=[((0,4),(7,4)),((7,4),(7,5))])
        u=dict(visible=rectangle(30,18)+[((0,7),(30,7))],hidden=[])
        out,ink=self.solve(dict(given=dict(F=f,R=r,U=u)))
        self.assertEqual(out['scope'],'linear_strips')
        self.assertEqual(out['candidates']['1']['discrepancy_mm'],0)
        self.assertIsNotNone(ink)
        r['visible'].append(r['hidden'].pop(0))
        out,ink=self.solve(dict(given=dict(F=f,R=r,U=u)))
        self.assertIsNone(ink)
        self.assertEqual(out['state'],'review')

    def test_pocket_at_intermediate_depth_hidden_in_front(self):
        f=dict(visible=rectangle(50,18),hidden=[((0,0),(12,18))])
        l=dict(visible=rectangle(24,18)+[((i,0),(i,18)) for i in (5,16)],hidden=[])
        u=dict(visible=rectangle(50,-24)+[((0,-5),(12,-5)),((12,-5),(12,-16)),
                                        ((12,-16),(0,-16))],hidden=[])
        out,ink=self.solve(dict(given=dict(F=f,L=l,U=u)))
        self.assertEqual(out['state'],'consistent_envelope')
        model=out['candidates']['1']
        self.assertEqual(model['discrepancy_mm'],0)
        self.assertEqual(model['cuts'][0]['span'],(-16,-5))
        self.assertIsNotNone(ink)

    def test_opposed_cuts_leave_web_interior_to_both_ends(self):
        f=dict(visible=border((0,0),(50,0),(50,32),(30,32),(0,8))
               +[((0,8),(30,8)),((30,8),(30,32))],hidden=[])
        l=dict(visible=rectangle(24,32)+[((0,8),(24,8)),((8,8),(8,32)),
                                         ((15,8),(15,32))],hidden=[])
        u=dict(visible=rectangle(50,-24)+[((30,0),(30,-24)),((0,-8),(30,-8)),
                                          ((0,-15),(30,-15))],hidden=[])
        out,ink=self.solve(dict(given=dict(F=f,L=l,U=u)))
        self.assertIsNotNone(ink)
        self.assertEqual(out['scope'],'extruded_cuts')
        self.assertEqual(out['state'],'consistent_envelope')
        model=out['candidates']['1']
        self.assertEqual(model['discrepancy_mm'],0)
        self.assertEqual(len(model['cuts']),2)
        # Equivalent side-face cuts can also leave the same web.
        self.assertEqual(len(model['views']['L']['visible']),7)
        self.assertFalse(model['views']['L']['hidden'])


class Strokes(TestCase):
    def test_slope_across_a_pocket_must_be_measured_to_remove_crease(self):
        from projected_pockets import _continue_slopes
        section=[(0,0),(42,0),(42,9),(14,9),(18,17),(10,17),(6,9),(0,9)]
        loop=[(6,9),(4.04,5),(1,5),(1,9)]
        t=dict(outline=section,lines=dict(visible=[((4.04,5),(10,17))]))
        self.assertEqual(_continue_slopes(t,loop,.1)[1],(4,5))
        t['lines']['visible']=[((4.04,5),(6,9)),((6,9),(10,17))]
        self.assertEqual(_continue_slopes(t,loop,.1)[1],(4.04,5))

    def test_unsplit_crossing_preserves_all_four_triangular_cells(self):
        from view_envelope import outline
        lines=rectangle(14,8)+[((0,0),(14,8)),((0,8),(14,0))]
        self.assertEqual(len(outline(lines,.01)),4)
        cells=outline(lines,.01,interior=True)
        self.assertEqual(len(cells),4)
        self.assertTrue(all((7,4) in t and len(t)==3 for t in cells))

    def test_displacement_only_when_unambiguous(self):
        a=dict(visible=[((0,8),(12,8))])
        b=[dict(a=(12,5),b=(0,5),visible=True)]
        result=discrepancy(a,b,.01)
        self.assertEqual(result['parallel_offsets'],[dict(source=0,model=0,distance=3)])
        self.assertEqual(result['length'],24)
        b.append(dict(a=(0,9),b=(12,9),visible=True))
        self.assertNotIn('parallel_offsets',discrepancy(a,b,.01))
