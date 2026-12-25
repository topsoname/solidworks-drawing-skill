"""True slot widths, outside spans, and rejection of false projections."""
import math
import unittest
from types import SimpleNamespace as NS

from association_guard import AssociationError
from feature_views import span_options
from shop_actions import prepare,preflight
from shop_rules import face_key


def slot(yaw=0.,length=25.):
    # One inclined groove seen normally in two adjacent projections.
    c,s=math.cos(yaw),math.sin(yaw)
    def world(x,y,z):return [x*c-z*s,y,x*s+z*c]
    faces={}
    for i,(a,b,n) in enumerate([(3,3,(1,0,0)),(28.375,28.375,(-1,0,0)),
                                (0,31,(0,0,1)),(0,31,(0,1,0))]):
        points=[world(x,y,z) for x in (a,b) for y in (0,length) for z in (-8,0)]
        cols=list(zip(*points))
        box=[f(col) for f in (min,max) for col in cols]
        faces[i]=dict(j=i,code=[4001,128.,box],props=world(*n))
    data=NS(G={},A={},views={})
    for v,x0,y0,rot,land in (('F',100.,240.,[c,0,-s,0,1,0,s,0,c],2),
                              ('U',100.,168.,[c,s,0,0,0,1,s,-c,0],3)):
        m=rot+[x0/1000,y0/1000,0.,.5]
        h=length if v=='F' else 8.
        data.views[v]=dict(type=5 if yaw else 7,mat=m,scale=.5,outline=[x0-2,y0-3,x0+20,y0+.5*h+3])
        data.G[v]={}
        data.A[v]={}
        for i,x in enumerate((3,28.375)):
            j=32-i*15
            p,q=(world(x,0,0),world(x,length,0)) if v=='F' else (world(x,length,0),world(x,length,-8))
            z=0. if v=='F' else .5*length
            data.G[v][j]=[j,'l',x0+.5*x,y0,x0+.5*x,y0+h*.5,z,z,p,q]
            data.A[v][j]=[land,i]
    return data,faces


def pocket(s=1.,rotate=False):
    """Recess with front edges at one depth. The two measuring lands face up."""
    def v(x,y,z):
        return [-y,x,z] if rotate else [x,y,z]
    f={}
    for j,(a,b,normal) in enumerate([((-20,25),(0,25),(0,1,0)),((0,0),(20,0),(0,1,0)),
                                    ((0,0),(0,25),(1,0,0)),((20,0),(20,25),(-1,0,0)),
                                    ((-20,0),(20,25),(0,0,1))]):
        corners=[v(*p,z) for p in (a,b) for z in (-6.,0.)]
        bb=[func(u) for func in (min,max) for u in zip(*corners)]
        if j==4:bb[2]=0.
        f[j]=dict(j=j,code=[4001,120.,bb],props=v(*normal))
    mat=[1,0,0,0,1,0,0,0,1,.2,.15,0.,s]
    d=NS(G={'F':{}},A={'F':{}},views={'F':dict(type=7,mat=mat,scale=s,outline=[165,120,235,180])})
    for j,(a,b) in enumerate([((-20,25),(0,25)),((20,0),(0,0)),((0,25),(0,0)),((20,0),(20,25))]):
        p,q=v(*a,0.),v(*b,0.)
        d.G['F'][j]=[j,'l',200+s*p[0],150+s*p[1],200+s*q[0],150+s*q[1],0.,0.,p,q]
        d.A['F'][j]=[j,4]
    op=dict(kind='span',mode='step',faces=[face_key(f[j]) for j in (0,1)],value=25.)
    return d,NS(faces=list(f.values())),op


class TestStep(unittest.TestCase):
    def test_clear_recess_with_reversed_endpoints(self):
        for rotated,axis,xy in ((False,'v',[210.,162.5]),(True,'h',[187.5,160.])):
            d,s,t=pocket(rotate=rotated)
            for reverse in (False,True):
                if reverse:t['faces'].reverse()
                job,=prepare(d,s,[t])
                self.assertEqual((job['axis'],job['xy']),(axis,xy))
                self.assertEqual(set(preflight(d,s,[job])[0]),{0,1})

    def test_require_real_connection_not_virtual_corner(self):
        for flag in ('gap','missing','other_depth','different_land','bad_wall','outside'):
            d,s,t=pocket()
            if flag=='gap':t['mode']='gap'
            if flag=='missing':del d.G['F'][2]
            if flag=='other_depth':
                a=d.G['F'][2]
                a[6]=a[7]=a[8][2]=a[9][2]=-6.
            if flag=='different_land':d.A['F'][1]=[1,2]
            if flag=='bad_wall':s.faces[2]['props']=[-1,0,0]
            if flag=='outside':t['mode']='outside'
            with self.assertRaises(AssociationError,msg=flag):
                prepare(d,s,[t])

    def test_notch_outside_if_unclear_or_crowded(self):
        for flag in ('narrow','missing','tolerance','blocked','rim','curve','slope','nearby_view'):
            d,s,t=pocket(.5 if flag=='narrow' else 1.)
            kw={}
            if flag=='missing':
                del d.G['F'][3]
                del d.A['F'][3]
            if flag=='blocked':kw['blocked']=[(207,151,218,157)]
            if flag=='tolerance':t['spec']={'tol':2,'limits':[-.1,.15]}
            if flag=='rim':d.G['F'][9]=[9,'c',214,154,8,360,0]
            if flag=='curve':d.A['F'][5]=[1,2]
            if flag=='slope':d.G['F'][9]=[9,'l',204,170,215,151]
            if flag=='nearby_view':
                d.views['B']=dict(d.views['F'],outline=[209,150,220,165])
            job,=prepare(d,s,[t],**kw)
            self.assertGreater(abs(job['xy'][0]-200),35.,flag)
            self.assertEqual(job['value'],25.)

    def test_explicit_placement_retained(self):
        d,s,t=pocket()
        job,=prepare(d,s,[dict(t,view='F',xy=[247,162.5])])
        self.assertEqual(job['xy'],[247,162.5])


class TestTrueWidths(unittest.TestCase):
    def setUp(self):
        self.data,self.ff=slot()
        self.scan=NS(faces=list(self.ff.values()))
        self.op=dict(kind='span',id='W',faces=[face_key(self.ff[i]) for i in (0,1)],
                     mode='gap',value=25.375)

    def test_long_visible_edges_and_reversed_order(self):
        d,f=self.data,self.ff
        for ids in ((1,0),(0,1)):
            p=span_options(d,f,ids,'gap')
            self.assertEqual([(x['view'],x['value']) for x in p],[('F',25.375),('U',25.375)])
            self.assertFalse(span_options(d,f,ids,'outside'))
        d.G['F']=dict(reversed(list(d.G['F'].items())))
        item,=prepare(d,self.scan,[self.op])
        self.assertEqual((item['view'],item['axis'],item['spec']['precision']),('F','h',3))
        self.assertEqual(preflight(d,self.scan,[item]),{0:[32,17]})
        self.assertEqual(self.op['kind'],'span')

    def test_mounting_orientation_and_requested_view(self):
        d,f=slot(.615)
        self.assertAlmostEqual(span_options(d,f,[0,1],'gap')[0]['value'],25.375)
        d.views['F']['mat']=self.data.views['F']['mat']
        p,=span_options(d,f,[0,1],'gap')
        self.assertEqual(p['view'],'U')
        d.views['U']['type']=2
        self.assertEqual(span_options(d,f,[0,1],'gap'),[])
        a,=prepare(self.data,self.scan,[dict(self.op,view='U',xy=(112,155))])
        self.assertEqual((a['view'],a['xy']),('U',[112,155]))

    def test_disallow_back_edge_depth_or_incomplete_support(self):
        for corrupt in ('depth','end','carrier','skew','hidden'):
            d,f=slot()
            if corrupt=='depth':d.G['F'][32][6]-=.01
            if corrupt=='end':d.G['F'][17][9][2]+=.1
            if corrupt=='carrier':f[2]['props']=[0,0,-1]
            if corrupt=='skew':d.views['F']['mat'][2]=.02
            if corrupt=='hidden':del d.G['F'][17]
            self.assertEqual(span_options(d,f,[0,1],'gap',view='F'),[],corrupt)
        self.assertFalse(span_options(d,f,[0,1],'gap',view='U',carrier=2))

    def test_outside_versus_stock(self):
        d,f=slot()
        f[0]['props'],f[1]['props']=f[1]['props'],f[0]['props']
        self.assertEqual(len(span_options(d,f,[0,1],'outside')),2)
        f[0]['shop_stock']=True
        with self.assertRaises(AssociationError):span_options(d,f,[0,1],'outside')

    def test_prevent_crossview_duplicate_and_conflicts(self):
        for patch in (dict(mode='outside'),dict(value=25),dict(faces=['a','b']),dict(view='D'),
                      dict(xy=[0,0]),dict(view='F',xy=[0,0]),dict(axis='h')):
            with self.assertRaises(AssociationError):
                prepare(self.data,self.scan,[dict(self.op,**patch)])
        rows=prepare(self.data,self.scan,[self.op,dict(self.op,view='U',id='wrong')])
        with self.assertRaises(AssociationError):preflight(self.data,self.scan,rows)

    def test_crowded_view_loses_and_explicit_entrance_has_priority(self):
        f=self.ff
        item,=prepare(self.data,self.scan,[self.op],blocked=[(80,140,135,210),(80,222,135,280)],
                      limits=(60,130,155,350))
        self.assertGreater(item['xy'][1],280)
        other,=prepare(self.data,self.scan,[self.op],blocked=[(80,172,135,350)],
                       limits=(60,130,155,350))
        self.assertEqual(other['view'],'U')
        with self.assertRaises(AssociationError):
            prepare(self.data,self.scan,[self.op],limits=(102,130,155,350))
        a,=prepare(self.data,self.scan,[dict(self.op,carrier=face_key(f[3]))])
        self.assertEqual(a['view'],'U')


if __name__=='__main__':
    unittest.main()
