from copy import deepcopy
from unittest import TestCase,skipUnless

from process_radius_candidates import candidates
from process_radius_space import _partners,_open_way,distribute
from process_sheet_space import Paper
from test_process_radius_space import sheet,np
from test_process_radius_candidates import METRICS
from test_process_collar_rows import check,bank,collars,plan


def example(reverse=False,n=3):
    body=plan([(9,2,1,8)]*n,reverse=reverse)
    s=body['scene']
    k=body['view']
    info=candidates(body['profile'],s,k,metrics=METRICS)
    arr=sheet(w=275,h=195,scale=8,offset=(45,45))
    x0=min(p[0] for edge in info['contour'] for p in edge)
    x1=max(p[0] for edge in info['contour'] for p in edge)
    # Horizontal witnesses across the interrupted large outer cylinder.
    lines=[[x0+16.,157.,0.,x1+10.,157.,0.],[x0+16.,107.,0.,x1+10.,107.,0.]]
    if reverse:
        lines=[[x0-10.,y,0.,x1-16.,y,0.]for y in [157.,107.]]
    s['annotations']={k:[dict(dd=dict(segs=lines))]}
    for (x,y),(u,v) in info['contour']+[(p[:2],p[3:5]) for p in lines]:
        steps=max(3,int(1+max(abs(x-u),abs(y-v))*16))
        i=np.rint(45+8*np.linspace(x,u,steps)).astype(int)
        j=np.rint(1605-8*np.linspace(y,v,steps)).astype(int)
        arr[j,i]=True
    ink=Paper(arr,[0,0,275,195],[5,7,270,191])
    return info,s,k,ink


class RelatedEnds(TestCase):
    def test_identify_the_two_sides_by_the_same_real_stations(self):
        row=[(9,2,1,8)]*3
        for model in (bank,collars):
            for inner in (False,True):
                a,b=groups=check(model(row,inner=inner))
                self.assertEqual(_partners(groups),
                                 {(1,g):(0,f) for f,g in zip(a['faces'],b['faces'])})
                self.assertFalse(_partners(check(model([(9,1,1,8)]*3,inner=inner))))
                self.assertFalse(_partners(check(model([(9,0,1,8)]*3,inner=inner))))
                other=deepcopy(groups)
                other[1]['structure'][0]['side']='outer' if inner else 'inner'
                self.assertFalse(_partners(other))
                # A matching number of equal radii at a different run of walls
                # cannot influence the anchoring of the first run.
                k='floors' if model==bank else 'collars'
                other=deepcopy(groups)
                other[1]['structure'][0][k]=[501,502,503]
                self.assertFalse(_partners(other))

    def test_only_a_clear_intersection_can_favour_a_common_example(self):
        p=dict(tip=[0.,0.],elbow=[12.,12.],tail=[2.,2.],crossings=1)
        clear=[([1.,7.],[21.,7.])]
        self.assertTrue(_open_way(p,[],clear,3.5))
        self.assertFalse(_open_way(p,[([2,6],[14,6])],clear,3.5))
        self.assertFalse(_open_way(p,[],[([-2,2.2],[6,2.2])],3.5))
        self.assertFalse(_open_way(p,[],[([-3,7],[7,7])],3.5))
        self.assertFalse(_open_way(p,[],[([-1,5],[17,5])]+clear,3.5))
        self.assertFalse(_open_way(dict(p,crossings=2),[],clear,3.5))

    @skipUnless(np is not None,'raster check requires numpy')
    def test_prefer_one_physical_example_in_either_reading_direction(self):
        for reverse in (False,True):
            d,s,k,q=example(reverse)
            original=deepcopy(d)
            v=distribute(d,s,k,q)
            self.assertEqual(d,original)
            self.assertTrue(v['complete'],v['checkpoints'])
            a,b=v['placements']
            self.assertEqual(_partners(d['groups'])[1,b['face']],(0,a['face']))
            self.assertEqual(a['side'],b['side'])
            self.assertLessEqual(a['crossings']+b['crossings'],1)
            self.assertCountEqual([a['display'],b['display']],['3-R2','3-R1'])

    @skipUnless(np is not None,'raster check requires numpy')
    def test_only_distant_representatives_still_cover_every_fillet(self):
        from process_radius_native import _choices
        d,s,k,q=example()
        a,b=[g['faces'] for g in d['groups']]
        available={tuple(a):{(a[0],1)},tuple(b):{(b[-1],-1)}}
        v=distribute(_choices(d,{},available),s,k,q)
        self.assertTrue(v['complete'],v['checkpoints'])
        self.assertEqual([(p['face'],p['members']) for p in v['placements']],
                         [(a[0],a),(b[-1],b)])


class PickUnlistedArc(TestCase):
    def test_a_real_projected_quadrant_remains_a_candidate_until_tested(self):
        from process_radius_native import _Miss,_test_plan,_choices
        row=[1,4,7,11]
        data=dict(groups=[dict(faces=row)],options={
            f:[dict(face=f,side=1,center=[10.*f,30.],radius=2.,quadrant=[1,-1])]
            for f in row})
        def planned(f):
            return dict(complete=True,placements=[dict(face=f,side=1,members=row,
                                                      arc=data['options'][f][0])])
        visited=[]
        def pick(d,p):
            visited.append(p['face'])
            d['_probe_state']['arcs']={(1,1):['missed'],(4,1):['u','v'],(11,1):['ok'],
                                       (13,1):['extra']}
            if p['face']!=7:
                raise _Miss()
        def arrange(allowed):
            options=_choices(data,{},allowed)['options']
            self.assertFalse(set(visited)&{f for f in row if options[f]})
            return planned(next(f for f in row if options[f]))
        plan,needed,work,index=_test_plan(planned(1),{},data,pick,arrange)
        self.assertEqual(visited,[1,4,7])
        self.assertEqual(list(work),[(7,1)])
        self.assertNotIn((7,1),index['arcs'])
        self.assertEqual(needed[7,1]['members'],row)
        visited.clear()
        def fail(d,p):
            visited.append(p['face'])
            raise _Miss()
        with self.assertRaises(_Miss):
            _test_plan(planned(1),{},data,fail,arrange)
        self.assertEqual(visited,row)
