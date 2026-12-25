"""A common clearance problem must not reverse the meaning of a finish."""
from math import pi,sqrt
from association_guard import AssociationError
import unittest

from finish_direction import outward,air,aligned,angle,readable,issue,verify
from turret_surfaces import analyze_surfaces
from turret_finish_layout import plan_direct
from test_finish_coverage import pair


IDENTITY=dict(scale=1,mat=[1,0,0,0,1,0,0,0,1,0,0,0,1])


class FinishDirection(unittest.TestCase):
    def test_native_readback_distinguishes_body_from_text(self):
        data=pair()
        mark=data[4]['left'][0]
        mark['sf_angle']=pi/2
        run=lambda:analyze_surfaces(*data,requirements={823:.8})
        bad=run()
        self.assertEqual(bad['coverage']['unplanned'],[823])
        guide,=bad['finish_directions']
        self.assertEqual(guide['repair'],'finish_material_side')
        self.assertEqual(guide['direction']['normal'],[1.,0.])
        self.assertFalse(bad['additions'])
        mark['sf_angle']=1.5*pi
        good=run()
        self.assertEqual(good['coverage']['verified'],[823])
        self.assertFalse(good['finish_directions'])
        self.assertEqual(len(good['direct_finishes']),1)
        mark['text'][0][5]=-pi/2
        self.assertEqual(run()['finish_directions'][0]['repair'],'finish_lettering')

    def test_vertical_and_horizontal_air_side(self):
        self.assertTrue(readable(-1.e-15))
        self.assertTrue(readable(pi/2+1.e-8))
        self.assertFalse(readable(1.5*pi+1.e-8))
        self.assertFalse(readable(float('nan')))
        for a,xy,t in [(0,[0,1],0),(pi,[0,-1],0),(pi/2,[-1,0],pi/2),(1.5*pi,[1,0],pi/2)]:
            d=dict(normal=xy)
            self.assertIsNone(issue(d,[12,24],a,t))
            self.assertEqual(issue(d,[12,24],a+pi,t),'finish_material_side')
            self.assertEqual(issue(d,[12,24],a,t+pi),'finish_lettering')
            self.assertTrue(aligned(d,[12,24],angle(d,[12,24])))

    def test_bore_has_opposite_air_to_hub(self):
        face=dict(code=[4002],props=[10,30,0,1,0,0,9],rev=True)
        top=[0,'l',-20,39,60,39]
        bottom=[1,'l',60,21,-20,21]
        for e,expected in [(top,[0,-1]),(bottom,[0,1])]:
            self.assertEqual(outward(e,IDENTITY,face)['normal'],expected)
            self.assertEqual(outward(e,IDENTITY,dict(face,rev=False))['normal'],[-q for q in expected])
        circle=[2,'c',50,31,18,360]
        face['props'][3:6]=[0,0,1]
        direction=outward(circle,IDENTITY,face)
        self.assertEqual(air(direction,[59,31]),(-1.,0.))
        self.assertEqual(air(direction,[50,22]),(0.,1.))
        self.assertFalse(air(direction,[50,31]))
        self.assertFalse(outward(circle,IDENTITY,dict(face,rev=None)))

    def test_inclined_left_end(self):
        f=dict(code=[4001],props=[-1/sqrt(2),1/sqrt(2),0],rev=True)
        line=[0,'l',33,41,62,70]
        self.assertTrue(aligned(outward(line,IDENTITY,f),[33,41],pi/4))
        self.assertIsNone(outward(line,IDENTITY,dict(f,props=[1,0,0])))

    def test_no_legal_space_is_not_permission_to_flip(self):
        row=dict(n='s',t=7,text=[['Ra 3.2',1,2,0,3.5,0]],leader=[[10,11,0,30,45,0]])
        source=dict(k='v',row=row,shape=('line',(20,45),(91,45)),outward=dict(normal=[0.,1.]))
        def solve(top):
            return plan_direct({'v':[]},{'v':{}},{'v':IDENTITY},{'s':source},
                               limits=(1,1,130,top),extra=0.)
        self.assertFalse(solve(51))
        self.assertEqual(solve(80)['s']['angle'],0.)
        source['outward']=None
        self.assertFalse(solve(80))

    def test_rebuild_proof(self):
        check=dict(view='A',name='s',direction=dict(normal=[0,-1]))
        row=dict(view='A',name='s',kind=7,targets=[['edge']],angle=pi,position=[9,8],
                 placement=[[[5,5],0.]])
        verify(dict(records=[row]),[check])
        for change in [dict(angle=0.),dict(placement=[]),dict(placement=[[[5,5],pi]]),
                       dict(leaders=[[2,3]]),dict(targets=[])]:
            with self.assertRaises(AssociationError):
                verify(dict(records=[dict(row,**change)]),[check])
