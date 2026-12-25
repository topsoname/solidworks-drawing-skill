"""Native axis identity, overhang and gaps on small anonymous turning examples."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_turning_axis import axis_plan,verify_axis
from rough_profile_cases import blind,sleeve,twin,stair
from test_process_turning_layout import job


def certificate(data):
    faces={q['j']:q for q in data['profile']['faces']}
    plan=axis_plan(data)
    k=plan['axis']
    rows=[]
    for i,s in enumerate(plan['segments']):
        refs=[]
        for op in s['targets']:
            f=faces[op['face']]
            typ,area,box=f['code']
            surface=['face',typ,area,box,[x*.001 for x in f['props']]]
            if op['kind']=='outline':
                refs.append(['silhouette',3001,*op['ends'],[],surface])
            else:
                refs.append(['edge',['line',*op['ends']],[surface]])
        x,y=s['ends']
        size=plan['extension_mm']
        points=[[val,plan['baseline']][::1 if not k else -1]for val in (x-size,y+size)]
        rows.append(dict(name='axis'+str(i),kind=15,view=plan['view'],targets=refs[::-1],
                         visible=1,native_center=dict(axis=points[::-1])))
    return dict(auxiliary=rows[::-1],model=dict(sha256=data['profile']['model_digest']),
                views={plan['view']:dict(config=data['profile']['config'],
                    transform=data['scene']['layout'][data['view']]['mat'])})


class NativeAxes(TestCase):
    def test_real_rims_on_each_projection_and_reversal(self):
        for shape,axis,v,r in product((blind,twin,stair,sleeve),range(3),(False,True),(False,True)):
            d=job(shape,axis=axis,vertical=v,reverse=r)
            original=deepcopy(d)
            proof=certificate(d)
            result=verify_axis(d,proof)
            self.assertTrue(result['complete'])
            self.assertEqual(d,original)
            self.assertTrue(all(2<=x<=5 for x in result['overhang_mm']))

    def test_plan_an_unbroken_axis_on_both_projections_of_the_same_lands(self):
        from process_turning_axis import coverage
        from process_turning_face_axis import _order
        cases=[
            ([(0,18.5),(19.5,40.5)],4.,[0,1],1),
            ([(0,18.5),(19.5,32.5),(32.5,36.5),(36.5,40.5)],4.05,[0,1,3],0),
            ([(0,6.5),(6.5,14.5),(14.5,18.5),(19.5,23.5),
              (23.5,27.5),(27.5,32.5),(32.5,36.5),(36.5,40.5)],4.55,[0,2,4,7],0)]
        for intervals,size,wanted,anchor in cases:
            for direction in (1,-1):
                def projected(pair):
                    return sorted(43.75+direction*x for x in pair)
                rows=sorted([dict(ends=projected(pair),straight=list(pair),face=i)
                             for i,pair in enumerate(intervals)],key=lambda r:r['ends'])
                actual,index=coverage(rows,projected((0,42.5)),2.,5.,single=True)
                self.assertEqual(actual,size)
                segments=[rows[i] for i in index]
                self.assertEqual(sorted(r['face'] for r in segments),wanted)
                order=_order(dict(segments=segments,extension_mm=actual))
                self.assertEqual(order[0]['face'],anchor)
                fixed,_=coverage(rows,projected((0,42.5)),2.,5.,5.,single=True)
                self.assertEqual(fixed,5.)

    def test_outer_wall_can_span_whole_section(self):
        q=axis_plan(job(sleeve))
        self.assertEqual(len(q['segments']),1)
        self.assertEqual(q['segments'][0]['straight'],[5,41])

    def test_minimize_native_segments_without_a_gap(self):
        data=job(twin,ratio=.4)
        q=axis_plan(data)
        self.assertEqual(q['extension_mm'],3.65)
        self.assertEqual(len(q['segments']),2)
        p=axis_plan(data,extension_mm=2.5)
        self.assertEqual(len(p['segments']),3)
        with self.assertRaises(ValueError):axis_plan(data,extension_mm=1.8)

    def test_adjacent_arc_cannot_replace_a_generator_at_a_shared_tangent(self):
        from process_turning_axis import _outline_pairs
        from process_turning_native import _shape
        data=job(twin)
        first=axis_plan(data)['segments'][0]
        row=next(x for x in certificate(data)['auxiliary'] if x['name']=='axis0')
        lower,upper=row['targets']
        arc=deepcopy(upper)
        arc[1]=3002
        # Same face ID and even the same endpoints must not substitute an arc.
        other=deepcopy(upper)
        other[5][2]/=2
        wrong=deepcopy(upper)
        wrong[3][2]+=.1
        items=[('arc',arc),('wrong',wrong),('other',other),('lower',lower),('upper',upper)]
        wanted=first['targets']
        profile=_shape(data)
        for order in (items,items[::-1],items[2:]+items[:2]):
            self.assertEqual(_outline_pairs(wanted,profile,order),['upper','lower'])
        for bad in (items[:-1],items+items[-1:]):
            with self.assertRaises(ValueError):_outline_pairs(wanted,profile,bad)

    def test_repick_only_bad_side_with_curve_and_support_identity(self):
        from process_turning_axis import _proven_pair
        from process_turning_native import _shape
        data=job(twin)
        seg=axis_plan(data)['segments'][0]
        row=next(x for x in certificate(data)['auxiliary'] if x['name']=='axis0')
        sides=row['targets'][::-1]
        attempts=[]
        def hit(i,ref,t):
            attempts.append((i,t))
            if t==.5:
                return ['silhouette',3002] if i==0 else None
            to_check=deepcopy(sides[i])
            if i==1 and t==.25:to_check[5][2]/=2
            return to_check
        self.assertTrue(_proven_pair(hit,seg,_shape(data)))
        self.assertEqual(attempts,[(0,.5),(0,.25),(1,.5),(0,.25),(1,.25),(0,.25),(1,.75)])
        self.assertFalse(_proven_pair(lambda i,r,t:sides[1-i],seg,_shape(data)))

    def test_retry_proves_all_flanks_before_insertion(self):
        from process_turning_axis import _preflight,_Miss
        events=[]
        def draw(x):events.append(round(x,3))
        def only_second(candidates):
            events.append('probe')
            if len(events)==1:raise _Miss()
        self.assertEqual(_preflight(draw,only_second,False),[1.,.824])
        self.assertEqual(events,['probe',.824,'probe'])
        events.clear()
        def other_fault(data):raise ValueError('wrong view')
        with self.assertRaisesRegex(ValueError,'wrong view'):_preflight(draw,other_fault,False)
        self.assertFalse(events)
        with self.assertRaises(_Miss):_preflight(draw,only_second,True)
        self.assertEqual(events,['probe'])

    def test_bad_silhouette_on_one_shoulder_restarts_every_pair(self):
        from process_turning_axis import _preflight, _Miss
        ratio=[1.]
        events=[]
        def redraw(x):ratio[0]=x
        def probe(displayed):
            for side in ('left','middle','right'):
                events.append((ratio[0],side,displayed))
                if ratio[0]==1. and side=='right' or ratio[0]==.824 and side=='left':
                    raise _Miss()
        self.assertEqual(_preflight(redraw,probe,False),[1.,.824,1.33])
        self.assertEqual([e[1] for e in events],['left','middle','right','left','left','middle','right'])
        self.assertTrue(all(item[-1] is None for item in events))
        def ambiguous(displayed):
            if displayed is None:
                raise _Miss()
            self.assertEqual(displayed,[])
            raise ValueError('duplicated silhouette')
        with self.assertRaisesRegex(ValueError,'duplicated silhouette'):
            _preflight(redraw,ambiguous,False)

    def test_two_short_centerlines_keep_dashes_distinct(self):
        for vertical,reverse in product((False,True),repeat=2):
            data=job(blind,ratio=.45,vertical=vertical,reverse=reverse)
            chosen=axis_plan(data)
            self.assertEqual(len(chosen['segments']),2)
            self.assertEqual(chosen['extension_mm'],2.)
            self.assertEqual(axis_plan(data,extension_mm=3.)['extension_mm'],3.)
            # No overlapping strokes to avoid on a single long cylinder.
            self.assertEqual(axis_plan(job(sleeve,ratio=.45))['extension_mm'],3.)

    def test_incomplete_and_duplicate_axes(self):
        for what in ('gap','double','missing','overhang','depth','support','misaligned','hidden'):
            data=job(twin,ratio=.4)
            p=certificate(data)
            a,b=p['auxiliary']
            if what=='gap':a['native_center']['axis'][1][0]+=1.
            if what=='double':p['auxiliary'].append(a)
            if what=='missing':p['auxiliary'].pop()
            if what=='overhang':b['native_center']['axis'][1][0]+=2.
            if what=='depth':a['targets'][0][2][2]+=1
            if what=='support':a['targets'][0][-1][2]*=.8
            if what=='misaligned':b['native_center']['axis'][0][1]+=1
            if what=='hidden':b['visible']=0
            with self.assertRaises(ValueError):verify_axis(data,p)
