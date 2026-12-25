"""Polar limits, true trimmed owners and preservation of original arc depth."""
from copy import deepcopy
from math import sqrt, pi
from types import SimpleNamespace as NS
import unittest

from test_pocket_spans import scene
from shop_rules import face_key
from shop_actions import prepare, preflight
from association_guard import AssociationError
from arc_sizes import options, readback


def fixture():
    d,s,ff=scene()
    d.views['q']['outline']=[141,206,199,278]
    a=dict(kind='radius',id='blend',face=face_key(ff[2]))
    return d,s,ff,a


def proof_record(term):
    x,y=term['paper']
    r=term['value']
    u=term['scale']*r/sqrt(2.)
    return dict(kind=4,dimension=dict(type=5,hole=False,fields=['R','','',''],value=.001*r),
                targets=[['edge',['circle',term['center'],term['normal'],r,pi/2,*term['ends']],
                    [['face',4005,1.,term['bounds'],[v/1000 for v in term['owner']]]]]],
                lines=[[[x-18,y+9],[x-9,y+9]],[[x-9,y+9],[x-u,y+u]]])


class ArcMeasurements(unittest.TestCase):
    def test_one_radius_two_actual_half_round_meridians(self):
        from arc_sizes import center_plans, _opposite
        d,s,ff,a=fixture()
        def pt(x,z):return [150+x,180+z,0.]
        d.G['q']={i:[i,'c',x+150,250,6,180,0.,pt(x-3,70),pt(x+3,70),[x,44.,70.]]
                  for i,x in [(3,9),(8,29)]}
        d.A['q']={3:[-2,-2],8:[-2,-2]}
        shapes=list(options(d,s,ff,2))
        self.assertEqual(len(shapes),2)
        op,=prepare(d,s,[a])
        self.assertEqual(preflight(d,s,[op])[0],op['ids'])
        rows=center_plans([op],[])
        self.assertEqual(len(rows),2)
        self.assertEqual({r['ix'][0] for r in rows},{3,8})
        self.assertEqual({tuple(r['members'][0]['p']) for r in rows},{(159,250),(179,250)})
        self.assertEqual(center_plans([op],rows),[])
        suppress,=prepare(d,s,[dict(a,center_mark=False)])
        self.assertEqual(center_plans([suppress],[]),[])
        for bad in ('view','face','mid','ambiguous','absent'):
            left,right=deepcopy(shapes)
            choices=[left,right]
            if bad=='view':right['view']='F'
            if bad=='face':right['proof']['face']=8
            if bad=='mid':right['proof']['mid'][2]-=6
            if bad=='ambiguous':choices.append(dict(right,index=99))
            if bad=='absent':choices.pop()
            self.assertIsNone(_opposite(left,choices))

    def test_actual_plane_section(self):
        d,s,ff,a=fixture()
        op,=prepare(d,s,[a])
        self.assertEqual((op['value'],op['axis'],op['ids']),(3.,'r',[3]))
        self.assertLess(op['xy'][0],159)
        self.assertGreater(op['xy'][1],250)
        self.assertEqual(preflight(d,s,[op])[0],[3])
        r=proof_record(op['proof'])
        readback(r,op['proof'])
        for fault in ('offset','end','aperture','sweep','sense','axis','angle','owner','radius','diameter'):
            f=deepcopy(r)
            t=f['targets'][0]
            if fault=='offset':t[1][1][1]+=.01
            if fault=='end':t[1][6][0]+=.02
            if fault=='aperture':f['lines'][1][1][0]+=3*sqrt(2.)
            if fault=='sweep':t[1][4]=pi
            if fault=='sense':f['lines'][1][1]=[159.,253.]
            if fault=='axis':t[1][2]=[0,0,1]
            if fault=='angle':f['lines'][0][1][1]=261;f['lines'][0][0][1]=261;f['lines'][1][0][1]=261
            if fault=='owner':t[2][0][4][6]+=.001
            if fault=='radius':f['dimension']['value']=.004
            if fault=='diameter':f['dimension']['type']=6
            with self.assertRaises(AssociationError,msg=fault):readback(f,op['proof'])

    def test_skip_false_fillet(self):
        for flag in ('center','clip','shift','trim','view','normal','angle','radius','missing','ambiguous','extension'):
            d,s,ff,a=fixture()
            arc=d.G['q'][3]
            if flag=='center':arc[9][1]+=.1
            if flag=='clip':d.A['q'][3]=[0,2]
            if flag=='shift':arc[6]+=.1
            if flag=='trim':s.face_at=lambda k:NS(GetClosestPointOn=lambda *p:None)
            if flag=='view':d.views['q']['type']=7
            if flag=='normal':ff[2]['props'][4]=100.
            if flag=='angle':arc[5]=89.
            if flag=='radius':arc[4]=8.
            if flag=='missing':del s.face_at
            if flag=='ambiguous':ff[17]=dict(ff[2],j=17)
            if flag=='extension':arc[8][0]+=.01
            self.assertFalse(list(options(d,s,ff,2)),flag)

    def test_no_unconfirmed_radius_override_or_fit(self):
        d,s,ff,a=fixture()
        for batch in ([a,a],[dict(a,value=6)],[dict(a,view='missing')],[dict(a,spec=dict(fit='H6'))]):
            with self.assertRaises((AssociationError,ValueError)):
                prepare(d,s,batch)
        ff[2]['shop_stock']=True
        with self.assertRaises(AssociationError):prepare(d,s,[a])

    def test_projected_semicircle_with_an_obscured_far_side(self):
        f=dict(j=3,props=[0.,0.,0.,0.,0.,1000.,8.],rev=True,
               code=[4002,8.*pi*10,[-8.,-8.,0.,8.,0.,10.]])
        plane=dict(j=0,props=[0.,0.,1.],rev=True,code=[4001,80.,[-8.,-8.,10.,8.,10.,10.]])
        s=NS(face_at=lambda k:NS(GetClosestPointOn=lambda *p:p),faces=[f,plane])
        ff={3:f,0:plane}
        arc=[5,'c',200.,130.,16.,180.,10.,[192.,130.,10.],[208.,130.,10.],[0.,0.,10.]]
        m=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.20,.13,0.,1.]
        d=NS(views={'A':dict(mat=m,type=7,scale=1.,outline=[180.,115.,220.,148.])},
             A={'A':{5:[3,0]}},G={'A':{5:arc}})
        a=dict(kind='radius',face=face_key(f),value=8)
        self.assertRaises(AssociationError,prepare,d,s,[a],limits=(75.,130.,365.,265.))
        limits=(75.,20.,365.,265.)
        row,=prepare(d,s,[a],limits=limits)
        self.assertLess(row['xy'][1],130)
        arc[7],arc[8]=arc[8],arc[7]
        self.assertEqual(prepare(d,s,[a],limits=limits),[row])
        f['code'][2][4]=8.
        self.assertFalse(list(options(d,s,ff,3)))


    def test_center_evidence_and_existing_slot(self):
        from arc_sizes import center_plans
        d,s,ff,a=fixture()
        plain,=prepare(d,s,[a])
        self.assertEqual(center_plans([plain],[]),[])
        marked,=prepare(d,s,[dict(a,center_mark=True)])
        with self.assertRaises(AssociationError):
            prepare(d,s,[dict(a,center_mark='yes')])
        row,=center_plans([marked],[])
        self.assertEqual(row['ix'],[3])
        self.assertEqual(center_plans([marked],[row]),[])
        pair=deepcopy(plain)
        pair['ids']=[7]
        pair['value']=pair['proof']['value']=6.
        rows=center_plans([plain,pair],[])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['ix'],[7])
        pair['center_mark']=False
        self.assertEqual(center_plans([plain,pair],[]),[])
        del pair['center_mark']
        pair['proof']['center'][1]+=.03
        self.assertEqual(center_plans([plain,pair],[]),[])
        with self.assertRaises(AssociationError):
            center_plans([pair,marked],[dict(row,members=[dict(row['members'][0],xyz=pair['proof']['center'])])])
        x,y=marked['proof']['paper']
        axes=[dict(k='q',kind=15,axis=points) for points in
              (((x-10,y),(x+10,y)),((x,y-5),(x,y+7)))]
        self.assertEqual(center_plans([marked],axes),[])
        self.assertEqual(len(center_plans([marked],axes[:1])),1)
        axes[1]['axis']=((x,y+1),(x,y+7))
        self.assertEqual(len(center_plans([marked],axes)),1)

    def test_arc_cross_needs_the_actual_trim_and_its_support(self):
        from arc_sizes import center_plans
        from turret_sw_centers import verify_members
        d,s,ff,a=fixture()
        marked,=prepare(d,s,[dict(a,center_mark=True)])
        row,=center_plans([marked],[])
        targets=proof_record(marked['proof'])['targets']
        p=row['members'][0]['p']
        v=dict(mat=[0.]*12+[1.],angle=0.,loc=p)
        record=dict(kind=13,targets=targets,native_center=dict(style=2,
                    connections=0,extensions=False,size=row['cross']['size'],font=True,
                    positions=[[0.,0.,0.]]))
        verify_members(record,v,row)
        for bad in ('shift','wrong-end','other-surface','changed-sweep','hidden','extension'):
            f=deepcopy(record)
            if bad=='shift':f['targets'][0][1][1][1]+=.1
            if bad=='wrong-end':f['targets'][0][1][5][0]+=.1
            if bad=='other-surface':f['targets'][0][2]=[]
            if bad=='changed-sweep':f['targets'][0][1][4]=pi
            if bad=='hidden':f['visible']=0
            if bad=='extension':f['native_center']['extensions']=True
            with self.assertRaises(ValueError,msg=bad):verify_members(f,v,row)

    def test_existing_axial_route_is_reused(self):
        from round_sections import requested, add_sections
        from radius_surfaces import suggestions
        d,s,ff,a=fixture()
        candidates=suggestions(ff,{i:i for i in ff})
        blend,=candidates
        self.assertEqual((blend['view_hint'],blend['radius'],blend['face']),('axial_section',3.,2))
        s.config='first'
        requests=requested(s,dict(config=s.config,targets=dict(actions=[a])))
        self.assertEqual(len(requests),1)
        scenes=[]
        camera={'F':[1.,0.,0.,0.,1.,0.,0.,0.,1.]}
        limits=[(1,37),(26,62),(31,80)]
        for _ in range(2):add_sections(scenes,[1],requests,limits,camera,s)
        self.assertEqual(len(scenes),1)
        self.assertEqual(scenes[0]['base'],'F')
        self.assertAlmostEqual(scenes[0]['line'][0][1],44.)
        s.face_at=lambda k:NS(GetClosestPointOn=lambda *q:None)
        with self.assertRaises(AssociationError):
            add_sections([],[],requests,limits,camera,s)
