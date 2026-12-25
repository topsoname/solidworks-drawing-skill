"""True transverse stations in one native offset section."""
from itertools import permutations
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from axial_sections import sections
from offset_sections import covers, propose, verify_native


def plate(centres=((-46.,-20.), (4.,19.), (45.,19.)),scale=1.):
    t=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.14,.2,-.009,scale]
    meta=dict(mat=t,scale=scale,type=7)
    g={}
    a={}
    data=NS(views={'F':meta},G={'F':g},A={'F':a})
    faces={0:dict(code=[4001],props=[0,0,1])}
    profiles=[]
    for j,(x,y) in enumerate([*centres,(0.,0.)],1):
        r=[7.,9.,6.5,7.,7.][j-1] if j<=len(centres) else 83.
        p=[x,y,26.]
        a[j]=[0,j]
        z=26*scale-9
        tip=[140+scale*(x+r),200+scale*y,z]
        g[j]=[j,'c',140+scale*x,200+scale*y,2*r,360.,z,tip,tip,p]
        if j<=len(centres):
            e=dict(center=p,normal=[0.,0.,1.],diameter=2*r,mode='open',plane=0,face=j)
            profiles.append(dict(kind='flat_blind',entry=e,stages=[dict(diameter=2*r)],faces=[j]))
        faces[j]=dict(props=[x,y,26,0,0,-1,r],code=[4002],rev=j<=len(centres))
    shape=dict(section=[(-95.,-20.),(95.,-20.)],a=centres[0],bounds=[(-83,83),(-83,83),(0,26)])
    return data,faces,shape,profiles


class TestOffset(unittest.TestCase):
    @staticmethod
    def plan(d,ff,shape,hh,**kw):
        return sections(shape,hh,{'F':d.views['F']['mat']},[(5,7),(8,9)],
                        geometry=lambda k:(d,ff),**kw)

    def test_one_jog_replaces_two_sections(self):
        d,f,s,hh=plate()
        for p in permutations(hh):
            v,=self.plan(d,f,s,p)
            line=v['line']
            self.assertEqual(len(line),4)
            self.assertTrue(all(covers(h['entry']['center'][:2],line) for h in hh))
            self.assertEqual(line[1][0],line[2][0])
            self.assertFalse(covers((line[1][0],0),line))
            self.assertFalse(covers((100,19),line))
            self.assertEqual(s['section'],[(-95,-20),(95,-20)])

    def test_vertical_jog_and_two_turns(self):
        v,=self.plan(*plate([(-20,-52),(19,4),(19,45)]))
        self.assertEqual(v['line'][:2],[(-20,-93.),(-20,-25.)])
        v,=self.plan(*plate([(-47,0.),(0.,17.),(47.,0.)]))
        self.assertEqual(len(v['line']),6)
        self.assertEqual(v['line'][1][1],v['line'][4][1])

    def test_do_not_unfold_or_shift_datum(self):
        d,f,s,h=plate()
        main,other=self.plan(d,f,s,h,preserve=True)
        self.assertEqual(main['line'],s['section'])
        s['a']=(0,4)
        self.assertEqual(len(self.plan(d,f,s,h)),2)
        plain=plate([(-46,1),(4,2),(54,3)])
        self.assertEqual(len(self.plan(*plain)[0]['line']),2)

    def test_fall_back_if_path_is_not_clear_or_openings_are_incomplete(self):
        for problem in ('missing','shift','depth','arc','unknown','bend','blind_back','other_plane',
                        'buried','half','low_scale','oblique','tilt','face','occluded'):
            d,f,s,hh=plate(scale=.1 if problem=='low_scale' else 1.)
            a,g=d.A['F'],d.G['F']
            if problem=='missing':
                del g[3]
                del a[3]
            if problem=='depth':g[1][6]+=.04
            if problem=='shift':g[2][2]+=.3
            if problem=='arc':g[3][5]=180.
            if problem=='unknown':a[9]=[0,4]
            if problem=='bend':
                a[9]=[0,4]
                g[9]=[9,'l',0,0,0,0,0,0,[-40,2,26],[-10,2,26]]
            if problem=='blind_back':
                f[9]=dict(code=[4002],rev=True,props=[65,19,0,0,0,1,4])
            if problem=='other_plane':hh[1]['entry']['plane']=9
            if problem=='buried':hh[2]['entry']['normal']=[0,0,-1]
            if problem=='half':hh[0]['stages'][0]['diameter']=69.
            if problem=='oblique':f[9]=dict(code=[4002],rev=True,props=[1,2,3,.6,0,.8,8])
            if problem=='tilt':d.views['F']['mat'][1]=.01
            if problem=='face':f[0]['props']=[0,0,-1]
            if problem=='occluded':a[2]=[0,4]
            self.assertEqual(len(self.plan(d,f,s,hh)),2,problem)

    def test_jogs_through_multiple_receiver_levels(self):
        d,f,s,h=plate([(-46.,-22.),(4.,19.),(45.,19.)])
        del s['section']
        for j,row in enumerate(h,6):
            x,y,z=row['entry']['center']
            f[j]=dict(code=[4002],rev=True,props=[x,0,0,0,1,0,11.],
                      cross_rims=[dict(center=[x,t,0]) for t in (-83.,83.)])
            row.update(kind='to_channel',intersection=dict(center=[x,y,0],faces=[j],
                                                           axis=[0,1.,0],diameter=22.))
        for perm in permutations(h):
            cut,=self.plan(d,f,s,perm)
            self.assertEqual(cut['line'],[(-93.,-22.),(-21.,-22.),(-21.,19.),(93.,19.)])
        # The opposite port has a *different* diameter. It belongs to the
        # same receiving bore, but keeps its own end view and measurement.
        mate=dict(h[0],entry=dict(h[0]['entry'],center=[-46.,-22.,-26.],normal=[0,0,-1],
                                  plane=15,face=16,diameter=11.),faces=[16])
        f[16]=dict(code=[4002],rev=True,props=[-46.,-22.,-26.,0,0,-1,5.5])
        self.assertEqual(len(self.plan(d,f,s,h+[mate])),1)
        # A real rear cut that is NOT confirmed in the group must not be
        # lost inside the jog. A displaced joint cannot validate a port.
        self.assertEqual(len(self.plan(d,f,s,h)),2)
        del f[16]
        h[1]['intersection']['center'][1]+=1.
        self.assertEqual(len(self.plan(d,f,s,h)),2)
        h[1]['intersection']['center'][1]-=1.
        f[7]['cross_rims'].pop()
        self.assertEqual(len(self.plan(d,f,s,h)),2)

    def test_jog_is_not_a_cutting_leg(self):
        d,f,s,h=plate([(-46.,-20.),(4.,19.),(45.,19.)])
        s['section']=[(-95.,-20.),(4.,-20.),(4.,50.),(95.,50.)]
        h[1].update(kind='to_channel',intersection=dict(center=[4.,19.,0],
                                                        axis=[1.,0.,0.],diameter=22.))
        main,extra=self.plan(d,f,s,h[1:2],preserve=True)
        self.assertEqual(main['line'],s['section'])
        self.assertEqual(extra['line'],[(4.,-93.),(4.,93.)])

    def test_no_parent_scan_when_straight_or_legacy(self):
        d,f,s,h=plate()
        def fail(k):self.fail(k)
        self.assertEqual(len(sections(s,h[:2],{},[],geometry=fail)),1)
        self.assertEqual(len(sections(s,h,{'F':d.views['F']['mat']},[1])),2)

    def test_read_native_path_rejects_unfolded_or_unrelated(self):
        child=NS(GetName2='projected')
        pts=[(0.,1.),(12.,1.),(12.,20.),(30.,20.)]
        flat=[v*.001 for a,b in zip(pts,pts[1:])for u in (a,b)for v in (*u,0.)]
        line=NS(GetSectionView=child,IsAligned=False,GetPartialSection=False,GetLineInfo=flat)
        parent=NS(GetSectionLines=[line])
        def check():verify_native(parent,child,pts,lambda x:x)
        check()
        # An outer arrow tail may retract along its own direction, but
        # changing the cut or translating a bend is never a tail adjustment.
        line.GetLineInfo=[.00025,*flat[1:]]
        check()
        line.GetLineInfo=flat
        for k,v in [('GetSectionView',NS(GetName2='another')),('IsAligned',True),('GetPartialSection',True),
                    ('GetLineInfo',[0,.00102,*flat[2:]]),('GetLineInfo',flat[:3]+[.0121,*flat[4:]]),
                    ('GetLineInfo',[.006,*flat[1:]]),('GetLineInfo',flat[:6]),('GetLineInfo',flat[:-3]+[.021,.02,0])]:
            old=getattr(line,k)
            setattr(line,k,v)
            with self.assertRaises(AssociationError,msg=k):check()
            setattr(line,k,old)


if __name__=='__main__':
    unittest.main()
