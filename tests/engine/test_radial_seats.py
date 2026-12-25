"""Independent annular ledge on a hollow hub, in both radial directions."""
from math import pi,sqrt
from unittest import TestCase
from association_guard import AssociationError
from turret_physical_bores import build_holes
from turret_sections import section_source,width_pair
from bore_actions import match_profiles


def hub(sign=1,split=1):
    faces=[]
    def add(k,area,box,props,inside=False,rims=None):
        f=dict(j=len(faces),ft='machined',rev=inside,props=props,code=[k,area,box])
        faces.append(f)
        if rims is not None:
            f['cross_rims']=[dict(plane=i,center=p,diameter=2*props[-1])for i,p in rims]
    for z in (45.,-45.):
        add(4001,pi*(26**2-11**2),[-26,-26,z,26,26,z],[0.,0.,z/45.])
    add(4002,14638.,[-26,-26,-45,26,26,45],[0.,0.,0.,0.,0.,1000.,26.])
    add(4002,6204.,[-11,-11,-45,11,11,45],[0.,0.,0.,0.,0.,-1000.,11.],True,
        [(0,[0.,0.,45.]),(1,[0.,0.,-45.])])
    y=20.5*sign
    add(4001,pi*(4.5**2-2.25**2),[-4.5,y,-1.5,4.5,y,7.5],[0.,sign,0.])
    def wall(r,u,area,rims):
        lo,hi=sorted((u*sign,y))
        add(4002,area,[-r,lo,3-r,r,hi,3+r],[0.,0.,3.,0.,1000.,0.,r],True,rims)
    wall(4.5,26.,149.9721832,None)
    wall(2.25,sqrt(11.**2-2.25**2),135.9426512,[(4,[0.,y,3.])])
    pairs={3:[[3,0],[1,3]]+[[6,3]]*split,5:[[5,2]]*split+[[5,4]],6:[[4,6]]+[[6,3]]*split}
    return dict(faces=faces,bores=pairs,wizards=[],features=[])


def port(p):
    profiles=build_holes(p)['solid_profiles']
    return next(h for h in profiles if 6 in h['faces'])


class RadialSeats(TestCase):
    def test_split_intersections_and_reversed_entry(self):
        for sign in (1.,-1.):
            for split in (1,2,3,4):
                row=port(hub(sign,split))
                self.assertEqual((row['faces'],row['kind']),([5,6],'radial_channel'))
                self.assertIsNone(row['through'])
                self.assertIsNone(row['depth_mm'])
                src=section_source(row)
                self.assertEqual(src['entry'],[0.,sign*26.,3.])
                self.assertEqual([(s['diameter'],s['depth'],s['end_limit']) for s in src['stages']],
                                 [(9.,5.5,5.5),(4.5,None,15.)])
                for r,a,b in [(4.5,0.,5.5),(2.25,5.5,15.)]:
                    lines=[(i,[0,sign*(26-a),3+i*r],[0,sign*(26-b),3+i*r]) for i in (1,-1)]
                    self.assertEqual(width_pair(lines,src,2*r,a,b)[0],[1,-1])
                    lines[0][1][1]+=.025
                    with self.assertRaises(AssociationError):width_pair(lines,src,2*r,a,b)

    def test_crowned_pedestal_preserves_shoulder_depth(self):
        from shaft_ports import land
        for sign in (1,-1):
            p=hub(sign,2)
            f=p['faces'][2]
            f['code'][1]=7250.
            f['code'][2][1 if sign>0 else 4]=0.
            self.assertIsNone(land(f))
            row=port(p)
            self.assertTrue(row['partial_carrier'])
            a,b=section_source(row)['stages']
            self.assertEqual((a['diameter'],a['depth'],b['diameter'],b['depth']),(9.,5.5,4.5,None))
            f['code'][1]=13000.
            self.assertEqual(port(p)['kind'],'uncertain')
            f['code'][1]=7250.
            f['code'][2][3]=25.
            self.assertEqual(port(p)['kind'],'uncertain')

    def test_reject_unproven_tangent_or_cutoff(self):
        for which in ('annulus','sleeve','seat','pilot','box','offset','diameter'):
            p=hub()
            f=p['faces']
            if which=='annulus':f[4]['code'][1]+=.2
            if which=='sleeve':f[2]['props'][0]+=.05
            if which=='seat':f[5]['code'][1]-=.2
            if which=='pilot':f[6]['code'][1]-=.2
            if which=='box':f[5]['code'][2][4]+=.1
            if which=='offset':f[2]['code'][2][2]=0.
            if which=='diameter':f[5]['props'][6]+=.5
            row=port(p)
            self.assertEqual((row['kind'],row['reason']),('uncertain','radial_step'))
            self.assertIsNone(row['depth_mm'])

    def test_readback_detects_stacked_axis_overrun(self):
        from turret_sw_centers import verify_axis
        walls=[[[0,0,0],[0,0,3]],[[10,0,0],[10,0,3]]]
        spec=dict(walls=walls,axis=((5,0),(5,3)),axis_joint=(5,3))
        def mark(y):
            return dict(targets=[['edge',['line',p,q]]for p,q in walls],
                        native_center=dict(axis=[[5,-2],[5,y]]))
        verify_axis(mark(3.),spec)
        for y in (2.9,4.5):
            with self.assertRaises((ValueError,AssociationError)):verify_axis(mark(y),spec)

    def test_approval_needed_and_inner_depth_prohibited(self):
        row=port(hub())
        op=dict(kind='solid_bore',face='5',mode='channel',depth_origin='outside')
        def run(item):return list(match_profiles([row],[item],int))
        self.assertEqual(run(op)[0][1]['entry']['face'],5)
        for alternate in (dict(depth_origin=None),dict(mode='plain'),dict(face='6'),
                          dict(spec={'tol':[-.1,.1]})):
            with self.assertRaises(AssociationError):run(dict(op,**alternate))
        row['stages'][1]['to_mm']=15.
        with self.assertRaises(AssociationError):section_source(row)
