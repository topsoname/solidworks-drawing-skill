"""Anonymous turned stock. Check the native rim, silhouette and single axis."""
from copy import deepcopy
from itertools import product
from math import dist,pi,sqrt
from unittest import TestCase

from process_chamfer_check import check_chamfers
from process_printed_size import printed_sizes
from process_rough_contour import trace
from process_turning_axis import axis_plan,verify_axis
from process_turning_bevels import plan_bevels
from process_turning_layout import proposed
from process_turning_native import _check_targets,_shape
from rough_profile_cases import solid
from test_process_printed_size import length,label
from test_process_turning_layout import job


def shaft(**kw):
    return solid([(0,0),(0,21),(2,23),(26,23),(28,21),(28,16),(50,16),
                  (52,14),(52,12),(69,12),(70,11),(70,0)],**kw)


def batch(axis=0,reverse=False,vertical=False,ratio=1.):
    q=job(shaft,axis=axis,vertical=vertical,reverse=reverse,ratio=ratio,offset=(0,0,0))
    q['station_rule']['mode']='chain'
    q['paper']['frame']=[-40,-40,270,270]
    return q


def face(raw,i):
    row=next(f for f in raw['faces'] if f['j']==i)
    kind,area,bounds=row['code']
    p=row['props'] if kind==4001 else [v/1000 for v in row['props']]
    return ['face',kind,round(area,3),bounds[:],p[:]]


RULE=dict(form='ordinary_45',leader='along_edge',grouping='individual')


def native(reverse=False,*,request=None,rule=RULE):
    data=batch(reverse=reverse) if request is None else request
    profile=data['profile']
    v=data['scene']['layout']['Q']
    proof=dict(views={'turned':dict(type=7,transform=v['mat'])},records=[])
    display={}
    for op in plan_bevels(data,rule)['placements']:
        s,c=op['targets']
        cone=face(profile,op['face'])
        rim=face(profile,op['plane'])
        a,b=deepcopy(s['ends'])
        refs=[['edge',['circle',c['center'],[1.,0.,0.],c['radius'],2*pi],[rim,cone]],
              ['silhouette',3001,b,a,[],deepcopy(cone)]]
        name='sample'+str(len(display)+1)
        r,d=length(view='turned',name=name)
        r['targets']=refs
        leg=op['leg_mm']
        r['dimension'].update(type=10,value=3*pi/4 if op['sign']==1 else pi/4,
                              secondary=dict(value=leg*.001*sqrt(2),tolerance={'type':0}))
        d.update(type=10,value=r['dimension']['value']*1000,chamfer=[True,.001*leg,pi/4],
                 position=op['position_mm'])
        r['dimension']['fields'][0]=d['prefix']=op['prefix']
        label(r,d,op['text'])
        origin=[op['box'][0],op['elbow_mm'][1]]
        r['placement']=[[origin,0.]]
        d['dd']['display'][0][2]=origin
        r['lines']=[[op['tip'],op['elbow_mm']],[op['elbow_mm'],op['outer_mm']]]
        d['dd'].update(arrows=[],segs=[[*a,0,*b,0] for a,b in r['lines']])
        display[name]=d
        proof['records'].append(r)
    return data,dict(stage='rough_turning',units='mm',proof=proof,display=display)


def verified(data,read):
    report=printed_sizes(read)
    q=check_chamfers(trace(data['profile']),read['proof'],read['display'],'turned',report['sizes'],rule=RULE)
    return report['complete'] and q['complete']

def support(data):
    plan=axis_plan(data)
    rows=plan['segments']
    k=plan['axis']
    size=plan['extension_mm']
    v=data['scene']['layout']['Q']
    ends=[rows[0]['ends'][0]-size,rows[-1]['ends'][1]+size]
    native=[[p,plan['baseline']][::1 if k==0 else -1]for p in ends]
    row=dict(view='turned',kind=15,visible=1,name='shared',
             native_center=dict(axis=native),targets=[face(data['profile'],rows[0]['face'])])
    return dict(views={'turned':dict(config='machined',transform=v['mat'])},
                model=dict(sha256=data['profile']['model_digest']),auxiliary=[row])


class ExternalBevel(TestCase):
    def test_visible_silhouette_on_each_axial_projection_and_reverse(self):
        for axis,reverse,vertical,ratio in product(range(3),(True,False),(True,False),(.55,1.,1.5)):
            with self.subTest(axis=axis,r=reverse,v=vertical,ratio=ratio):
                d=batch(axis,reverse,vertical,ratio)
                original=deepcopy(d)
                a=plan_bevels(d,RULE)
                self.assertFalse(proposed(d)['section'])
                self.assertEqual(d,original)
                self.assertEqual(sorted(p['face'] for p in a['placements']),[1,3,6,9])
                for p in a['placements']:
                    self.assertEqual([q['kind']for q in p['targets']],['silhouette','circle'])
                    self.assertGreater(dist(p['tip'],p['root_mm']),p['leg_mm']*ratio)
                    self.assertLess((p['tip'][0]-p['root_mm'][0])*(p['tip'][1]-p['root_mm'][1]),0.)
                proof=support(d)
                # The 24 mm land stays the anchor with either projection.
                proof['auxiliary'][0]['targets']=[face(d['profile'],2)]
                check=verify_axis(d,proof)
                self.assertEqual(check['bindings'][0]['face'],2)
                self.assertTrue(check['complete'])
                self.assertEqual(len(check['bindings']),1)

    def test_both_stored_angles_still_require_the_acute_native_value(self):
        for reverse in (False,True):
            d,data=native(reverse)
            self.assertTrue(verified(d,data))
            display=next(iter(data['display'].values()))
            for values in ([False,.002,pi/4],[True,.001,pi/4],[True,.002,3*pi/4],[True,.002,0.]):
                display['chamfer']=values
                self.assertFalse(verified(d,data))

    def test_wrong_edge_even_with_same_leg_and_visible_label(self):
        d,s=native()
        rows=s['proof']['records']
        ops=plan_bevels(d,RULE)['placements']
        raw=_shape(d)
        for q,row in zip(ops,rows,strict=True):
            _check_targets(row['targets'],q,raw)
        self.assertEqual(ops[0]['leg_mm'],ops[1]['leg_mm'])
        with self.assertRaises(ValueError):
            _check_targets(rows[1]['targets'],ops[0],raw)
        rows[0]['targets'][1]=deepcopy(rows[1]['targets'][1])
        self.assertFalse(verified(d,s))

    def test_hidden_underside_half_rim_and_non_tangent_outline(self):
        d,data=native()
        for kind in ('short','tilt','wrong_side','same_circle','wrong_area','view','half','lean','depth'):
            q=deepcopy(data)
            ring,cone=q['proof']['records'][0]['targets']
            if kind=='short':cone[2][0]+=.04
            if kind=='tilt':ring[1][2][2]=.01
            if kind=='wrong_side':ring[2][0][4][0]*=-1
            if kind=='same_circle':ring[1][3]-=.1
            if kind=='wrong_area':ring[2][0][2]*=.75
            if kind=='view':q['proof']['views']['turned']['type']=2
            if kind=='half':ring[1][-1]=pi
            if kind=='lean':cone[5][-1][-1]=pi/5
            if kind=='depth':
                for p in cone[2:4]:p[2]+=.5
            with self.subTest(kind=kind):
                self.assertFalse(verified(d,q))

    def test_face_axis_must_cover_each_selected_land_with_original_source(self):
        d=batch()
        for kind in ('short','offset','over','other','duplicate','invisible'):
            a=support(d)
            row=a['auxiliary'][0]
            axis=row['native_center']['axis']
            if kind=='short':axis[1][0]-=20
            if kind=='offset':axis[0][1]+=.02
            if kind=='over':axis[1][0]+=.02
            if kind=='other':row['targets'][0]=face(d['profile'],5)
            if kind=='duplicate':a['auxiliary'].append(deepcopy(row))
            if kind=='invisible':row['visible']=0
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                verify_axis(d,a)

    def test_resample_every_member_together_without_masking_other_faults(self):
        from process_turning_bevels import _Miss,_all_at_one_scale

        class Window:
            def __init__(self):
                self.states=[1.]
            def pan(self,value):
                self.states.append(('pan',value))
            def zoom(self,value):
                self.states.append(value)

        window=Window()
        seen=[]
        def probe():
            for member in ('first','second'):
                current=window.states[-1]
                seen.append((current,member))
                if (current,member) in ((1.,'first'),(2.,'second')):
                    raise _Miss
        self.assertEqual(_all_at_one_scale(window,probe),1.4)
        self.assertEqual(seen,[(1.,'first'),(2.,'first'),(2.,'second'),
                               (1.4,'first'),(1.4,'second')])
        def failed():
            raise ValueError('different rim')
        with self.assertRaisesRegex(ValueError,'different rim'):
            _all_at_one_scale(window,failed)
        self.assertEqual(window.states,[1.,2.,1.4])

    def test_incomplete_sampling_and_valid_pan_only_after_all_zooms(self):
        from process_turning_bevels import _Miss,_all_at_one_scale
        from unittest.mock import Mock
        w=Mock()
        def missed():
            raise _Miss
        def after_pan():
            if not w.pan.called:
                raise _Miss
        self.assertEqual(_all_at_one_scale(w,after_pan),1.)
        self.assertEqual(w.pan.call_count,1)
        self.assertGreaterEqual(w.zoom.call_count,1)
        with self.assertRaisesRegex(ValueError,'整组'):
            _all_at_one_scale(w,missed)

    def test_joint_move_only_when_best_two_shelves_collide(self):
        from process_turning_bevels import _together
        def entry(x,penalty):
            op=dict(tip=[x-4,0],elbow_mm=[x,4],outer_mm=[x+7,4],box=[x,4,x+7,7.5])
            return (False,0,penalty,0.,1.,1),op,None
        first,second=entry(20,0),entry(17,0)
        low,high=entry(42,1),entry(48,2)
        self.assertEqual(_together([[first,low],[second,high]]),[low[1],second[1]])
        self.assertEqual(_together([[first],[high]]),[first[1],high[1]])
        with self.assertRaises(ValueError):
            _together([[first],[second]])
