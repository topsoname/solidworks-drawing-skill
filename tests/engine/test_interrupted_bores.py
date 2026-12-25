"""Synthetic mixed manifold with blind side window and curved entry."""
from math import atan,pi,tau,sqrt
from unittest import TestCase
from association_guard import AssociationError
from axial_sections import sections
from bore_actions import match_profiles
from cross_bores import recover
from turret_mount_holes import _tube
from turret_sections import section_source,width_pair


def topology(mode='tip',sign=-1,with_side=True,with_port=True):
    # Independent numerical wall areas, in square mm.
    ff={}
    def put(i,k,rev,area,box,props,rims=None):
        ff[i]=dict(j=i,ft='body',rev=rev,code=[k,area,box],props=props)
        if rims is not None:
            ff[i]['cross_rims']=[dict(plane=j,center=p,diameter=2*props[-1])for j,p in rims]
    for j,z in [(0,30),(1,-30)]:
        put(j,4001,False,600.,[-25,-25,z,25,25,z],[0,0,z/30])
    put(2,4001,False,200.,[-21,-24,-30,21,-24,30],[0,-1,0])
    area=tau*12*60-130.601616*with_side-19.743255*with_port
    put(4,4002,True,area,[-12,-12,-30,12,12,30],[0,0,0,0,0,1,12],[(0,[0,0,30]),(1,[0,0,-30])])
    edges={4:[[0,4],[4,1]]}
    if with_side:
        rings=[(2,[14,-24,-9])]
        if mode=='tip':
            put(3,4003,True,pi*5*sqrt(34),[9,21,-14,19,24,-4],[14,21,-9,0,1,0,5,atan(5/3)*1000])
        else:
            put(3,4001,False,pi*25 if mode=='flat' else 820.,
                [9,21,-14,19,21,-4] if mode=='flat' else [-21,21,-30,21,21,30],
                [0,-1 if mode=='flat' else 1,0])
            rings.append((3,[14,21,-9]))
        put(5,4002,True,tau*5*45-144.993529,[9,-24,-14,19,21,-4],[14,0,-9,0,-1,0,5],rings)
        edges[5]=[[5,2],[5,3],[4,5]]
        edges[4].append([4,5])
    if with_port:
        lo,hi=sorted((sign*11.736695,sign*17))
        put(6,4002,True,79.152423,[-2.5,lo,5.5,2.5,hi,10.5],[0,0,8,0,1,0,2.5],[])
        put(7,4002,False,6389.,[-17,-17,-30,17,17,30],[0,0,0,0,0,1,17])
        edges[6]=[[6,7],[4,6],[6,4],[7,6]]
        edges[4].extend([[6,4],[4,6]])
    return ff,edges


def solve(ff,edges):
    return recover(ff,{i:_tube(ff[i]) for i in edges},edges,set())


class InterruptedBores(TestCase):
    def test_cross_window_does_not_destroy_tip_or_bottom(self):
        for mode in ('tip','flat','open'):
            for other in (False,True):
                main,a,*rest=solve(*topology(mode,with_port=other))
                self.assertTrue(main['through'])
                self.assertIsNone(main['depth_mm'])
                self.assertEqual(a['through'],mode=='open')
                self.assertEqual(a['depth_mm'],None if mode=='open' else 45.)
                self.assertEqual(a['other']['mode'],mode)
                self.assertAlmostEqual(a['intersection']['axis_offset'],14.)
                self.assertTrue(a['intersection']['side_window'])
                self.assertEqual(len(rest),int(other))
                self.assertEqual(section_source(a)['stages'][0]['depth'],a['depth_mm'])

    def test_simple_radial_on_half_cylinder(self):
        for sign in (-1,1):
            ff,edges=topology(sign=sign,with_side=False)
            collar=ff[7]['code']
            collar[1]=3184.
            collar[2][1 if sign>0 else 4]=0.
            main,h=solve(ff,edges)
            self.assertTrue(h['partial_carrier'])
            self.assertEqual(h['kind'],'radial_channel')
            self.assertIsNone(section_source(h)['stages'][0]['depth'])
            collar[2][4 if sign>0 else 1]=sign*16.5
            self.assertFalse(any(t['kind']=='radial_channel' for t in solve(ff,edges)))

    def test_hollow_radial_measures_a_width_not_a_wall_thickness(self):
        for sign in (-1,1):
            main,h=solve(*topology(sign=sign,with_side=False))
            self.assertEqual(h['kind'],'radial_channel')
            self.assertEqual(h['entry']['normal'],[0,sign,0])
            self.assertIsNone(h['through'])
            self.assertIsNone(h['depth_mm'])
            self.assertIsNone(h['stages'][0]['to_mm'])
            spec=section_source(h)
            self.assertIsNone(spec['stages'][0]['depth'])
            lines=[(i,[0,sign*17,z],[0,sign*12,z]) for i,z in enumerate((5.5,10.5))]
            self.assertEqual(width_pair(lines,spec,5.,0.,5.)[0],[0,1])
            lines[0][2][1]+=sign*.1
            with self.assertRaises(AssociationError):width_pair(lines,spec,5.,0.,5.)
            action=dict(kind='solid_bore',face=6,mode='channel')
            self.assertEqual(len(list(match_profiles([h],[action],int))),1)
            for change in (dict(mode='plain'),dict(depth_origin='entry')):
                with self.assertRaises(AssociationError):
                    list(match_profiles([h],[dict(action,**change)],int))

    def test_separate_projection_for_window_and_radial(self):
        main,h,p=solve(*topology())
        camera=[1,0,0,0,0,-1,0,1,0,0,0,0,1.]
        result=sections(dict(bounds=[(-30,30),(-24,24),(-30,30)]),[h,p],{'D':camera},['side'])
        self.assertEqual(len(result),2)
        self.assertTrue(all(abs(x)<.001 for x,z in result[0]['line']))
        self.assertTrue(all(abs(z+9)<.001 for x,z in result[1]['line']))

    def test_rejects_lost_evidence(self):
        for reason in ('cap','area','missing','outer','mouth','reverse','offset','extra','hub_area'):
            ff,edges=topology()
            if reason=='cap':ff[3]['code'][1]*=.2
            if reason=='area':ff[5]['code'][1]+=9
            if reason=='missing':edges[4].pop()
            if reason=='outer':ff[7]['rev']=True
            if reason=='mouth':ff[5]['cross_rims'][0]['diameter']=8.
            if reason=='reverse':ff[2]['props'][1]=1.
            if reason=='offset':ff[6]['props'][0]=.01
            if reason=='extra':edges[5].append([5,7])
            if reason=='hub_area':ff[4]['code'][1]-=13.
            rows=solve(ff,edges)
            self.assertEqual([r['kind'] for r in rows],['uncertain'],reason)

    def test_optional_oblique_cut_only_drops_when_all_stations_are_served(self):
        _,w,p=solve(*topology())
        shape=dict(bounds=[(-30,30),(-24,24),(-30,30)],section=[(-40.,2.),(40.,2.)],
                   a=(14.,-9.),b=(0.,7.))
        # Model XZ is the plane in this example. Convert to the XY
        # construction plane to exercise the default projection branch.
        p['entry'].update(center=[0.,8.,-17.],normal=[0.,0.,-1.])
        p.update(shaft_axis=1)
        w['entry'].update(center=[14.,-9.,-24.],normal=[0.,0.,-1.])
        w['intersection']['axis']=[0.,1.,0.]
        cameras={'F':[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]}
        self.assertEqual(len(sections(shape,[w,p],cameras,[1,2])),2)
        self.assertEqual(len(sections(shape,[w,p],cameras,[1,2],preserve=True)),3)
        self.assertEqual(len(sections(dict(shape,b=(5.,7.)),[w,p],cameras,[1,2])),3)

    def test_verify_shared_boss_requires_entry_plane_and_real_axis(self):
        from bore_axes import reference,verify
        from types import SimpleNamespace as NS
        job=dict(source=8,plane=3,ends=[[12.,4.,30.],[12.,4.,-3.]],normal=[0,0,1])
        faces={8:dict(j=8,code=[4002,400.,[9,1,-3,15,7,30]],
                      props=[12,4,0,0,0,1,3],rev=True),
               9:dict(j=9,code=[4002,710.,[6,-2,-8,18,10,30]],
                      props=[12,4,0,0,0,1,6],rev=False)}
        scan=NS(adj=lambda e:e,face_at=lambda j:NS(GetEdges=[[j,3]]))
        owner=reference(scan,job,9,faces,6)
        self.assertIsNotNone(owner)
        self.assertIsNone(reference(scan,dict(job,plane=4),9,faces,6))
        self.assertIsNone(reference(scan,dict(job,ends=[[12,4,30],[12,4,-11]]),9,faces,6))
        faces[9]['props'][1]+=.1
        self.assertIsNone(reference(scan,job,9,faces,6))
        spec=dict(axis=[(22,30),(55,30)],cylinder=owner)
        ref=['face',4002,710.,[6,-2,-8,18,10,30],[.012,.004,0,0,0,1,.006]]
        rec=dict(targets=[ref],native_center=dict(axis=[(20,30),(62,30)]))
        verify(rec,spec)
        with self.assertRaises(AssociationError):verify(dict(rec,visible=0),spec)
        with self.assertRaises(AssociationError):verify(dict(rec,native_center=dict(axis=[(20,30),(49,30)])),spec)
        ref[4][0]+=.0002
        with self.assertRaises(AssociationError):verify(rec,spec)
