"""Cross-drilled shafts. All geometry here is invented, in millimetres."""
from math import cos, dist, pi, sqrt, tau
import unittest

from association_guard import AssociationError
from axial_sections import sections
from bore_actions import match_profiles
from shaft_ports import recover
from turret_mount_holes import _tube
from turret_sections import section_source, width_pair


def stock(z,offset=0.,cap=None,r=5.):
    R=25.
    faces={0:dict(j=0,code=[4002,18420.,[-R,-R,0,R,R,126]],props=[0,0,0,0,0,-1,R],rev=False)}
    # An independent polygon quadrature over the split surface.
    n=720
    x=sqrt(R*R-max(0.,abs(offset)-r)**2)
    lengths=[sqrt(R*R-(offset+r*cos((i+.5)*tau/n))**2) for i in range(n)]
    through=cap is None
    area=tau*r*sum(2*h if through else h+cap for h in lengths)/n
    geom=[offset-r,-x,z-r,offset+r,x if through else cap,z+r]
    f=faces[1]=dict(j=1,ft='drill',code=[4002,area,geom],props=[offset,31.,z,0,-1.,0,r],rev=True)
    pairs=[(0,1),(1,0 if through else 2)]
    if not through:
        disk=[offset-r,cap,z-r,offset+r,cap,z+r]
        faces[2]=dict(j=2,code=[4001,pi*r*r,disk],props=[0,-1,0])
    return faces,{1:_tube(f)},{'1':pairs},set()


def one(*args,**kwargs):
    row,=recover(*stock(*args,**kwargs))
    return row


class TestPorts(unittest.TestCase):
    def test_eccentric_and_central_chord(self):
        for offset in (0.,-7.,3.5,9.):
            h=one(32,offset)
            self.assertEqual(h['kind'],'shaft_through')
            self.assertTrue(h['through'])
            self.assertIsNone(h['depth_mm'])
            span=2.*sqrt(625.-offset**2)
            self.assertAlmostEqual(h['section_span'],span)
            src=section_source(h)
            self.assertIsNone(src['stages'][0]['depth'])
            self.assertAlmostEqual(dist(src['entry'],h['other']['center']),span)

    def test_host_area_interruption_and_wizard_exclusions(self):
        for key in ('wall','host','short','truncated','wrong_side','malformed','wizard'):
            f,t,j,x=stock(12.)
            if key=='wall':f[1]['code'][1]*=.7
            if key=='host':f[0]['code'][1]=tau*25*126
            if key=='short':f[0]['code'][2][2]=9.
            if key=='truncated':f[1]['code'][2][4]=18.
            if key=='wrong_side':f[0]['rev']=True
            if key=='malformed':j['1'].append((-2,))
            if key=='wizard':x.add(1)
            self.assertFalse(any(h['kind']=='shaft_through' for h in recover(f,t,j,x)),key)

    def test_blind_requires_a_confirmed_origin(self):
        h=one(28,cap=6.)
        self.assertEqual(h['kind'],'shaft_blind')
        self.assertEqual(h['entry']['normal'],[0.,-1.,0.])
        self.assertIsNone(h['depth_mm'])
        self.assertEqual(h['other']['mode'],'flat')
        a=dict(kind='solid_bore',face=1,mode='plain')
        with self.assertRaises(AssociationError):list(match_profiles([h],[a],int))
        a['depth_origin']='outside'
        self.assertEqual(len(list(match_profiles([h],[a],int))),1)
        self.assertAlmostEqual(section_source(h)['stages'][0]['depth'],31.)
        self.assertEqual(one(28,offset=5.,cap=6.)['kind'],'uncertain')
        with self.assertRaises(AssociationError):list(match_profiles([one(46)],[a],int))
        f,t,j,x=stock(28,cap=6.)
        f[2]['code'][1]*=.9
        self.assertEqual(recover(f,t,j,x)[0]['kind'],'uncertain')

    def test_share_only_the_true_longitudinal_plane(self):
        cams={'D':[1.,0.,0.,0.,0.,-1.,0.,1.,0.,0.,0.,0.,1.]}
        sh=dict(bounds=[(-25.,25.),(-25.,25.),(0.,126.)])
        q=[one(13.),one(55.),one(84.,offset=4.)]
        a,b=sections(sh,q,cams,['s'])
        self.assertEqual([a['axis'],b['axis']],[(0.,0.,1.)]*2)
        self.assertEqual({tuple(p['line']) for p in (a,b)},
                         {((0.,-10.),(0.,136.)),((4.,-10.),(4.,136.))})
        with self.assertRaises(AssociationError):
            sections(sh,q,cams,[])

    def test_jog_avoids_an_unrelated_tangent_wall(self):
        f,_,_,_=stock(24.,r=4.)
        for j,z,offset in [(2,53.,0.),(3,88.,4.)]:
            f[j]=dict(stock(z,offset)[0][1],j=j)
        q=[one(24.,r=4.),one(53.),one(88.,4.)]
        for i,h in enumerate(q,1):h['entry']['face']=i
        cams={'D':[1.,0.,0.,0.,0.,-1.,0.,1.,0.,0.,0.,0.,1.]}
        sh=dict(bounds=[(-25.,25.),(-25.,25.),(0.,126.)])
        def no_scan(k):self.fail('journal geometry is already in memory')
        def plan():return sections(sh,q,cams,[1],geometry=no_scan,faces=f)
        path,=plan()
        self.assertEqual(path['line'],[(0.,-10.),(0.,70.5),(4.,70.5),(4.,136.)])
        # A collar at the turn prevents safe folding. A straight alternate
        # would touch the first drill. Report before creating either cut.
        f[4]=dict(code=[4001,600.,[-25.,-25.,70.,25.,25.,70.]])
        with self.assertRaisesRegex(AssociationError,'相切'):plan()

    def test_blind_origin_queued_once_at_inspection(self):
        from drawing_triage import build
        inv=({'solid_profiles':[one(45.,cap=3.),one(16.)]}, {})
        row,=build(inv,{},stage='inspect')['tasks']
        self.assertEqual(row['route'],'process')
        self.assertFalse(build(inv,{},stage='draw')['tasks'])

    def test_false_diameter_from_transverse_cut_or_short_walls(self):
        h=section_source(one(62))
        def wall(i,x,z,l=25.):
            return i,[x,-l,z],[x,l,z]
        self.assertEqual(width_pair([wall(1,0.,57.),wall(2,0.,67.)],h,10,0.,50.)[1],25.)
        for bad in ([wall(1,5.,62.),wall(2,-5.,62.)],
                    [wall(1,0.,57.),wall(2,0.,67.,24.9)]):
            with self.assertRaises(AssociationError):
                width_pair(bad,h,10,0.,50.)
