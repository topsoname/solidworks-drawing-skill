"""End features from independent geometry, two normal directions and swapped axes."""
from itertools import permutations
from math import pi, sqrt, degrees, asin, radians
from types import SimpleNamespace as NS
from copy import deepcopy
import unittest

from association_guard import AssociationError
from shop_rules import face_key
from keyways import recognize, _requests, _matches, _proof, readback, add_sections
from turret_verify import _linear_axis


def piece(hub=False, R=10., r=3., depth=None, axes=(0,1,2), side=1):
    depth=(2.8 if hub else 3.5) if depth is None else depth
    length=4*r+17.
    edge=sqrt(R**2-r**2)
    a,b=(0.,length) if hub else (6.+r,length-4.-r)
    level=R+(depth if hub else -depth)
    faces=[]
    def v(x,y,z):
        q=[0,0,0]
        for i,u in zip(axes,(x,y*side,z)):q[i]=u
        return q
    def p(*point):return [u+v for u,v in zip(v(*point),(22.,-11.,7.75))]
    def f(i,area,s,t,normal,origin=None,rad=None,rev=False):
        pair=list(zip(p(*s),p(*t)))
        faces.append(dict(j=i,rev=rev,ft='solid',
                          code=[4002 if origin else 4001,area,
                                list(map(min,pair))+list(map(max,pair))],
                          props=[*p(*origin),*v(*normal),rad] if origin else v(*normal)))
    f(0,2*pi*R*length,(-R,-R,0),(R,edge if hub else R,length),(0,0,-1000),
      (0,0,length),R,hub)
    for j,z,d in [(1,0,-1),(2,length,1)]:
        f(j,pi*R*R,(-R,-R,z),(R,R,z),(0,0,d))
    for j,x,n in [(4,-r,1),(5,r,-1)]:
        f(j,(b-a)*abs(level-edge),(x,edge,a),(x,level,b),(n,0,0))
    if hub:
        bores={'0':[[2,0],[0,4],[0,1],[0,5]]}
        f(6,2*r*length,(-r,level,0),(r,level,length),(0,-1,0))
    else:
        bores={}
        f(6,2*r*(b-a)+pi*r*r,(-r,level,a-r),(r,level,b+r),(0,1,0))
        for j,z,z1,z2 in [(7,a,a-r,a),(8,b,b,b+r)]:
            f(j,r*depth*pi,(-r,level,z1),(r,R,z2),(0,1000,0),(0,level,z),r,True)
            bores[str(j)]=[[j,4],[0,j],[5,j],[6,j]]
    s=NS(faces=faces[::-1],bores=bores,config='A')
    keys={a['j']:face_key(a) for a in s.faces}
    task=dict(kind='keyway',id='slot',floor=keys[6],carrier=keys[0])
    if not hub:task['from_face']=keys[1]
    return s,task


def section(h):
    z=h['center'][2] if h['kind']=='shaft' else h['interval'][1]
    d=h['diameter']
    r=h['width']/2
    t=sqrt(d*d/4-r*r)
    a=h['span']-d/2
    x,y=h['center'][:2]
    p,q=180.,124.
    u,v=[p-r,q+t,z],[p+r,q+t,z]
    edges={9:[9,'c',p,q,d,360-2*degrees(asin(2*r/d)),z,u,v,[x,y,z]]}
    adj={9:[-1,-1] if h['kind']=='shaft' else [0,2]}
    for j,i in zip((4,5),(-r,r)):
        edges[j]=[j,'l',p+i,q+a,p+i,q+t,z,z,[x+i,y+a,z],[x+i,y+t,z]]
        adj[j]=[j,2]
    edges[6]=[6,'l',p-r,q+a,p+r,q+a,z,z,[x-r,y+a,z],[x+r,y+a,z]]
    adj[6]=[6,2]
    view=dict(mat=[1,0,0,0,1,0,0,0,1,(p-x)/1000,(q-y)/1000,0,1,0,0,0],
              type=2 if h['kind']=='shaft' else 1,scale=1.)
    return NS(G={'F':edges},A={'F':adj},views={'F':view})


class TestKeyways(unittest.TestCase):
    def test_geometry_and_transforms(self):
        for axes in permutations(range(3)):
            for side in (1,-1):
                for hub in (True,False):
                    for R,r,depth in [(10,3,2.8),(17,4,4.4),(30,6,5.75)]:
                        s,op=piece(hub,R,r,depth,axes,side)
                        h=_requests([op],s)[0]
                        self.assertEqual((h['width_axis'],h['radial'],h['axis']),axes)
                        self.assertEqual((h['kind'],h['side']),('hub' if hub else 'shaft',side))
                        self.assertEqual(h['width'],r*2)
                        self.assertAlmostEqual(h['span'],2*R+(depth if hub else -depth))
                        self.assertAlmostEqual(h['length'],4*r+(17 if hub else 7))
                        if not hub:self.assertAlmostEqual(h['interval'][0]-h['origin'],6.)

    def test_incomplete_and_multiple(self):
        for hub in (True,False):
            for field in ('area','normal','bores','shift','double','chamfer'):
                s,op=piece(hub)
                g={f['j']:f for f in s.faces}
                if field=='area':g[6]['code'][1]-=.2
                if field=='normal':g[5]['props'][0]=1
                if field=='bores':next(iter(s.bores.values())).pop()
                if field=='shift':g[0]['props'][0]+=.1
                if field=='chamfer':g[4]['code'][2][1]+=.11
                if field=='double':
                    other=deepcopy(g[6 if hub else 8])
                    other['j']=10
                    s.faces.append(other)
                    if not hub:s.bores['10']=[[10 if j==8 else j for j in p] for p in s.bores['8']]
                with self.subTest(hub=hub,field=field),self.assertRaises(AssociationError):
                    _requests([op],s)
        s,op=piece(False)
        for bad in ([op,op],[dict(op,from_face=op['floor'])],[dict(op,span=99)]):
            with self.assertRaises(AssociationError):_requests(bad,s)

    def test_real_station_and_walls(self):
        for hub in (True,False):
            s,op=piece(hub)
            h,=recognize(s.faces,s.bores)
            d=section(h)
            k,ids,i,corners=next(_matches(d,h))
            self.assertEqual((k,ids,i),('F',[4,5,6],9))
            for which in ('depth','width','arc','wall','station','kind'):
                bad=deepcopy(d)
                if which=='depth':bad.G[k][6][8][1]+=.01
                if which=='width':bad.G[k][4][9][0]+=.01
                if which=='arc':bad.G[k][9][5]+=.1
                if which=='station':bad.G[k][9][9][2]+=.02
                if which=='wall':bad.A[k][5]=[4,2]
                if which=='kind':bad.views[k]['type']=1 if not hub else 2
                self.assertEqual(list(_matches(bad,h)),[],which)
            m=d.G[k]
            proof=dict(axis='v',value=h['span'],tol=0,limits=None,fit=None,measure='span',
                       geometry=[_proof(m[j],h,corners) for j in (6,9)])
            line,arc=proof['geometry']
            actual=['circle',arc[1],[0,0,1],arc[2],radians(arc[3]),*arc[-1]]
            rec=dict(kind=4,targets=[['edge',actual],['edge',line]],
                     dimension=dict(hole=False,type=2,axis='v',value=h['span']/1000,
                                    tolerance={'type':0},arc=[3,0]))
            readback(rec,proof)
            for change in ({'arc':[1,0]},{'arc':[0,3]},{'axis':'h'},{'value':.009}):
                with self.assertRaises(AssociationError):
                    readback(dict(rec,dimension=dict(rec['dimension'],**change)),proof)
            bad=deepcopy(rec)
            bad['targets'][0][1][1][2]+=.2
            with self.assertRaises(AssociationError):readback(bad,proof)

    def test_equal_length_extension_is_not_a_second_axis(self):
        lines=[([0,0],[10,0]),([0,10],[7,10]),([3,0],[3,10])]
        self.assertEqual(_linear_axis(None,10,lines=lines),'v')
        lines=[([0,0],[10,0]),([0,10],[10,10]),([0,0],[0,10]),([10,0],[10,10])]
        self.assertEqual(_linear_axis(None,10,lines=lines),'unknown')

    def test_optional_size_guard_and_process_scope(self):
        from keyways import _spec
        for hub in (False,True):
            s,op=piece(hub)
            task=dict(op,diameter=True)
            _,=_requests([task],s).values()
            with self.assertRaises(AssociationError):
                _requests([task,dict(kind='journal',face=op['carrier'])],s)
            with self.assertRaises(AssociationError):_requests([dict(op,diameter_spec={})],s)
            next(f for f in s.faces if f['j']==6)['shop_stock']=True
            with self.assertRaises(AssociationError):_requests([task],s)
        pair=dict(hole=dict(fit='H7',limits=[0,.021]),shaft=dict(fit='k6',limits=[.002,.015]),nominal=20.)
        item=dict(diameter_spec=dict(pair=pair))
        for kind,expected in [('hub','H7'),('shaft','k6')]:
            spec,proof=_spec(item,'diameter',20.,kind)
            self.assertEqual(spec['fit'],expected)
            self.assertEqual(proof['fit'],expected)

    def test_section_reuse(self):
        s,op=piece(False)
        h=_requests([op],s)[0]
        routes=[]
        cameras={'X':[0,0,1,0,1,0,-1,0,0],'Y':[1,0,0,0,0,1,0,-1,0]}
        add_sections(routes,['b','c'],[h,h],[[0.,55.],[-35.,10.],[0.,62.]],cameras)
        self.assertEqual(len(routes),2)
        self.assertEqual([r['base'] for r in routes],['X','Y'])

    def test_diameter_avoids_open_slot(self):
        from leader_space import options
        for half in [(1.,0.),(-1.,0.),(0.,1.),(0.,-1.)]:
            item=dict(view='A',center=[50.,50.],value=21.,rows=['Ø21'],land_half=half)
            views={'A':dict(scale=1.,outline=[35,35,65,65])}
            bank,=options([[item]],views,{'A':{}},[0,0,100,100],[])
            self.assertGreater(len(bank),0)
            self.assertTrue(all((r[6]-50)*half[0]+(r[7]-50)*half[1]>1 for r in bank))
