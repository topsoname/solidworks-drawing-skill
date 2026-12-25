from copy import deepcopy
from math import pi
from unittest import TestCase

from association_guard import AssociationError
from cross_bores import recover
from solid_bores import reconstruct
from solid_series import openings
from test_cross_bores import crossing
from test_solid_series import series
from turret_mount_holes import _tube
from turret_sections import section_source


def stack(sign=1,*,axis_error=0.,area_error=0.):
    # Independent mounting hole, not a feature name or sample part.
    faces,edges=crossing()
    end=0 if sign>0 else 1
    z=18*sign
    far=z+7*sign
    lo,hi=sorted((z,far))
    faces[end]['code']=[4001,pi*(16**2-10**2)+area_error,[-16,-16,z,16,16,z]]
    faces[7]=dict(code=[4001,700.,[-33,-33,far,33,33,far]],props=[0,0,sign])
    faces[8]=dict(j=8,ft='pocket',rev=True,code=[4002,2*pi*16*7,[-16,-16,lo,16,16,hi]],
                  props=[axis_error,0,z,0,0,1,16])
    edges[8]=[[7,8],[8,end]]
    tubes={i:_tube(faces[i]) for i in edges}
    rows=[dict(face=8)]
    found=recover(faces,tubes,edges,{8})
    prior=deepcopy(found)
    result=reconstruct(faces,tubes,edges,rows,found)
    assert prior==found
    return result


class SteppedReceiver(TestCase):
    def test_shared_shoulder_is_one_stack_in_either_orientation(self):
        for sign in (-1,1):
            result=stack(sign)
            self.assertEqual(len(result),2)
            h,branch=result
            self.assertEqual(h['kind'],'stepped_through')
            self.assertEqual(h['faces'],[8,4])
            self.assertEqual(h['intersection']['station_mm'],25.)
            self.assertIsNone(h['depth_mm'])
            self.assertEqual([(q['diameter'],q['start'],q['end_limit'],q['depth'])
                              for q in section_source(h)['stages']],[(32,0,7,7),(20,7,43,None)])
            self.assertEqual(branch['kind'],'to_channel')
            self.assertEqual(branch['intersection']['faces'],[4])
            self.assertIsNone(branch['depth_mm'])

    def test_uncertain_when_shoulder_is_damaged_or_eccentric(self):
        for change in (dict(area_error=-45.),dict(axis_error=.1),dict(area_error=100*pi)):
            statuses={j:h['kind'] for h in stack(**change) for j in h['faces']}
            self.assertEqual(statuses[4],'uncertain')
            self.assertEqual(statuses[8],'uncertain')

    def test_opposite_lugs_share_size_but_not_a_centerline_through_seat(self):
        h,f,d,a=series(pts=((-25.,0.),(25.,0.)))
        j=88;key=h[0]['entry']['plane']
        f[j]=dict(j=j,props=[0.,0.,0.,0.,0.,1000.,10.],
                  rev=True,code=[4002,400.,[-10,-10,0,10,10,22]])
        d.G['F'][9]=[9,'c',150,150,20.,360.,22.,[160,150,22],[160,150,22],[0,0,22]]
        d.A['F'][9]=[key,j]
        opts,marks=openings(h,f,d)
        self.assertEqual(len(opts),2)
        self.assertEqual([(m['kind'],m['ix'],m['connect']) for m in marks],[(2,[1],0),(2,[2],0)])
        for what in ('false_axis','similar','shifted','outside','rear'):
            f1,d1=deepcopy((f,d))
            g=d1.G['F'][9]
            if what=='false_axis':f1[j]['props'][0]=.1
            if what=='outside':f1[j]['rev']=False
            if what=='rear':g[6]=20.0;g[7][2]=g[8][2]=g[9][2]=20.
            if what=='similar':
                g[4]=8.;g[7][0]=g[8][0]=154.;f1[j]['props'][6]=4.
            if what=='shifted':
                g[2]+=.1;g[7][0]+=.1;g[8][0]+=.1;g[9][0]+=.1;f1[j]['props'][0]=.1
            with self.assertRaises(AssociationError,msg=what):
                openings(h,f1,d1)

    def test_do_not_add_third_cut_for_receiver_already_inside_main_slice(self):
        from axial_sections import sections,_front_covered
        p=(1.,24.,0.)
        n=(0.,1.,0.)
        h=dict(kind='stepped_through',entry=dict(center=p,normal=n),
               other=dict(center=(1.,-10.,0.)))
        shape=dict(bounds=[(-14,14),(-22,28),(-17,17)],section=[(1.,-24.),(1.,33.)])
        camera={'F':[1,0,0,0,1,0,0,0,1],'U':[1,0,0,0,0,1,0,-1,0]}
        self.assertEqual(len(sections(shape,[h],camera,['aux'])),1)
        for path in [[(1,0),(1,26)],[(1,-22),(1,0),(1,3),(1,30)],
                     [(1.1,-25),(1.1,27)],[(0,10),(2,10)]]:
            self.assertFalse(_front_covered(n,p,path,[h]))
        shape['section']=[(.5,-24.),(.5,33.)]
        self.assertEqual(len(sections(shape,[h],camera,['aux'])),2)

    def test_connected_axes_end_exactly_at_shared_shoulder(self):
        from bore_axes import stack_requests,_covers
        from types import SimpleNamespace as NS
        h=stack()[0]
        ff,_=crossing()
        ff[8]=dict(j=8,rev=True,props=[0.,0.,18.,0.,0.,1.,16.],
                   code=[4002,224*pi,[-16,-16,18,16,16,25]])
        data=NS(views={'v':dict(mat=[0,0,1,0,1,0,-1,0,0,.3,.4,0,1])})
        jobs=stack_requests(data,'v',h,ff)
        self.assertEqual(list(jobs),[8,4])
        self.assertEqual(jobs[8]['axis'],[[275.,400.],[282.,400.]])
        self.assertEqual(jobs[4]['axis'],[[282.,400.],[318.,400.]])
        spec=dict(axis=jobs[4]['axis'],interrupted=jobs[4])
        self.assertTrue(_covers(spec,[[282,400],[320,400]]))
        for x in (280,284):
            self.assertFalse(_covers(spec,[[x,400],[320,400]]))
        ff[4]['props'][0]=1
        with self.assertRaises(AssociationError):stack_requests(data,'v',h,ff)
