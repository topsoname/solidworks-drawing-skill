from itertools import combinations
import unittest
from dimension_evidence import check
from opening_views import _bounds
try:
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
except ImportError:gp_Pnt=None


def trace(name,c,d,z=(.3,7.3),dia=False):
    return dict(id=name,center=c,span=d,z=list(z),diameter=dia)


def spec(**options):
    return dict(dict(id='plate',kind='opening_views',complete=True,profiles=['circle','slot'],
                front=[trace('left',-17,9),trace('right',17,9)],side=[trace('both',1,6,dia=True)]),**options)


class OrthogonalEvidence(unittest.TestCase):
    def test_side_coincidence_and_end_distance(self):
        row=check(spec())
        self.assertEqual(row['issues'],[])
        self.assertEqual(row['cover_count_bounds'],[2,2])
        a,b=row['required']
        self.assertEqual(a['centers_mm'],[[-18.5,1],[-15.5,1]])
        self.assertEqual(b['end_pitch_mm'],3)
        self.assertEqual(a['side'],b['side'])
        self.assertEqual(a['diameter_mm'],6)
        self.assertEqual(a['overall_mm'],9)

    def test_shared_front_and_backwards_interval(self):
        row=check(spec(front=[trace('one',0,4,dia=True),trace('copy',0,4,[7.3,.3])],
                    side=[trace('a',-11,9),trace('b',10,4)]))
        a,b=row['required']
        self.assertEqual(a['axis'],'y')
        self.assertEqual(a['front'],['copy','one'])
        self.assertEqual(b['profile'],'circle')
        self.assertEqual(len(b['centers_mm']),1)

    def test_no_guessed_family_or_complete_coverage(self):
        for params in [spec(complete=False),spec()]:
            if params['complete']:del params['profiles']
            row=check(params)
            self.assertTrue(row['issues'])
            self.assertFalse(row['required'])
            self.assertEqual(len(row['possible']),2)

    def test_different_levels_or_diameter(self):
        for bad in [spec(side=[trace('s',0,6,[1,7])]),spec(profiles=['circle']),
                    spec(front=[trace('f',2,9,dia=True)])]:
            row=check(bad)
            self.assertIn('unpaired_projected_walls',row['issues'])
            self.assertFalse(row['required'])

    def test_count_does_not_locate_four_corners(self):
        sides=[trace('a',-20,6),trace('b',20,6)]
        row=check(spec(side=sides,count=2))
        self.assertEqual(row['cover_count_bounds'],[2,4])
        self.assertEqual(len(row['possible']),4)
        self.assertFalse(row['required'])
        self.assertIn('ambiguous_opening_pairing',row['issues'])
        self.assertEqual(len(check(spec(side=sides,count=4))['required']),4)
        self.assertIn('projection_count_conflict',check(spec(side=sides,count=1))['issues'])

    def test_prune_edge_using_independent_count(self):
        item=spec(front=[trace('a',0,6,dia=True),trace('b',20,10,dia=True)],
                  side=[trace('c',20,6),trace('d',0,10)])
        self.assertEqual(len(check(item)['possible']),1)
        row=check(dict(item,count=2))
        self.assertFalse(row['issues'])
        self.assertEqual([r['center_mm'] for r in row['required']],[[0,20],[20,0]])

    def test_touching_profiles_are_not_independent_openings(self):
        row=check(spec(front=[trace('a',0,9),trace('b',9,9)]))
        self.assertFalse(row['required'])
        self.assertIn('intersecting_opening_profiles',row['issues'])

    def test_wrong_axis_not_fixed_by_same_centers(self):
        measured=[dict(id=str(c),center=[c,1],z=[7.3,.3],diameter=6,axis='x',end_pitch=3)
                  for c in [-17,17]]
        self.assertFalse(check(spec(observed=measured))['issues'])
        measured[1]['axis']='y'
        row=check(spec(observed=measured))
        self.assertEqual(row['unexpected'],['17'])
        self.assertEqual(len(row['missing']),1)
        self.assertIn('opening_inventory_mismatch',row['issues'])

    def test_invalid(self):
        for bad in [dict(count=True),dict(complete=1),dict(profiles=['unknown']),dict(side=[]),
                    dict(front=[trace('a',0,1),trace('a',0,2)]),dict(front=[trace('a',0,0)]),
                    dict(side=[trace('a',1,4,[0,0])]),dict(observed=[dict(id='s')])]:
            with self.assertRaises(ValueError):check(spec(**bad))

    def test_count_bounds_against_all_small_covers(self):
        grid=[(i,j) for i in range(2) for j in range(3)]
        for n in range(3,7):
            for edges in combinations(grid,n):
                covers=[set(group) for k in range(3,n+1) for group in combinations(edges,k)
                        if len({i for i,j in group})==2 and len({j for i,j in group})==3]
                for skip,must in [(None,None)]+[(e,None) for e in edges]+[(None,e) for e in edges]:
                    sizes=[len(g) for g in covers if skip not in g and (must is None or must in g)]
                    expected=(min(sizes),max(sizes)) if sizes else None
                    self.assertEqual(_bounds(2,3,edges,skip,must),expected)


@unittest.skipUnless(gp_Pnt,'OCP')
class OpeningModels(unittest.TestCase):
    def plate(self,circles=False):
        from step_preflight import solid_geometry
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        def box(a,b):
            return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()
        def bore(x):
            axis=gp_Ax2(gp_Pnt(x,1,-1),gp_Dir(0,0,1))
            return BRepPrimAPI_MakeCylinder(axis,3,10).Shape()
        s=box([-28,-10,.3],[28,10,7.3])
        for x in [-17,17]:
            if circles:tool=bore(x)
            else:
                tool=box([x-1.5,-2,-1],[x+1.5,4,9])
                for d in [-1.5,1.5]:
                    f=BRepAlgoAPI_Fuse(tool,bore(x+d))
                    f.SimplifyResult()
                    tool=f.Shape()
            op=BRepAlgoAPI_Cut(s,tool)
            op.SimplifyResult()
            s=TopExp_Explorer(op.Shape(),TopAbs_SOLID).Current()
        p=GProp_GProps()
        BRepGProp.VolumeProperties_s(s,p,True)
        return solid_geometry(s,'mm',p.Mass())

    def test_same_axis_and_width_are_not_sufficient(self):
        from opening_model import inspect_model
        m=self.plate()
        self.assertEqual(inspect_model(spec(),m)['issues'],[])
        rev=spec()
        rev['front'],rev['side']=rev['side'],rev['front']
        self.assertEqual(inspect_model(rev,m,'yxz')['issues'],[])
        row=inspect_model(spec(),self.plate(True))
        self.assertIn('opening_inventory_mismatch',row['issues'])
        self.assertEqual(len(row['missing']),2)
        self.assertEqual(len(row['unexpected']),2)
        with self.assertRaises(ValueError):inspect_model(spec(observed=[]),m)
