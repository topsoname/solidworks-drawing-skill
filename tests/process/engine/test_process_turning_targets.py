"""Independent, analytical projections for manufactured blanks."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_turning_targets import prepare
from rough_profile_cases import blind, sleeve, stair, twin


def case(make=blind,*,axis=0,vertical=False,reverse=False,ratio=.8,offset=(5,7,11)):
    axial=axis
    radial=(axis+1)%3
    k=int(vertical)
    sign=-1 if reverse else 1
    rep=make(axis=axis,offset=offset)
    rep.update(config='machined',model_digest='d'*64)
    mat=[0]*9+[.100,.125,.013,ratio]
    mat[3*axial+k]=sign
    mat[3*radial+1-k]=1
    mat[3*((axis+2)%3)+2]=sign*(-1 if k else 1)
    section=make in (blind,sleeve)
    view=dict(name='turned',configuration='machined',scale=ratio,mat=mat,type=2 if section else 7)
    g={}
    adj={}

    def paper(p):
        x=100+ratio*(p[radial] if k else sign*p[axis])
        y=125+ratio*(sign*p[axis] if k else p[radial])
        z=13+ratio*mat[3*((axis+2)%3)+2]*p[(axis+2)%3]
        return x,y,z

    def add(x,r,z,s):
        a,b=list(offset),list(offset)
        a[axial],a[radial]=x,r+offset[radial]
        b[axial],b[radial]=z,s+offset[radial]
        i=20+5*len(g)
        px,py,pz=paper(a)
        qx,qy,qz=paper(b)
        g[str(i)]=[i,'l',qx,qy,px,py,qz,pz,b,a]
        adj[str(i)]=[-2,-2]

    if section:
        # The cylinder extents are independent of shoulder / fillet tangencies.
        for row in rep['faces']:
            typ,_,box=row['code']
            x,z=box[axis],box[axis+3]
            r=box[radial+3]-offset[radial]
            if typ==4002:
                for s in (-r,r):add(x,s,z,s)
            if typ==4001:
                radii=sorted(edge['diameter']/2 for edge in rep['section_rings']['edges']
                             if edge['center'][axis]==x and edge['diameter']/2<=r)
                low=radii[-2] if len(radii)>1 else 0
                if low:
                    for s in (-1,1):add(x,s*r,z,s*low)
                else:add(x,r,z,-r)
    return dict(stage='rough_turning',units='mm',profile=rep,view='Q',
                scene=dict(faces=deepcopy(rep['faces']),layout={'Q':view},adj={'Q':adj},geometry={'Q':g}),
                station_rule=dict(mode='common',datum='-'+'XYZ'[axis]))


class TurningTargets(TestCase):
    def test_reversed_projection_on_each_of_three_axes(self):
        for make,axis,v,s in product((blind,sleeve,twin,stair),range(3),(True,False),(True,False)):
            with self.subTest(shape=make.__name__,axis=axis,v=v,s=s):
                req=case(make,axis=axis,vertical=v,reverse=s)
                plan,refs=prepare(req)
                self.assertEqual(refs['frame']['k'],v)
                self.assertEqual(refs['frame']['scale'],(-1 if s else 1)*.8)
                self.assertEqual(refs['section'],make in (blind,sleeve))
                self.assertEqual([v['face'] for v in refs['stations']],[q['face'] for q in plan['planes']])
                for wall in refs['walls']:
                    a,b=wall['choices']
                    if make in (blind,sleeve):
                        self.assertNotEqual(a['index'],b['index'])
                        self.assertEqual(a['kind'],'cut')
                    else:
                        self.assertEqual([a['center'][axis],b['center'][axis]],wall['straight'])
                        self.assertEqual(a['kind'],'circle')
                        self.assertIn(wall['face'],b['adjacent'])

    def test_tangent_not_a_shoulder_and_hidden_rings(self):
        _,refs=prepare(case(twin,offset=(0,0,0)))
        step=refs['stations'][1]
        self.assertEqual(step['coordinate'],14)
        self.assertEqual(step['choices'][0]['radius'],29)
        self.assertEqual(refs['walls'][0]['choices'][1]['center'],[12.,0.,0.])
        _,refs=prepare(case(blind,offset=(0,0,0)))
        depth,=[s for s in refs['stations'] if s['coordinate']==11]
        self.assertEqual(len(depth['choices']),1)
        self.assertEqual(depth['choices'][0]['ends'],[[11.,-9.,0.],[11.,9.,0.]])

    def test_reject_depth_substitution_duplicate_trim_and_wrong_model(self):
        for why in ('normal','end','depth','adjacent','duplicate','digest','config','section','body','transform'):
            with self.subTest(reason=why):
                req=case()
                scene=req['scene']
                shape=scene['geometry']['Q']
                l=shape['20']
                v=scene['layout']['Q']
                if why=='normal':l[8][2]+=1
                if why=='end':
                    l[8][1]+=1
                    l[3]+=.8
                if why=='depth':l[6]+=.12
                if why=='adjacent':scene['adj']['Q']['20']=[7,6]
                if why=='duplicate':
                    shape['999']=[999,*l[1:]]
                    scene['adj']['Q']['999']=[-2,-2]
                if why=='digest':req['profile']['model_digest']='?'
                if why=='config':v['configuration']='other'
                if why=='section':v['type']=7
                if why=='body':scene['faces'][1]['code'][1]+=1
                if why=='transform':v['mat'][8]*=-1
                with self.assertRaises(ValueError):prepare(req)
