from math import pi, radians, sin, cos
from unittest import TestCase
from unittest.mock import patch
from dimension_evidence import check
from plate_register import read_groups
from turret_sw_centers import circular_selection, clear_radials, verify_radials, center_plan
import check_stack


def ring(name,t=0,d=4,z=6,n=4):
    centers={str(i):[30*cos(radians(t)+2*pi*i/n),30*sin(radians(t)+2*pi*i/n),z]
             for i in range(n)}
    return dict(name=name,diameter=d,centers=centers,inside=24,outside=80,count=n)


def spec(*parts):
    return dict(id='fixture',kind='plate_register',axis=[0,0,1],origin=[0,0,0],
                plates=list(parts),uniform=True)


def scan(row,aux=False):
    d=row['diameter']/2
    def face(j,x,y,r,inside=True):
        return dict(code=[4002,2*pi*r*5,[x-r,y-r,0,x+r,y+r,5]],rev=inside,
                    props=[x,y,0,0,0,1000,r],j=j)
    out=[face(i,*p[:2],d) for i,p in enumerate(row['centers'].values())]
    if aux:out.extend((face(11,0,0,12),face(12,0,0,40,False)))
    return out


class Register(TestCase):
    def test_diameter_mismatch_on_jig_is_not_a_mismatch_of_axes(self):
        a,b=ring('A',45,10),ring('B',45,4,28)
        a['pcd']=120
        b['pcd']=60
        row=check(spec(a,b))
        self.assertEqual(row['common_pcd_mm'],60)
        self.assertEqual(row['issues'],['A:marked_breakout:outside','A:pcd_conflict'])
        self.assertEqual(row['plates'][0]['marked_margin_mm']['outside'],-25)
        self.assertEqual(len(row['plates'][1]['registration']['pairs']),4)

    def test_rotational_aliases_are_not_an_alignment(self):
        a,b=ring('A'),ring('B',15)
        row=check(spec(a,b))
        self.assertNotIn('common_pcd_mm',row)
        self.assertEqual(row['issues'],['B:axis_mismatch'])
        reg=row['plates'][1]['registration']
        self.assertFalse(reg['pairs'])
        self.assertEqual(set(reg['rotation_candidates_deg']),{-15,75,165,-105})
        # A 90-degree relabelling is exactly the same set of holes.
        row=check(spec(a,ring('B',90)))
        self.assertEqual(row['issues'],[])
        self.assertEqual(row['plates'][1]['registration']['pairs']['0'],'3')

    def test_missing_extra_or_duplicate(self):
        a,b=ring('A'),ring('B')
        b['centers'].pop('1')
        row=check(spec(a,b))
        self.assertIn('B:count_conflict',row['issues'])
        self.assertIn('B:indexing_conflict',row['issues'])
        self.assertEqual(row['plates'][1]['registration']['reference_only'],['1'])
        b['centers']['3b']=b['centers']['3'][:]
        row=check(spec(a,b))
        self.assertIn('B:openings_overlap_or_touch',row['issues'])
        self.assertNotIn('3',row['plates'][1]['registration']['pairs'])
        b['centers']['3b']=[0,0,10]
        self.assertIn('B:not_one_pitch_circle',check(spec(a,b))['issues'])

    def test_tilted_axis_and_reversed_traversal(self):
        a,b=ring('A'),ring('B',z=32)
        for p in (a,b):
            for k,(x,y,z) in p['centers'].items():p['centers'][k]=[5+x,10+(y-z)*.5**.5,(y+z)*.5**.5]
        item=dict(spec(a,b),origin=[5,10,0],axis=[0,1,-1],zero=[1,0,0])
        result=check(item)
        self.assertEqual(result['issues'],[])
        self.assertEqual(result['plates'][1]['angles_deg']['1'],270)
        with self.assertRaises(ValueError):check(dict(item,zero=[0,1,0]))

    def test_pcd_is_never_a_selector(self):
        a,b=ring('plate',10),ring('work',10)
        faces={k['name']:scan(k,True) for k in (a,b)}
        for m in (a,b):del m['centers']
        a['pcd']=60
        self.assertFalse(read_groups(spec(a,b),faces)['issues'])
        faces['plate'].append(dict(j=30,props=[50,0,0,0,0,1000,2],rev=True,
                                   code=[4002,20*pi,[48,-2,0,52,2,5]]))
        result=read_groups(spec(a,b),faces)
        self.assertIn('plate:not_one_pitch_circle',result['issues'])
        a['seed']=[30*cos(radians(10)),30*sin(radians(10)),0]
        self.assertFalse(read_groups(spec(a,b),faces)['issues'])
        faces['plate'][1]['code'][1]*=.5
        with self.assertRaises(ValueError):read_groups(spec(a,b),faces)

    def test_no_confirmed_carrier_no_common_value(self):
        a,b=ring('A'),ring('B')
        faces={'A':scan(a),'B':scan(b,True)}
        for m in (a,b):del m['centers']
        job=dict(register=spec(a,b),models={'A':'A.step','B':'B.step'})
        with patch('step_preflight.geometry',lambda p:dict(faces=faces[p.stem])):
            row=check_stack.solve(job,'.')
            self.assertNotIn('common_pcd_mm',row)
            self.assertIn('A:confirm_common_axis',row['issues'])

    def test_inner_land_and_two_pcds(self):
        a,b=ring('A'),ring('B')
        b['pcd']=22
        self.assertIn('B:marked_breakout:inside',check(spec(a,b))['issues'])
        self.assertIn('B:measured_breakout:outside',check(spec(a,dict(b,outside=62)))['issues'])
        for bad in [dict(b,diameter=True),dict(b,count=0),dict(b,name='A')]:
            with self.assertRaises(ValueError):check(spec(a,bad))

class CircularMark(TestCase):
    def fixture(self):
        centers=ring('f',45)['centers']
        geo={}
        for k,p in centers.items():
            x,y,z=p
            geo[int(k)]=[k,'c',x,y,6.,360.,z,[x+3,y,z],[x+3,y,z],p]
        geo[4]=[4,'c',0.,0.,20.,360.,0.,[10,0,0],[10,0,0],[0,0,0]]
        return geo,dict(center=[0,0],diameter=60.,members=[3,1,0,2],even=True)

    def test_prevent_crossing_selection_without_reordering_ids(self):
        g,p=self.fixture()
        row,=center_plan('view',g,[],[p])
        self.assertEqual(row['connect'],14)
        ordered=circular_selection(row)
        self.assertEqual([(j-i)%4 for i,j in zip(ordered,ordered[1:])],[1]*3)
        self.assertEqual(row['ix'],[3,1,0,2])
        self.assertEqual(ordered,circular_selection(row))
        row['members'][0]['p']=row['members'][2]['p']
        with self.assertRaises(ValueError):circular_selection(row)

    def test_do_not_connect_extra_bores_different_diameters_and_ribs(self):
        for changed in (['line','l'], [7,'c',10,10,9,360.]):
            g,p=self.fixture()
            g[9]=changed
            row,=center_plan('v',g,[],[p])
            self.assertEqual(row['connect'],10)
        g,p=self.fixture()
        g[0][4]=5.
        self.assertFalse(clear_radials(g,p['members'],p['center'],60.))
        p['even']=False
        row,=center_plan('v',g,[],[p])
        self.assertEqual(row['connect'],10)

    def test_must_show_each_radial_segment(self):
        g,p=self.fixture()
        row,=center_plan('view',g,[],[p])
        segs=[[5*u,5*v,13*u,13*v] for u in (-1,1) for v in (-1,1)]
        verify_radials(dict(radials=segs),row)
        for bad in (segs[1:],segs[1:]+[[0,0,-1,-1]],segs[1:]+[[-5,-5,-12,-13]]):
            with self.assertRaises(ValueError):verify_radials(dict(radials=bad),row)
