"""Nominal envelope checks for a synthetic ring with three plain holes."""
from math import pi
from unittest import TestCase
from unittest.mock import patch

from annular_plate import annulus, audit_sizes, dimensions


def part():
    faces = [dict(j=i, code=[4001,0,[-50,-50,z,50,50,z]], props=[0,0,sign])
             for i,z,sign in [(0,12,1),(1,0,-1)]]
    for j,x,y,r in [(2,0,0,50),(3,0,0,19),(4,32,0,3),(5,0,32,3),(6,-32,0,3)]:
        faces.append(dict(j=j, rev=j!=2, props=[x,y,0,0,0,1,r],
                          code=[4002,2*pi*r*12,[x-r,y-r,0,x+r,y+r,12]]))
    return dict(faces=faces,wizards=[dict(type='SketchHole',EndCondition=1,codes=[j])
                                     for j in (4,5,6)])


class AnnularTests(TestCase):
    def test_round_plate_and_edge_on_view(self):
        body = annulus(part()['faces'], [4,5,6])
        geo = dict(F={0:[0,'c',80,90,100,360],1:[1,'c',80,90,38,360]},
                   R={0:[0,'c',150,90,100,360],1:[1,'c',156,90,100,360]})
        adj = dict(F={0:[0,2],1:[0,3]},R={0:[0,2],1:[1,2]})
        views = {k:dict(type=7,scale=.5) for k in geo}
        plan = list(dimensions(body,'F',0,geo,adj,views,[]))
        self.assertEqual([(k,t[0][0],t[0][3]) for k,_,t in plan],
                         [('F','d',100),('F','d',38),('R','h',12)])
        adj['R'][1] = [1,3]
        self.assertEqual(len(list(dimensions(body,'F',0,geo,adj,views,[]))),2)

    def test_eccentric_partial_and_stepped_are_out_of_scope(self):
        for mode in ('offset','partial','step'):
            faces = part()['faces']
            if mode=='offset':
                faces[3]['props'][0] = 1
            elif mode=='partial':
                faces[2]['code'][1] /= 2
            else:
                faces.append(dict(j=7,code=[4003]))
            self.assertIsNone(annulus(faces,[4,5,6]))

    def test_a_number_alone_cannot_certify_a_size(self):
        def dim(kind,value,*ids):
            return dict(visible=1,kind=4,dimension=dict(type=kind,value=value),objects=list(ids))
        marks = dict(outer=dim(6,.1,0),inner=dim(6,.038,1),thick=dim(2,.012,0,2))
        geometry = [dict(adj={'V':{'0':[2,0],'1':[3,0],'2':[2,1]}})]
        def missing():
            policy = dict(items={'V':dict(ann=marks)})
            return [s['role'] for s in audit_sizes(part(),policy,geometry) if not s['matches']]
        self.assertEqual(missing(),[])
        marks['outer']['visible'] = 0
        marks['inner']['objects'] = [0]
        marks['thick']['objects'] = [0,1]
        self.assertEqual(missing(),['outside','inside','thickness'])
        marks.clear()
        self.assertEqual(missing(),['outside','inside','thickness'])

    def test_three_unverified_sizes_reach_the_final_issues(self):
        import drawing_review
        evidence = dict(part=part(), reference={'A':dict(views={'front':{}},ann={'front':[]})},
                        policy=dict(items={'front':dict(ann={})}),
                        geometry=[dict(views={'front':{}},adj={'front':{}})])
        holes = dict(missing=[],duplicates=[],merges=[],pitch_circles=[],callouts=[])
        faces = dict(conflicts=[],duplicates=[],issues=[],checks={})
        with patch.object(drawing_review.turret_bore_policy,'compare',return_value=holes), \
                patch.object(drawing_review.turret_face_policy,'audit',return_value=faces):
            report = drawing_review.audit_drawing(evidence)
        self.assertFalse(report['scope']['whole_drawing'])
        self.assertEqual([i['detail']['mm'] for i in report['issues']],[100,38,12])

    def test_unconfirmed_datums_do_not_imply_shoulder_geometry(self):
        from turret_fixture import from_geometry
        empty = dict(frame=None,C_candidates=[],B_opposite=[],pads=[],
                     ambiguities=['no_verified_four_pad_pattern'])
        with patch('turret_datums.infer',return_value=empty):
            flange = from_geometry(part())
            other = from_geometry(dict(faces=[],wizards=[]))
        self.assertFalse(flange['complete'])
        self.assertIn('定心要素',flange['reason'])
        self.assertNotIn('内挡肩',flange['reason'])
        self.assertIn('定位基准',other['reason'])
        self.assertNotIn('定心要素',other['reason'])
