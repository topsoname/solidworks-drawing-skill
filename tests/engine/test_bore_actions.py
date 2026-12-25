"""Analytic, invented topology and visible edges. No CAD files or COM needed."""
from math import pi,tau
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from axial_sections import sections
from bore_actions import readback,requested_sections
from shop_actions import prepare,preflight
from shop_rules import face_key
from test_solid_bores import part
from turret_physical_bores import build_holes

CANVAS=(20,10,415,300)
F=[1,0,0,0,1,0,0,0,1,.15,.15,0,1]
R=[0,0,1,0,1,0,-1,0,0,.28,.15,0,1]


def model(kind='through'):
    if kind in ('through','blind'):
        p=part([(4,22,0,0,1)],[(22,1,1500),(0,-1,1500)])
        if kind=='blind':
            p['faces'][1].update(props=[0,0,1],code=[4001,16*pi,[-4,-4,0,4,4,0]])
    else:
        p=part([(8,22,7,0,1),(4,7,0,1,2)],[(22,1,1500),(7,1,pi*48),(0,-1,1500)])
        p['faces'][1]['code'][2]=[-8,-8,7,8,8,7]
        if kind=='stepped_blind':
            p['faces'][2].update(props=[0,0,1],code=[4001,16*pi,[-4,-4,0,4,4,0]])
    ph=build_holes(p)
    h,=ph['solid_profiles']
    d=NS(G={},A={},views={})
    d.views['F']=dict(type=7,scale=1.,mat=list(F),outline=[104,115,196,185])
    d.views['a']=dict(type=2,scale=1.,mat=list(R),outline=[254,115,284,185])
    i=h['entry']['face']
    dia=h['entry']['diameter']
    x=150+dia/2
    d.G['F']={11:[11,'c',150,150,dia,360.,22.,[x,150,22],[x,150,22],[0,0,22]]}
    d.A['F']={11:[0,i]}
    def line(idx,y,z,Y,Z):
        return [idx,'l',280-z,150+y,280-Z,150+Y,0.,0.,[0,y,z],[0,Y,Z]]
    rows=[line(17,dia/2,22,30,22)]
    for j,layer in enumerate(h['stages']):
        r=layer['diameter']/2
        a,b=22-layer['from_mm'],22-layer['to_mm']
        rows+=[line(3*j+q,r*sign,a,r*sign,b) for q,sign in enumerate((-1,1))]
        if layer['end']=='shoulder':rows.append(line(2,r,b,4,b))
        if layer['end']=='flat':rows.append(line(8,r,b,-r,b))
    d.G['a']={l[0]:l for l in rows}
    d.A['a']={j:[-2,-2]for j in d.G['a']}
    op=dict(kind='solid_bore',face=face_key(p['faces'][i]),mode='plain')
    return NS(**p,config='one'),h,d,op


def proof(t,d):
    k=t['view']
    targets=[]
    for i in t['ids']:
        g=d.G[k][i]
        geom=['line',g[8],g[9]] if g[1]=='l' else ['circle',g[9],[0,0,1],g[4]/2,tau]
        targets.append(['edge',geom,[]])
    return dict(kind=4,targets=targets,dimension=dict(value=t['value']/1000,type=6 if k=='F' else 2),
                text=[['<MOD-DIAM>' if t['proof']['role']=='diameter' else '']])


class TestPlainBores(unittest.TestCase):
    def tasks(self,kind,**extras):
        scan,h,data,op=model(kind)
        items=prepare(data,scan,[dict(op,**extras)],limits=CANVAS,profiles=[h])
        self.assertEqual(preflight(data,scan,items),{j:t['ids']for j,t in enumerate(items)})
        index={(t['view'],j):proof(t,data) for j,t in enumerate(items)}
        receipts=[dict(t['proof'],binding=key) for t,key in zip(items,index)]
        readback(index,receipts,[h])
        return items,index,receipts,h

    def test_fit_through_no_wall_thickness_and_rear_switch(self):
        rows,index,links,h=self.tasks('through',spec=dict(fit='H7',limits=[0,.015]))
        self.assertEqual([(a['axis'],a['value'])for a in rows],[('d',8.)])
        index['F',0]['targets'][0][1][1]=[0,0,0]
        with self.assertRaises(AssociationError):readback(index,links,[h])
        with self.assertRaises(AssociationError):self.tasks('through',spec=dict(fit='h6',limits=[-.009,0]))

    def test_reject_sector_section_silhouette_and_wrong_neighbours(self):
        for reason in ('depth','arc','angle','back','face','type','duplicate','stock'):
            scan,h,d,op=model()
            if reason=='depth':d.G['F'][11][6]=0.
            if reason=='arc':d.G['F'][11][5]=180.
            if reason=='angle':d.G['F'][11][7][0]=153.
            if reason=='back':d.G['F'][11][9][-1]=0.
            if reason=='face':d.A['F'][11]=[1,h['entry']['face']]
            if reason=='type':d.views['F']['type']=2
            if reason=='duplicate':d.G['F'][2]=d.G['F'][11];d.A['F'][2]=d.A['F'][11]
            if reason=='stock':scan.faces[0]['shop_stock']=True
            with self.assertRaises(AssociationError,msg=reason):
                prepare(d,scan,[op],limits=CANVAS,profiles=[h])

    def test_only_finite_depths_in_sections(self):
        for kind,expected in [('blind',[8,22]),('stepped',[16,15,8]),
                              ('stepped_blind',[16,15,8,7])]:
            args=dict(depth_origin='shoulder') if kind=='stepped_blind' else {}
            rows,index,links,h=self.tasks(kind,**args)
            self.assertEqual([t['value'] for t in rows],expected)
            self.assertEqual(rows[0]['proof']['role'],'diameter')
            index['a',1]['targets'][1][1][1][1]+=.04
            with self.assertRaises(AssociationError):readback(index,links,[h])
        rows,*_=self.tasks('stepped_blind',depth_origin='entry')
        self.assertEqual(rows[-1]['value'],22.)
        self.assertAlmostEqual(abs(rows[1]['xy'][1]-rows[-1]['xy'][1]),8.)
        chained,*_=self.tasks('stepped_blind',depth_origin='shoulder')
        self.assertEqual(chained[1]['xy'][1],chained[-1]['xy'][1])
        with self.assertRaises(AssociationError):self.tasks('stepped_blind')
        with self.assertRaises(AssociationError):
            self.tasks('stepped',mode='counterbore',spec={'tol':2,'limits':[-.1,.2]})

    def test_failure_does_not_degrade_a_blind_hole_to_diameter_only(self):
        for reason in ('section','line','chord','tilt','uncertain','misaligned','partial'):
            scan,h,d,op=model('blind')
            g=d.G['a']
            if reason=='section':d.views['a']['type']=7
            if reason=='line':del g[8]
            if reason=='chord':g[8][8][1]=3.1
            if reason=='tilt':g[8][8][2]=.02
            if reason=='uncertain':h['kind']='uncertain'
            if reason=='misaligned':d.views['a']['mat']=F
            if reason=='partial':g[8][8][0]=.4
            with self.assertRaises(AssociationError,msg=reason):
                prepare(d,scan,[op],limits=CANVAS,profiles=[h])

    def test_approval_and_stage_ownership(self):
        scan,h,d,op=model('stepped')
        ph=dict(solid_profiles=[h])
        case=dict(config='one',targets=dict(actions=[op]))
        self.assertEqual(requested_sections(scan,ph,case),[h])
        self.assertEqual(requested_sections(scan,ph,None),[])
        with self.assertRaises(AssociationError):requested_sections(scan,ph,dict(case,config='other'))
        for ops in ([op,op],[dict(op,face=face_key(scan.faces[-1]))],[dict(op,mode='thread')]):
            with self.assertRaises(AssociationError):prepare(d,scan,ops,limits=CANVAS,profiles=[h])

class TestAxes(unittest.TestCase):
    def setUp(self):
        self.shape=dict(section=[(3,-50),(3,50)],bounds=[(-40,40),(-30,30),(0,24)],a=(3,0))
        self.view={'F':F,'R':R}

    def hole(self,x,y,n=(0,0,1)):
        return dict(kind='flat_blind',entry=dict(center=[x,y,24],normal=n))

    def test_collinear_bores_one_cut_and_preserve_axis(self):
        group=[self.hole(-10,-8),self.hole(0,0),self.hole(10,8)]
        p,=sections(self.shape,group,self.view,[])
        for x,y in p['line']:self.assertAlmostEqual(y,.8*x)
        self.assertEqual(p,sections(self.shape,group[::-1],self.view,[])[0])
        a,b=sections(self.shape,group,self.view,[(30,40)],preserve=True)
        self.assertEqual(a['line'],self.shape['section'])
        self.assertEqual(b['slot'],(30,40))
        with self.assertRaises(AssociationError):sections(self.shape,group,self.view,[],preserve=True)

    def test_multiple_entrance_directions(self):
        h=self.hole(5,5,(1,0,0))
        a,b=sections(self.shape,[h],self.view,[(8,9)])
        self.assertEqual((b['base'],b['axis']),('R',[-1,0,0]))
        copy=dict(self.shape,section=None)
        self.assertEqual(sections(copy,[h],self.view,[])[0]['base'],'R')
        with self.assertRaises(AssociationError):
            sections(copy,[self.hole(2,2,(.6,0,.8))],self.view,[])


if __name__=='__main__':
    unittest.main()
