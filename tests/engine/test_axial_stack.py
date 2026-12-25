from unittest import TestCase,skipUnless
from itertools import product
import math
from dimension_evidence import check
import review_plan
import check_stack
from axial_verify import verify
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeRevol
    from OCP.gp import gp_Pnt,gp_Ax1,gp_Dir
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Plane
except ImportError:BRepPrimAPI_MakeBox=None


def link(k,a,b,**opts):
    return dict(id=k,a=a.split('.'),b=b.split('.'),**(opts or {'gap':0}))


def stack(*relations,**parts):
    return dict(id='station',kind='axial_stack',anchor=['A',0],parts=parts,relations=list(relations))


def two(**options):
    return stack(link('seat','A.top','B.base',**options),A=dict(top=3),B=dict(base=0))


class Stations(TestCase):
    def test_limits_are_joint_and_do_not_locate_the_float(self):
        s=stack(link('slide','A.mark','B.origin',gap=[1,7]),
                link('pin','B.origin','C.origin',gap=4),
                A=dict(mark=0,ext=[0,8]),B=dict(origin=0,ext=[-4,5]),
                C=dict(origin=0,ext=[-3,7]))
        s['overall']=dict(spans=dict.fromkeys(s['parts'],'ext'))
        row=check(s)
        self.assertEqual(row['overall']['length_mm'],[15,18])
        self.assertEqual(row['overall']['variable_pair'],['A','C'])
        self.assertEqual(row['unique'],{'A':0.})
        for side,w in (('minimum',15),('maximum',18)):
            pos=row['overall'][side]['origins_mm']
            self.assertTrue(check(dict(s,compare=pos))['compatible'])
            self.assertEqual(max(x+s['parts'][k]['ext'][1] for k,x in pos.items())
                            -min(x+s['parts'][k]['ext'][0] for k,x in pos.items()),w)
        s['overall']['reported_mm']=19
        self.assertEqual(check(s)['overall']['outside_mm'],1)
        s['overall']['reported_mm']=16
        self.assertEqual(check(s)['overall']['status'],'depends_on_position')
        self.assertEqual(check(s)['unresolved'],row['unresolved'])

    def test_inside_does_not_make_a_fixed_outer_length_ambiguous(self):
        s=stack(link('range','B.all','A.all',inside=True),
                A=dict(all=[-7,8]),B=dict(all=[0,4]))
        s.update(overall=dict(spans={'A':'all','B':'all'},reported_mm=15))
        row=check(s)
        self.assertEqual(row['issues'],['stack_not_located'])
        self.assertEqual(row['overall']['status'],'fixed')
        self.assertEqual(row['overall']['length_mm'],[15,15])
        self.assertEqual(row['overall']['minimum']['origins_mm']['A'],0)

    def test_one_sided_and_unlinked_intervals(self):
        s=stack(link('stop','B.base','A.left',gap=[None,-5]),
                A=dict(left=0,all=[-1,1]),B=dict(base=0,all=[0,5]),C=dict(all=[0,8]))
        s['overall']=dict(spans=dict.fromkeys(s['parts'],'all'),reported_mm=10.1)
        result=check(s)['overall']
        self.assertEqual(result['length_mm'],[11,None])
        self.assertEqual(result['outside_mm'],.9)
        self.assertEqual(result['minimum']['left'][0],'A')
        self.assertIn('unbounded_pair',result)
        s['overall']['spans'].pop('C')
        with self.assertRaises(ValueError):check(s)
        s['overall']['spans']['C']='all'
        s['overall']['spans']['B']='base'
        with self.assertRaises(ValueError):check(s)

    def test_total_cannot_justify_a_flush_assumption(self):
        s=stack(link('play','A.face','B.face',gap=[-.2,0]),
                link('end','B.terminal','C.terminal',gap=0),
                A=dict(face=0,ext=[-12.2,10]),B=dict(face=0,ext=[-6,54],terminal=54),
                C=dict(terminal=8,ext=[0,8]))
        s['overall']=dict(spans=dict.fromkeys(s['parts'],'ext'),reported_mm=66.5)
        r=check(s)
        self.assertEqual(r['overall']['length_mm'],[66.,66.2])
        self.assertEqual(r['overall']['outside_mm'],.3)
        self.assertIn('stack_overall:conflict',r['issues'])
        s['relations'][1]['gap']=[0,None]
        r=check(s)
        self.assertEqual(r['overall']['length_mm'],[66.,None])
        self.assertEqual(r['overall']['status'],'depends_on_position')

    def test_seat_checks_are_independent_of_position_and_each_other(self):
        item=stack(link('stop','A.top','B.base'),A=dict(top=10,runout=12,room=5),B=dict(base=0,tap=1))
        item['checks']=[link('thread','A.runout','B.tap',gap=[0,None]),
                        link('clearance','A.runout','B.base',gap=[0,None]),
                        link('compression','A.room','B.base',free_mm=6)]
        row=check(item)
        self.assertEqual(row['unique'],dict(A=0.,B=10.))
        a,b,c=row['checks']
        self.assertEqual(a['conflict']['conflict_mm'],1.)
        self.assertEqual(b['conflict']['conflict_mm'],2.)
        self.assertEqual(c['gap_mm'],[5.,5.])
        self.assertEqual(c['compression_mm'],[1.,1.])
        self.assertEqual(c['status'],'require_clearance_rule')
        item['checks'][2]['gap']=[4.8,5.1]
        self.assertEqual(check(item)['checks'][2]['status'],'verified')

    def test_correlated_clearance_not_the_difference_of_origin_boxes(self):
        item=stack(link('float','A.top','B.base',gap=[1,5]),link('press','B.end','C.stop'),
                   A=dict(top=10),B=dict(base=0,end=8),C=dict(stop=-4))
        item['checks']=[link('between','B.base','C.stop',gap=8),
                        link('play','A.top','C.stop',gap=[10,13])]
        row=check(item)
        a,b=row['checks']
        self.assertEqual((a['gap_mm'],a['status']),([8.,8.],'verified'))
        self.assertEqual((b['gap_mm'],b['status']),([9.,13.],'depends_on_position'))
        self.assertEqual(row['unresolved']['B'],[11.,15.])
        item['checks'].append(link('limit','A.top','B.base',gap=1))
        row=check(item)
        self.assertIn('stack_checks_incompatible',row['issues'])
        self.assertEqual(row['joint_conflict']['conflict_mm'],1.)

    def test_one_sided_free_state_never_supplies_a_datum(self):
        item=two(gap=[-2,None])
        item['checks']=[link('f','A.top','B.base',gap=[-3,None]),
                        link('g','A.top','B.base',free_mm=5)]
        a,b=check(item)['checks']
        self.assertEqual(a['status'],'verified')
        self.assertEqual(b['compression_mm'],[None,7])
        for bad in [[],['x'],[link('seat','A.top','B.base')],[link('invalid','A.top','A.top')],
                    [link('bad','A.top','B.base',free_mm=0)],[link('r','A.top','B.base',free_mm=4,gap=[1,-1])]]:
            with self.assertRaises(ValueError):check(dict(item,checks=bad))

    def test_exact_signed_offset_and_negative_anchor(self):
        s=stack(link('align','A.stop','B.mark'),link('tip','B.right','C.hole',gap=.1),
                link('other','C.hole','A.stop',gap=-.3),
                A=dict(stop=0),B=dict(mark=1.1,right=1.3),C=dict(hole=0))
        s.update(anchor=['A',-2.1],compare={'B':-3.2,'C':-1.8})
        self.assertEqual(check(s)['unique'],dict(A=-2.1,B=-3.2,C=-1.8))
        self.assertTrue(check_stack.solve(dict(stack=s),'.')['compatible'])

    def test_slot_does_not_fix_key_or_hub_without_stop(self):
        s=stack(link('key-seat','K.full','A.slot',inside=[1,0]),
                link('match','K.full','H.slot',inside=True),
                link('end','H.right','N.face'),link('engage','N.work','A.work',overlap=7),
                K=dict(full=[0,8],left=0),A=dict(slot=[20,31],work=[33,41],stop=21),
                H=dict(slot=[1,9],right=13),N=dict(face=0,work=[0,7]))
        s['compare']=dict(K=21,H=20,N=33)
        row=check(s)
        self.assertEqual(row['unique'],dict(A=0))
        self.assertTrue(row['compatible'])
        self.assertEqual(row['unresolved'],dict(K=[21,22],H=[20,21],N=[33,34]))
        # Compatible individual marginals but impossible simultaneous positions.
        s['compare']=dict(K=22,H=20)
        self.assertFalse(check(s)['compatible'])
        s['relations'].append(link('stop','K.left','A.stop'))
        row=check(s)
        self.assertEqual(row['unique'],dict(K=21,H=20,N=33,A=0))
        self.assertEqual(row['corrections'],dict(K=21))
        self.assertEqual(row['discrepancy']['conflict_mm'],1)
        self.assertIn('止挡',review_plan.review({'evidence_checks':[s]})['ai_review']['tasks'][0]['reason'])

    def test_bounds_with_multiple_paths_match_enumeration(self):
        for x0,x1 in product(range(-2,2),range(0,5)):
            if x0>x1:continue
            s=stack(link('x','A.p','B.p',gap=[-2,4]),link('y','A.p','C.p',gap=[-1,2]),
                    link('order','B.p','C.p',gap=[x0,x1]),
                    A=dict(p=0),B=dict(p=0),C=dict(p=0))
            valid=[(x,y) for x,y in product(range(-2,5),range(-1,3)) if x0<=y-x<=x1]
            row=check(s)
            for k,pairs in zip(('B','C'),zip(*valid)):
                if min(pairs)==max(pairs):self.assertEqual(row['unique'][k],pairs[0])
                else:self.assertEqual(row['unresolved'][k],[min(pairs),max(pairs)])

    def test_floating_conflict_and_retained_partial_locations(self):
        s=stack(link('fixed','A.p','B.p'),link('low','C.p','D.p',gap=[1,None]),
                A=dict(p=0),B=dict(p=1),C=dict(p=0),D=dict(p=3))
        self.assertEqual(check(s)['unresolved'],dict(C=[None,None],D=[None,None]))
        s['relations'].append(link('high','C.p','D.p',gap=[None,.8]))
        c=check(s)['conflict']
        self.assertEqual(set(c['relations']),{'low','high'})
        self.assertAlmostEqual(c['conflict_mm'],.2)

    def test_gap_one_sided_and_invalid(self):
        self.assertEqual(check(two(gap=[0,None]))['unresolved']['B'],[3,None])
        self.assertEqual(check(two(gap=[None,3]))['unresolved']['B'],[None,6])
        for arg in (dict(inside=True),dict(gap=[None,None]),dict(gap=[4,2]),dict(overlap=-1),
                    dict(more=1),dict(gap=True),dict(gap=math.nan)):
            with self.assertRaises(ValueError):check(two(**arg))
        for s in (dict(two(),compare={'C':3}),dict(two(),anchor=['A',False]),
                  dict(two(),parts={'A':dict(top=0),'B':dict(base=[1,1])})):
            with self.assertRaises(ValueError):check(s)

    def test_interval_too_short_even_with_large_other_member(self):
        for req in (dict(inside=True),dict(overlap=9)):
            s=stack(link('locator','B.work','A.work',**req),A=dict(work=[0,5]),B=dict(work=[0,13]))
            self.assertEqual(check(s)['issues'],['stack_inconsistent'])


def cube(y=0):
    return BRepPrimAPI_MakeBox(gp_Pnt(0,y,0),gp_Pnt(2,y+2,3)).Shape()


def ring():
    loop=BRepBuilderAPI_MakePolygon()
    for x,r in [(0,1),(0,2),(3,2),(3,1)]:
        loop.Add(gp_Pnt(x,0,r))
    loop.Close()
    face=BRepBuilderAPI_MakeFace(loop.Wire()).Face()
    return BRepPrimAPI_MakeRevol(face,gp_Ax1(gp_Pnt(),gp_Dir(1,0,0))).Shape()


@skipUnless(BRepPrimAPI_MakeBox,'OCP')
class Trial(TestCase):
    def test_model_extent_includes_hardware_and_current_pose(self):
        s=two()
        s['parts']['A']['outer']=[0,3]
        s['parts']['B']['outer']=[0,3]
        s['overall']=dict(spans={'A':'outer','B':'outer'})
        row,trial=verify(s,dict(A=cube(),B=cube()),[0,0,1])
        self.assertTrue(trial)
        self.assertEqual(row['model_overall']['length_mm'],[6,6])
        r,_=verify(s,trial,[0,0,1],current=row['unique'])
        self.assertEqual(r['model_spans_mm'],row['model_spans_mm'])
        s['parts']['B']['outer'][1]=2
        row,trial=verify(s,dict(A=cube(),B=cube()),[0,0,1])
        self.assertFalse(trial)
        self.assertEqual(row['extent_differences'],{'B':[0,3]})
        self.assertIn('stack_extents_disagree',row['issues'])

    def test_clear_solids_do_not_approve_unconfirmed_compression(self):
        b=cube()
        obj=dict(two(gap=2),checks=[link('seal','A.top','B.base',free_mm=3)])
        result,trial=verify(obj,dict(A=b,B=b),[0,0,1])
        self.assertFalse(trial)
        self.assertFalse(result['solved']['issues'])
        self.assertTrue(result['issues'])
        obj['checks'][0]['gap']=[1.9,2.1]
        result,trial=verify(obj,dict(A=b,B=b),[0,0,1])
        self.assertTrue(trial)
        self.assertFalse(result['issues'])

    def test_overlap_then_face_contact_for_same_body_at_two_stations(self):
        b=cube()
        obj=dict(two(),compare={'B':2.5})
        row,trial=verify(obj,dict(A=b,B=b),[0,0,2],contact=['seat'])
        self.assertTrue(trial)
        self.assertEqual(row['issues'],['stack_position_conflict'])
        self.assertAlmostEqual(row['as_drawn']['collisions'][0]['volume_mm3'],2)
        self.assertEqual(row['solved']['seats'][0]['area_mm2'],4)
        self.assertFalse(row['solved']['issues'])
        self.assertEqual(row['corrections'],dict(B=3))
        # Already positioned copies must not be translated twice.
        out,trial2=verify(two(),trial,[0,0,1],current=row['unique'],contact=['seat'])
        self.assertEqual(out['solved'],row['solved'])
        self.assertTrue(trial2)

    def test_not_all_coplanar_or_tangent_parts_are_seated(self):
        for y in (2,5):
            row,b=verify(two(),dict(A=cube(),B=cube(y)),[0,0,1],contact=['seat'])
            self.assertFalse(b)
            self.assertEqual(row['issues'],['seat_not_proved:seat'])
        row,b=verify(two(gap=-1),dict(A=cube(),B=cube()),[0,0,1])
        self.assertFalse(b)
        self.assertIn('material_overlap',row['issues'])

    def test_no_guess_on_ambiguous_fit(self):
        s=dict(two(gap=[0,4]),compare={'B':4})
        out,trial=verify(s,dict(A=cube(),B=cube()),[0,0,1])
        self.assertEqual(out['as_drawn']['issues'],[])
        self.assertFalse(trial)
        self.assertNotIn('solved',out)
        with self.assertRaises(ValueError):
            verify(s,dict(A=cube(),B=cube()),[0,0,1],contact=['seat'])

    def test_indirect_local_frame_from_revolved_face(self):
        from step_preflight import _reversal
        r=ring()
        it=TopExp_Explorer(r,TopAbs_FACE)
        walls={}
        cap={}
        while it.More():
            f=TopoDS.Face(it.Current())
            s=BRepAdaptor_Surface(f,True)
            sign=_reversal(s,f.Orientation()==TopAbs_REVERSED)
            if s.GetType()==GeomAbs_Cylinder:walls[s.Cylinder().Radius()]=sign
            if s.GetType()==GeomAbs_Plane:
                p=s.Plane()
                cap[p.Location().X()]=p.Axis().Direction().X()*(-1 if sign else 1)
            it.Next()
        self.assertEqual(walls,{1:True,2:False})
        self.assertEqual(cap,{0:-1,3:1})
        out,trial=verify(two(),dict(A=r,B=r),[1,0,0],contact=['seat'])
        self.assertAlmostEqual(out['solved']['seats'][0]['area_mm2'],3*math.pi)
        self.assertTrue(trial)
