"""Exercise true side-on rims, the two arrow directions and native line evidence."""
from copy import deepcopy
from math import pi, sqrt
from types import SimpleNamespace as NS
from unittest import TestCase, skipUnless

from process_radius_candidates import candidates
from process_radius_space import _room, _overlap, distribute
from process_sheet_space import Paper
from process_radius_restore import recoverable
from process_rough_radii import evaluate
from projection_rims import segments
from turret_scan import _geometry, _projector
from rough_profile_cases import twin
from test_process_radius_candidates import drawing, METRICS
from test_process_radius_space import sheet, np
from test_process_rough_radii import checked_case


def rim(view,x,r,sweep=pi,start=(1,0),end=(-1,0)):
    at=lambda p:[x*.001,r*p[0]*.001,r*p[1]*.001]
    edge=NS(GetCurve=NS(Identity=3002,CircleParams=[x*.001,0,0,1,0,0,r*.001]),
            GetCurveParams3=NS(UMinValue=0.,UMaxValue=sweep,StartPoint=at(start),EndPoint=at(end)))
    return _geometry(9,edge,_projector(view['mat']),lambda z:z,lambda pt:[q*1000 for q in pt])


def reverse_arrow(job,extra=4.45):
    q=job['display']['example']
    q['arrow']=1
    a=q['dd']['arrows'][0]
    a[3:5]=[-w for w in a[3:5]]
    p=job['expected'][0]
    tip=p['tip']
    end=[x+extra*d for x,d in zip(tip,a[3:5])]
    p.update(arrow_side=1,tail=end)
    q['dd']['segs'].append(tip+[0]+end+[0])
    job['proof']['records'][0]['lines'].insert(0,[end,tip])
    return job


class ProjectedRims(TestCase):
    def test_turned_semicircle_is_a_line_at_both_sheet_orientations(self):
        for vertical,expected in [(True,[90.,127.,110.,127.]),(False,[107.,110.,107.,130.])]:
            scene=drawing(scale=.5,vertical=vertical)
            g=rim(scene['layout']['B'],14,20)
            self.assertEqual(g[10],'projected')
            self.assertEqual(g[9],[14,0,0])
            s,=segments(g[2:4],g[4]*.25,g[11])
            for a,b in zip(s,expected):
                self.assertAlmostEqual(a,b)
            scene['geometry']['B'][9]=g
            shape=candidates(twin(),scene,'B')
            self.assertIn((s[:2],s[2:]),shape['contour'])

    def test_quarter_turn_does_not_extend_across_axis(self):
        g=rim(drawing()['layout']['B'],8,20,pi/2,end=(0,1))
        s,=segments(g[2:4],20,g[11])
        self.assertEqual(s,(108.,120.,108.,140.))
        self.assertFalse(_overlap([106.,112.],[110.,112.],.5,[(s[:2],s[2:])]))

    def test_front_circle_has_no_side_on_frame(self):
        edge=NS(GetCurve=NS(Identity=3002,CircleParams=[0,0,0,0,0,1,.01]),
                GetCurveParams3=NS(UMinValue=0.,UMaxValue=pi,StartPoint=[.01,0,0],EndPoint=[-.01,0,0]))
        row=_geometry(6,edge,_projector(drawing()['layout']['B']['mat']),lambda x:x,list)
        self.assertEqual(len(row),10)

    def test_closed_ring_crosses_at_same_projected_depth_as_a_rim(self):
        j=reverse_arrow(checked_case())
        self.assertTrue(evaluate(j)['complete'])
        scene=j['scene']
        g=rim(scene['layout']['B'],14,29,2*pi,(0,1),(0,1))
        scene['geometry']['B'][9]=g
        del j['expected']
        v=evaluate(j)
        self.assertFalse(v['complete'])
        self.assertIn('轮廓',v['checkpoints'][0]['detail'])
        self.assertEqual(v['checkpoints'][0]['name'],'A')

    def test_only_new_visible_edge_on_the_leader_side_matters(self):
        j=checked_case()
        g=rim(j['scene']['layout']['B'],14,29)
        j['scene']['geometry']['B'][9]=g
        self.assertTrue(evaluate(j)['complete'])
        g=rim(j['scene']['layout']['B'],11.1,24)
        j['scene']['geometry']['B'][9]=g
        self.assertFalse(evaluate(j)['complete'])


class NativeHeads(TestCase):
    def test_short_stroke_entirely_inside_a_filled_head(self):
        self.assertTrue(_overlap((0,0),(4,0),.5,[((3,.1),(3.1,.1))]))
        self.assertFalse(_overlap((0,0),(4,0),.5,[((3,.4),(3.1,.4))]))

    def test_tail_contact_after_base_and_clear_shoulder(self):
        line=[((4.25,-3.),(4.25,.01))]
        self.assertIsNone(_room((0,0),(1,0),1,METRICS,line))
        self.assertEqual(_room((0,0),(1,0),0,METRICS,line),[-4.,0.])
        self.assertEqual(_room((0,0),(1,0),1,METRICS,[]),[4.5,0.])

    def test_tail_not_present_with_inward_style(self):
        job=checked_case()
        result=evaluate(job)
        row,=result['verified']
        self.assertEqual(row['arrow_side'],0)
        self.assertAlmostEqual(row['tail'][0],112-sqrt(2),places=4)
        job['display']['example']['arrow']=1
        self.assertFalse(evaluate(job)['complete'])

    def test_outer_tail_must_match_style_side_and_actual_display(self):
        for mode in ('pass','automatic','plan','length','leg','missing','attribute'):
            with self.subTest(mode=mode):
                job=reverse_arrow(checked_case(),4.6 if mode=='length' else 4.45)
                one,=job['expected']
                r=job['display']['example']
                if mode=='plan':one['arrow_side']=0
                if mode=='leg':job['proof']['records'][0]['lines'][0][0]=[112.,120.]
                if mode=='missing':r['dd']['segs'].pop()
                if mode=='automatic':r['arrow']=3
                if mode=='attribute':r['arrow']=0
                ans=evaluate(job)
                self.assertEqual(ans['complete'],mode in ('pass','automatic'),ans['checkpoints'])

    @skipUnless(np is not None,'numpy needed for native occupancy')
    def test_layout_reverses_when_the_preferred_section_arrow_hits_a_rim(self):
        scene=drawing()
        data=candidates(twin(),scene,'B')
        # Test just the planner. Force a section preference on a fixed upper quadrant.
        # All outer tails must cross the shoulder, all inner heads remain clear.
        data['section']=True
        data['options'][6]=[]
        data['options'][2]=[p for p in data['options'][2] if p['side']==1]
        data['contour'].append(((114.,120.),(114.,149.)))
        ink=Paper(sheet(),[0,0,240,180],[5,5,235,175])
        plan=distribute(data,scene,'B',ink)
        self.assertTrue(plan['complete'])
        row,=plan['placements']
        self.assertEqual(row['arrow_side'],0)
        self.assertEqual(row['display'],'2-R2')


def restoration():
    job=checked_case()
    screen=job['scene']
    screen['geometry']['B'][9]=rim(screen['layout']['B'],14,29)
    aim,=deepcopy(job['expected'])
    aim.update(arrow_side=0,elbow=[106.,148.],prefix='2-',
               tail=[112-sqrt(2),142+sqrt(2)])
    fail=reverse_arrow(job)
    fail['expected']=[aim]
    bad=evaluate(fail)
    return dict(complete=bad['complete'],checks={'radii':bad},
                checkpoints=[dict(p,step='radii') for p in bad['checkpoints']]),[aim]


class Recovery(TestCase):
    def test_contact_is_not_a_missing_radius(self):
        result,expected=restoration()
        q,=result['checkpoints']
        self.assertEqual((q['kind'],q['obstacle']),('radius_arrow','outline'))
        self.assertEqual(q['members'],[2,6])
        self.assertEqual(q['segment'],[[114.,91.],[114.,149.]])
        self.assertEqual(result['checks']['radii']['physical_count'],0)
        pair,=recoverable(result,expected)
        self.assertEqual(pair,(q,expected[0]))

    def test_no_implicit_authority_to_change_a_different_arrow(self):
        result,expected=restoration()
        self.assertFalse(recoverable(result,None))
        result['checkpoints'][0]['kind']='radius_direction'
        self.assertFalse(recoverable(result,expected))

    def test_an_unrelated_issue_or_a_modified_plan_stays_visible(self):
        for value in ('unrelated','wrong_view','no_room','prefix','tail','tip','elbow','face',
                      'side','arrow','missing','duplicate','unconfirmed','position'):
            with self.subTest(value=value):
                reply,targets=restoration()
                aim,=targets
                issue,=reply['checkpoints']
                if value=='unrelated':reply['checkpoints'].append(dict(step='linear',kind='dimension'))
                if value=='wrong_view':issue['view']='another'
                if value=='no_room':issue['opposite_end']=None
                if value=='prefix':aim['prefix']=''
                if value in ('tail','tip','position','elbow'):aim[value][0]+=.03
                if value=='face':aim['face']=6
                if value=='side':aim['side']=-1
                if value=='arrow':aim['arrow_side']=1
                if value=='missing':aim.pop('tail')
                if value=='duplicate':targets.append(deepcopy(aim))
                if value=='unconfirmed':reply['checks']['linear']={'complete':False}
                self.assertFalse(recoverable(reply,targets))
