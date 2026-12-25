"""Independent analytic fixtures. No saved drawing, face IDs or COM session required."""
from copy import deepcopy
from itertools import permutations
from math import cos, sin, pi, dist
from types import SimpleNamespace as NS
import unittest

import slot_features as sf
import turret_sw_centers as nc


def piece(closed=True,through=True,rot=0.,scale=.5,axes=(0,1,2)):
    r,L,H=4.5,27.,8.
    u,v=cos(rot),sin(rot)
    def vec(x,y,z):
        t=[0.,0.,0.]
        for a,f in zip(axes,(x*u-y*v,x*v+y*u,z)):t[a]=f
        return t
    def p(x,y,z):
        return [t+a for t,a in zip(vec(x,y,z),(17.,-5.,22.))]
    def bounds(points):
        return [op(*q) for op in (min,max) for q in zip(*points)]
    ff={}
    for z,j in [(0,1),(H,2)]:
        b=bounds([p(x,y,z) for x in (-15,60) for y in (-11,11)])
        ff[j]=dict(j=j,code=[4001,970.,b],props=vec(0,0,1 if j==2 or not through else -1))
    for sign,j in ((-1,4),(1,8)):
        b=bounds([p(x,sign*r,z) for x in (0,L) for z in (0,H)])
        ff[j]=dict(j=j,code=[4001,H*L,b],props=vec(0,-sign,0))
    ends=[(0,-1,5),(L,1,7)] if closed else [(0,-1,5)]
    for x,sign,j in ends:
        pts=[p(x+r*sign*cos(i*pi/2048),r*sin(i*pi/2048),z)
             for i in range(-1024,1025) for z in (0,H)]
        ff[j]=dict(j=j,code=[4002,H*pi*r,bounds(pts)],props=p(x,0,H)+vec(0,0,-1000)+[r],rev=True)
    bores={str(i):[[i,1],[4,i],[2,i],[i,8]] for x,sign,i in ends}
    def camera(x,y,z):
        return [a for col in zip(x,y,z) for a in col]+[.15,.24,.007,scale]
    front=camera(vec(1,0,0),vec(0,1,0),vec(0,0,1))
    sec=camera(vec(1,0,0),vec(0,0,-1),vec(0,1,0))
    meta={'F':dict(scale=scale,mat=front,type=7),'s':dict(scale=scale,mat=sec,type=2)}
    data=NS(G={'F':{},'s':{}},A={'F':{},'s':{}},views=meta)
    def row(k,j,one,two,adj,center=None,sweep=None):
        m=meta[k]['mat']
        a,b=(sf._project(m,q) for q in (one,two))
        if center is None:
            edge=[j,'l',*a[:2],*b[:2],a[2],b[2],one,two]
        else:
            o=sf._project(m,center)
            edge=[j,'c',*o[:2],r*2,sweep,o[2],a,b,center]
        data.G[k][j]=edge
        data.A[k][j]=adj
    row('F',10,p(0,-r,H),p(L,-r,H),[2,4])
    row('F',51,p(L,r,H),p(0,r,H),[8,2])
    for x,sign,j in ends:
        row('F',j,p(x,r,H),p(x,-r,H),[j,2],p(x,0,H),180)
        row('s',j,p(x+sign*r,0,H),p(x+sign*r,0,0),[-2,-2])
        for z,step in [(0,10),(H,20)]:
            row('s',j+step,p(x+sign*r,0,z),p(x,-r,z),[-2,-2],p(x,0,z),90)
    return data,ff,bores


def face_target(f):
    return ['face',*f['code'],[x*.001 for x in f['props']] if f['code'][0]==4002 else f['props']]


class Features(unittest.TestCase):
    def test_different_planes_clocks_and_blind_end(self):
        for n,axes in enumerate(permutations((0,1,2))):
            args=piece(rot=.29*n,scale=(n+1)/3,axes=axes,through=bool(n%2))
            d,ff,bores=args
            slot,=sf.find(ff,bores)
            self.assertEqual(slot['through'],bool(n%2))
            self.assertEqual(slot['kind'],'obround')
            self.assertEqual(slot['width'],9.)
            self.assertEqual(slot['run'],27.)
            plans,issues=sf.plan(*args)
            self.assertFalse(issues)
            self.assertEqual([p['kind'] for p in plans],[3,15,15])
            self.assertEqual(plans[0]['connect'],1)
            self.assertAlmostEqual(dist(*plans[1]['axis']),8.*(n+1)/3)
            self.assertEqual(sf.plan(*args,plans),([],[]))
            key={j:'f'+str(j) for j in ff}
            hint,=sf.suggestions([slot],key)
            self.assertEqual(hint['center_distance'],27.)
            self.assertEqual(set(hint['ends']),{'f5','f7'})

    def test_single_notch_and_stock(self):
        a=piece(False)
        plans,issues=sf.plan(*a)
        self.assertEqual([p['kind'] for p in plans],[2,15])
        self.assertFalse(issues)
        a[1][4]['shop_stock']=True
        self.assertEqual(sf.plan(*a),([],[]))

    def test_lookalikes_do_not_pair(self):
        d,f,bores=piece(False)
        for change in ('outside','full','step','wrongface','convex','cross','parallel'):
            ff,bb=deepcopy((f,bores))
            if change=='outside':ff[5]['rev']=False
            if change=='full':ff[5]['code'][1]*=2
            if change=='step':ff[4]['code'][2][3]+=.25
            if change=='wrongface':ff[5]['code'][2][0]-=.1
            if change=='convex':ff[5]['props'][0]-=.2
            if change=='cross':bb['5'].append([5,11])
            if change=='parallel':ff[4]['props']=ff[8]['props']
            self.assertFalse(sf.find(ff,bb),change)

    def test_projection_depth_and_clip(self):
        data,ff,bb=piece()
        for j,field in [(5,6),(5,5),(51,7),(10,3)]:
            d=deepcopy(data)
            d.G['F'][j][field]+=.3
            plans,issues=sf.plan(d,ff,bb)
            self.assertFalse(any(r['kind']==3 for r in plans))
            self.assertTrue(issues)
        for j in (5,15,25):
            d=deepcopy(data)
            d.G['s'][j][6]+=.05
            plans,issues=sf.plan(d,ff,bb)
            self.assertEqual(len(plans),1)
            self.assertTrue(issues)
        # A plain hidden-line-removed view with no evidence is not a section.
        data.views['s']['type']=7
        self.assertEqual(len(sf.plan(data,ff,bb)[0]),1)

    def test_no_crossing_or_duplicate_center_ownership(self):
        args=piece(False)
        a,b=sf.plan(*args)[0]
        plans,problems=sf.plan(*args,[dict(k='F',kind=2,ix=a['ix']),
                                       dict(k='s',kind=15,axis=b['axis'])])
        self.assertEqual(len(problems),2)
        self.assertFalse(plans)

    def test_ai_queue_keeps_target_and_section(self):
        from drawing_triage import build
        q=build(({},{}),dict(issues=[['槽剖视','s',[5,7],'只见一端'],['槽中心',[13],'无入口']]))
        self.assertEqual(q['by_route'],{'projection':2})
        self.assertEqual([(t.get('view'),t['faces']) for t in q['tasks']],[(None,[13]),('s',[5,7])])

    def test_real_center_bindings_survive_and_wrong_geometry_fails(self):
        d,ff,b=piece(False)
        mark,axis=sf.plan(d,ff,b)[0]
        m=mark['members'][0]
        g=d.G['F'][5]
        edge=['edge',['circle',g[9],[0.,0.,1.],4.5,pi,*m['tangents']],
              [face_target(ff[k]) for k in (2,5)]]
        self.assertTrue(sf.same_arc(edge,m))
        for changed in ['sweep','arc','caps','end']:
            q=deepcopy(edge)
            if changed=='sweep':q[1][4]=pi*2
            if changed=='arc':q[1][5][1]+=.02
            if changed=='caps':q[2][0]=face_target(ff[1])
            if changed=='end':q[2][1][4][6]*=2.
            self.assertFalse(sf.same_arc(q,m))
        record=dict(native_center={'axis':sorted(axis['axis'])},targets=[face_target(ff[5])])
        axis['line']=sum(axis['axis'],[])
        nc.verify_axis(record,axis)
        record['targets'][0][4][0]+=.001
        with self.assertRaisesRegex(ValueError,'槽端'):nc.verify_axis(record,axis)
