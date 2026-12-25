import unittest
from copy import deepcopy
from math import pi, radians, sin, cos
from types import SimpleNamespace
from turret_compact import projected_members
from turret_sw_centers import (center_plan, verify_plans, verify_angles,
                               angle_arms, section_axes, axis_delta, radial_sector, pair_connected,
                               verify_axis, resolve_center_references)


def edge(i,x,y,z=4.,d=8.):
    pt=[x+d/2,y,z]
    return [i,'c',x,y,d,360.,z,pt,pt,[x,y,z]]


def opening(i):
    return dict(id=i+100,edge=i,pattern=False)


def group(ids,line):
    return dict(members=ids,line=line)


META=dict(n='Test',loc=(0.,0.),angle=0.,mat=[0.]*12+[1.])


class CenterTests(unittest.TestCase):
    def test_late_native_type_requires_unique_3d_member_outside_the_view_sketch(self):
        segment=['sketch',0,False,[5.,30.,7.],[15.,30.,7.]]
        def read(points,sketch=()):
            mark=dict(kind=13,native_center=dict(positions=points))
            dim=dict(kind=4,targets=[segment],dimension=dict(type=2))
            resolve_center_references([mark,dim],sketch)
            return dim.get('center_reference',False)
        p=[10.,30.,7.]
        self.assertTrue(read([p]))
        self.assertFalse(read([[10.,30.,8.]]))
        self.assertFalse(read([p,p]))
        self.assertFalse(read([p],[segment]))

    def test_same_paper_circle_must_match_actual_entrance_and_depth(self):
        entry=dict(face=10,entry_face=12,normal=(0,0,1),entry=(0,0,4.),diameter=8.)
        view=SimpleNamespace(meta={},a=[1,0,0,0,1,0,0,0,1],scale=1.,
                             edges={1:edge(1,0,0,-4.),2:edge(2,0,0,4.)},adj={1:[12],2:[12]},
                             paper=lambda p:p,project=lambda p:p)
        def exposed():
            return projected_members(dict(holes=[entry]),[dict(view='F',members=[10])],dict(F=view))
        self.assertEqual(exposed()['F'][0]['edge'],2)
        view.adj[2]=[9]
        self.assertEqual(exposed(),{})
        self.assertEqual(center_plan('F',view.edges,[group([1,2],(-1,0,1,0))],[],[]),[])

    def test_vertical_connector_can_be_one_merged_or_two_facing_native_arms(self):
        points=[(20.,5.),(20.,25.)]
        self.assertTrue(pair_connected(points,[(20.,9.,20.,21.)]))
        self.assertTrue(pair_connected(points,[(20.,9.,20.,15.),(20.,21.,20.,15.)]))
        self.assertFalse(pair_connected(points,[(20.,9.,20.,13.),(20.,17.,20.,21.)]))
        self.assertFalse(pair_connected(points,[(21.,9.,21.,21.)]))
        self.assertFalse(pair_connected(points,[(20.,9.,20.,15.),(20.,10.,20.,15.)]))

    def test_intersections_are_one_native_grid(self):
        geo={i:edge(i,x,y)for i,(x,y) in enumerate(((0,0),(20,0),(0,25),(20,25)))}
        groups=[group([0,1],(-5,0,25,0)),group([0,2],(0,-5,0,30)),
                group([2,3],(-5,25,25,25))]
        plans=center_plan('V',geo,groups,[])
        self.assertEqual(len(plans),1)
        self.assertEqual(plans[0]['kind'],3)
        self.assertCountEqual(plans[0]['ix'],[0,1,2,3])

    def test_back_projection_not_selected_and_same_depth_required(self):
        geo={0:edge(0,0,0),1:edge(1,20,0,7.),2:edge(2,90,0,7.)}
        line=group([0,1,2],(-5,0,95,0))
        with self.assertRaisesRegex(ValueError,'distinct entry planes'):
            center_plan('V',geo,[line],[])
        plans=center_plan('V',geo,[line],[],[opening(0)])
        self.assertEqual([q['ix'] for q in plans],[[0]])
        self.assertEqual(plans[0]['kind'],2)

    def test_staggered_pair_is_not_a_chain(self):
        geo={0:edge(0,0,0),1:edge(1,40,9)}
        line=dict(members=[100,101],operation=['tap'],line=(0.,0.,40.,9.))
        plans=center_plan('V',geo,[line],[],[opening(0),opening(1)])
        self.assertEqual([x['kind'] for x in plans],[2,2])

    def test_pitch_wins_over_line_and_outer_cross_comes_first(self):
        geo={i:edge(i,r*cos(t),r*sin(t)) for i,(r,t) in enumerate(
              [(r,t) for r in (15.,35.) for t in (0.,pi/2,pi,1.5*pi)])}
        patterns=[dict(center=[0.,0.],diameter=d,members=ids)
                  for d,ids in ((30.,[0,1,2,3]),(70.,[4,5,6,7]))]
        plans=center_plan('V',geo,[group([0,2],[-15,0,15,0])],patterns)
        self.assertEqual([(z['diameter'],z['connect'])for z in plans],[(70.,10),(30.,2)])

    def pair(self):
        g={0:edge(0,25.,0.),1:edge(1,0.,25.),2:edge(2,0.,0.,d=18.)}
        p=dict(center=[0.,0.],diameter=50.,members=[0,1],
               ring=dict(center=[0.,0.,4.],normal=[0.,0.,1.]))
        return g,p

    def test_supported_pair_uses_bore_not_the_outer_disc(self):
        g,p=self.pair()
        g[3]=edge(3,0.,0.,d=82.)
        p['ring']['support']=[18]
        p['bore_edges']=[2]
        self.assertEqual(center_plan('V',g,[],[p])[0]['anchor'],2)
        del g[2]
        with self.assertRaisesRegex(ValueError,'verified bore'):
            center_plan('V',g,[],[p])

    def test_two_openings_need_verified_axis(self):
        g,p=self.pair()
        spec=center_plan('V',g,[],[p])
        self.assertEqual([t['kind']for t in spec],[2,2])
        self.assertEqual(spec[0]['anchor'],2)
        g[2][9][1]+=.2
        with self.assertRaisesRegex(ValueError,'verified bore'):
            center_plan('V',g,[],[p])
        g[1][9][2]+=2.
        with self.assertRaisesRegex(ValueError,'pitch plane'):
            center_plan('V',g,[],[p])

    def record(self,z):
        members=z['members']
        info=dict(style=z['kind'],positions=[m['xyz'][:]for m in members],connections=z['connect'])
        return dict(kind=13,view='Test',name=z['name'],native_center=info,
                    targets=[['edge',['circle',m['xyz'][:],[0,0,1],m['d']/2]] for m in members])

    def test_pair_cannot_pass_with_unconstrained_circle_or_same_projection(self):
        g,p=self.pair()
        plans=center_plan('V',g,[],[p])
        for i,z in enumerate(plans):
            z['name']='C'+str(i)
        plans[0]['dimension']='D1'
        dim=dict(view='Test',name='D1',kind=4,dimension=dict(type=6,value=.05),
                 targets=[['sketch',1,True,None,None,[0.,0.,0.],25.]],pitch_constraints=[9,10])
        proof=dict(records=[dim],auxiliary=[self.record(z)for z in plans])
        self.assertEqual(verify_plans(proof,{'V':META},plans),2)
        wrong=deepcopy(proof)
        wrong['auxiliary'][0]['targets'][0][1][1][2]=2.
        with self.assertRaisesRegex(ValueError,'ambiguous native opening'):
            verify_plans(wrong,{'V':META},plans)
        dim['pitch_constraints']=[9]
        with self.assertRaisesRegex(ValueError,'pitch diameter'):
            verify_plans(proof,{'V':META},plans)

    def test_section_axis_only_from_measured_parallel_walls(self):
        g={1:[1,'l',20,0,0,0],2:[2,'l',1,6,23,6]}
        t=dict(kind='diameter',edges=[1,2],value=12.)
        rows=list(section_axes('S',g,[dict(tasks=[t,t])],.5))
        self.assertEqual(len(rows),1)
        self.assertLess(axis_delta(rows[0]['axis'],[(2,3),(15,3)]),.0001)
        g[2][5]=7.
        self.assertFalse(list(section_axes('S',g,[dict(tasks=[t])],.5)))

    def test_section_can_trim_only_overrun_at_step(self):
        walls=[[[0,0,2],[25,0,2]],[[0,5,2],[25,5,2]]]
        spec=dict(walls=walls,axis=((0,2.5),(25,2.5)))
        record=dict(native_center=dict(axis=[[0,2.5],[27,2.5]]),
                    targets=[['edge',['line',*deepcopy(wall[::-1])]] for wall in walls[::-1]])
        verify_axis(record,spec)
        record['native_center']['axis'][0][0]=1.
        with self.assertRaisesRegex(ValueError,'measured span'):
            verify_axis(record,spec)
        record['native_center']['axis'][0][0]=0.
        record['targets'][0][1][1][2]=3.
        with self.assertRaisesRegex(ValueError,'bore-wall reference'):
            verify_axis(record,spec)

    def test_select_the_actual_radial_arm_and_visible_circle_sector(self):
        geo={9:edge(9,0,20)}
        seg=[('wrong',((0.,38.),(0.,42.))),('right',((0.,18.),(0.,22.))),
             ('axis',((-31.,0.),(31.,0.)))]
        z=dict(edges=(None,9),c=(0.,0.),start=0.,span=pi/2)
        self.assertEqual(angle_arms(seg,geo,z),['axis','right'])
        with self.assertRaisesRegex(ValueError,'matching radial'):
            angle_arms(seg[::2],geo,z)
        arcs=[('east',((8.,-6.),(8.,6.),(0.,0.),10.)),
              ('west',((-8.,-6.),(-8.,6.),(0.,0.),10.))]
        self.assertEqual(radial_sector(arcs,(0.,0.),10.,(40.,0.)),'east')

    def test_angle_rebuild_rejects_same_value_at_wrong_ray(self):
        plan=dict(k='A',name='d',center=(2.,3.),start=radians(-10),span=radians(20))
        row=dict(view='Test',name='d',kind=4,dimension=dict(type=3,value=radians(20)),
                 targets=[['sketch',0,False]]*2,center_reference=True,
                 sector=dict(center=(2.,3.),start=radians(350),span=radians(20)))
        self.assertEqual(verify_angles(dict(records=[row]),dict(A=META),[plan]),1)
        row['sector']['start']+=pi
        with self.assertRaisesRegex(ValueError,'angular references'):
            verify_angles(dict(records=[row]),dict(A=META),[plan])


if __name__=='__main__':
    unittest.main()
