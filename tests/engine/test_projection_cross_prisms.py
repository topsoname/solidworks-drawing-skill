import unittest
import json
from copy import deepcopy
try:
    from OCP.gp import gp_Trsf,gp_Ax1,gp_Vec,gp_Pnt,gp_Dir
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Fuse
except ImportError:gp_Pnt=None
from view_envelope import _extrude,_single,prepare,projection
from projection_cross_prisms import find
from step_sight import _encode_edges
from recover_views import solve


def piece(flat=False,reverse=False):
    # Physical construction in a fixed frame, independent of the inverse solver.
    box=[(0,86),(0,72),(0,60)]
    path=[(0,0),(72,0),(72,14),(49,42)]
    if flat:path.append((34,42))
    path.append((0,6))
    base=_extrude('R',path,box,limits=(0,86))
    side=_extrude('F',[(0,0),(86,0),(56,60),(0,60)],box)
    block=BRepAlgoAPI_Common(base,side).Shape()
    roof=[(0,24),(74,24),(56,60)]
    if flat:roof.append((31,60))
    slab=_extrude('F',roof,box,limits=(0,72))
    join=BRepAlgoAPI_Fuse(block,slab)
    join.SimplifyResult()
    solid=_single(join.Shape())
    if reverse:
        tr=gp_Trsf()
        tr.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(0,1,0)),1.5707963267948966)
        tr.SetTranslationPart(gp_Vec(-124,190,-80))
        solid=BRepBuilderAPI_Transform(solid,tr,False).Shape()
    return _encode_edges(solid)


def lines(body,v):
    ink=projection(body,v)
    return {k:[[e['a'],e['b']] for e in ink if e['visible']==(k=='visible')] for k in ['visible','hidden']}


@unittest.skipUnless(gp_Pnt,'OCP')
class IntersectingSections(unittest.TestCase):
    def test_two_inputs_reconstruct_the_missing_view(self):
        for flat in (True,False):
            body=piece(flat)
            q=dict(given={v:lines(body,v) for v in ['R','U']},output=['F'],
                   method='third',drafts={'F':{'independent':lines(body,'F')}})
            data,svg=solve(json.loads(json.dumps(q)),orthographic=True)
            self.assertEqual(data['scope'],'crossing_prisms')
            self.assertEqual(data['state'],'consistent_envelope')
            self.assertFalse(data['complete'])
            self.assertIn('<svg',svg)
            row=data['candidates']['1']
            self.assertEqual(set(row['proof']['verified_views']),{'R','U'})
            self.assertEqual(row['discrepancy_mm'],0)
            ink=row['views']['F']
            self.assertEqual(len(ink['hidden']),1)
            self.assertAlmostEqual(ink['hidden'][0][0][1],14)
            self.assertAlmostEqual(ink['hidden'][0][1][1],14)
            self.assertEqual(data['drafts']['F']['match'],'independent')

    def test_axis_permutation_and_translation(self):
        body=piece(True,True)
        given={v:lines(body,v) for v in ['D','R']}
        rows,_=prepare(given,.001)
        candidate,=list(find(rows,.001))
        from view_envelope import check
        all_rows,_=prepare(dict(given,B=lines(body,'B')),.001)
        self.assertEqual(check(candidate['body'],all_rows,.001)['B']['length'],0)

    def test_no_inference_from_incomplete_or_wrong_visibility(self):
        body=piece()
        given={v:lines(body,v) for v in ['R','U']}
        rows,_=prepare(given,.001)
        self.assertEqual(len(list(find(rows,.001))),1)
        bad=deepcopy(rows)
        del bad['U']['lines']['hidden']
        self.assertFalse(list(find(bad,.001)))
        seen=rows['R']['lines']
        seen['visible'].append(seen['hidden'].pop())
        self.assertFalse(list(find(rows,.001)))
