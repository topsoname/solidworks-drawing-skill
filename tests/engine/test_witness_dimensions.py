import unittest

from dimension_evidence import check
from chain_constraints import resolve
from witness_dimensions import tip
import review_plan


def triangle(x,y,k=1):
    return [[x-1,y+5*k],[x+1,y+5*k],[x,y]]


def flange():
    return dict(id='envelope',kind='witness_chain',direction=[0,1],epsilon=.25,
        stations=dict(upper=[0,20],shoulder=[1,46],axis=[10,150],sole=[27,194],foot=[3,202]),
        links=[dict(key='plate',tips=[triangle(32,20),triangle(32,46,-1)],value=9,limits=[-.2,.2]),
               dict(key='span',tips=[triangle(10,150,-1),triangle(10.1,46)],value=45,limits=[-.1,.3]),
               dict(key='radius',known=['axis','sole'],value=18,limits=[0,.2]),
               dict(key='foot',tips=[[51,194],[51,202]],value=3)],
        tips=[triangle(87,194,-1),triangle(87,20)],compare=72)


def angular():
    return dict(id='shoulder',kind='angle_witness',epsilon=.001,
                rays={'horizontal':[[-10,0],[50,0]],'upright':[[0,-5],[0,30]],
                      'incline':[[6,8],[36,48]]},
                tips=[[[7,-.4],[10,0],[7,.4]],[[6,8],[8,6],[8.48,6.64]]],
                targets=['horizontal','incline'],minor=True)


class WitnessReading(unittest.TestCase):
    def test_tip_order_and_ambiguity(self):
        a=triangle(12,13)
        for t in (a,a[::-1],a+[a[0]],a[1:]+a[:1],a[-1]):
            self.assertEqual(tip(t),12+13j)
        for t in ([[1,2]]*3,[[1,2],[4,2],[3,4]],[[1,2],[4,2],[11,39]],a+[[7,7]]):
            with self.assertRaises(ValueError):tip(t)

    def test_starts_under_plate_ends_before_foot(self):
        obj=flange()
        res=check(obj)
        self.assertEqual(res['issues'],[])
        self.assertEqual(res['expected'],72)
        self.assertEqual(res['path_mm'],[71.7,72.7])
        self.assertEqual(res['via'],['plate','span','radius'])
        self.assertEqual(res['stations'],['upper','sole'])
        self.assertEqual(res['attachments']['span']['matches'],[['axis'],['shoulder']])
        self.assertEqual(check(dict(obj,compare=63))['issues'],['reference_conflict'])
        self.assertEqual(check(dict(obj,direction=[0,-1]))['expected'],72)
        self.assertEqual(check(dict(obj,targets=['upper','foot']))['issues'],['target_mismatch'])
        obj['links'][1]['targets']=['upper','axis']
        self.assertEqual(check(obj)['issues'],['target_mismatch'])

    def test_rotated_nonuniform_segments_not_pixel_lengths(self):
        obj=flange()
        rot=complex(.6,.8)
        def f(p):
            z=complex(*p)*rot+19-27j
            return [z.real,z.imag]
        for k,v in obj['stations'].items():obj['stations'][k]=f(v)
        for r in [*obj['links'],obj]:
            if 'tips' in r:r['tips']=[list(map(f,t)) if type(t[0]) is list else f(t) for t in r['tips']]
        obj['direction']=[-.8,.6]
        self.assertEqual(check(obj)['expected'],72)
        self.assertIn('off_axis_tips',check(dict(obj,direction=[1,0]))['issues'])

    def test_oblique_witness_direction_distinct_from_arrow_axis(self):
        # A parallel projection in which extensions run down the page,
        # and the dimension line rises by one unit for every two right.
        q=dict(id='toe',kind='witness_chain',direction=[2,-1],
               extension_direction=[0,1],epsilon=.1,
               stations={'axis':[0,65],'slot':[40,80],'edge':[54,92]},
               tips=[[0,40],[54,13]],
               links=[dict(key='location',value=30,tips=[[0,25],[40,5]]),
                      dict(key='margin',value=12,known=['slot','edge'])])
        r=check(q)
        self.assertEqual(r['expected'],42)
        self.assertEqual(r['attachments']['location']['matches'],[['axis'],['slot']])
        self.assertEqual(check(dict(q,extension_direction=[0,-1]))['expected'],42)
        self.assertEqual(check(dict(q,direction=[-2,1]))['stations'],['edge','axis'])
        self.assertIn('target_mismatch',check(dict(q,targets=['axis','slot']))['issues'])
        self.assertIn('off_axis_tips',check(dict(q,tips=[[0,40],[54,20]]))['issues'])
        with self.assertRaises(ValueError):
            check(dict(q,extension_direction=[2,-1]))
        del q['extension_direction']
        self.assertIn('unsupported_tip',check(q)['issues'])

    def test_ambiguity_blocks_until_independent_support(self):
        obj=flange()
        for y,issue in [(20.1,'ambiguous_tip'),(19.75,'ambiguous_tip')]:
            obj['stations']['unrelated']=[54,y]
            res=check(obj)
            self.assertIn(issue,res['issues'])
            self.assertNotIn('expected',res)
        obj=flange()
        obj['links'][0]['reference']=True
        del obj['links'][0]['limits']
        res=check(obj)
        self.assertNotIn('expected',res)
        self.assertIn('missing_control',res['issues'])
        self.assertIn('unconnected_reference',res['issues'])
        obj['links'][1]['tips'][0]=[10,145]
        self.assertIn('unsupported_tip',check(obj)['issues'])
        obj=flange()
        obj['links'].append(dict(key='dup',value=59,known=['upper','axis']))
        self.assertIn('conflict',check(obj)['issues'])
        self.assertNotIn('expected',check(obj))

    def test_order_detects_hidden_telescope_without_guessing(self):
        obj=flange()
        obj['links'][1]['tips'][1]=triangle(10.1,20)
        # 45 to the axis now includes the shoulder. Do not add it again.
        res=check(obj)
        self.assertEqual(res['expected'],63)
        self.assertEqual(res['via'],['span','radius'])
        obj['links'][1]['value']=7
        res=check(obj)
        self.assertIn('contradictory_order',res['issues'])
        self.assertNotIn('expected',res)

    def test_existing_ledger_and_reverse_path(self):
        points=[dict(axis='h',start='top',end='web',value=17,key='t'),
                dict(axis='h',start='lip',end='web',value=3,key='base')]
        self.assertEqual(resolve(iter(points),'h','top','lip')['expected'],14)
        self.assertEqual(resolve(points,'h','lip','top')['expected'],-14)
        self.assertNotIn('expected',resolve(points,'x','top','lip'))

    def test_sweep_uses_actual_tips_and_carriers(self):
        args=angular()
        r=check(args)
        self.assertEqual(r['issues'],[])
        self.assertAlmostEqual(r['expected'],53.130102354156)
        self.assertEqual(r['vertex'],[0.,0.])
        self.assertEqual(check(dict(args,compare=90))['issues'],['reference_conflict'])
        self.assertEqual(check(dict(args,compare=53.13))['issues'],['within_reading_resolution'])
        r=check(dict(args,targets=['upright','incline']))
        self.assertIn('target_mismatch',r['issues'])
        self.assertNotIn('expected',r)
        args.pop('minor')
        self.assertIn('unspecified_sweep',check(args)['issues'])
        self.assertAlmostEqual(check(dict(args,through=[-10,0]))['expected'],306.869897645844)
        self.assertIn('off_arc',check(dict(args,through=[1,0]))['issues'])
        self.assertIn('ambiguous_sweep',check(dict(args,through=[6,8]))['issues'])
        args['tips'].reverse()
        self.assertAlmostEqual(check(dict(args,through=[-10,0]))['expected'],306.869897645844)

    def test_no_selecting_by_reference_or_nearness(self):
        obj=angular()
        obj['rays']['parallel']=[[0,0],[12,16]]
        self.assertIn('ambiguous_vertex',check(dict(obj,compare=53.13))['issues'])
        self.assertIn('ambiguous_tip',check(dict(obj,vertex=[0,0]))['issues'])
        obj=angular()
        obj['tips'][0]=[8,0]
        self.assertIn('different_radii',check(dict(obj,vertex=[0,0]))['issues'])
        self.assertIn('unsupported_vertex',check(obj)['issues'])
        obj['tips']=[[10,0],[10,0]]
        self.assertIn('indistinct_endpoints',check(dict(obj,vertex=[0,0]))['issues'])


    def test_wrong_arc_is_not_a_fallback_on_native_input(self):
        from math import radians
        from turret_polar import sector,point,carried_by_edges
        c=(70.,30.)
        p=lambda deg:point(c,20,radians(deg))
        def arc(m,n):
            return [0.]*4+[v*.001 for pt in [p(m),p(n),c] for v in (*pt,0.)]
        def head(deg):
            return [v*.001 for v in p(deg)]+[0.]*4+[.002]
        heads=[head(20),head(50)]
        outside=arc(50,80)
        self.assertIsNone(sector([outside],radians(30),p(65),heads))
        self.assertIsNone(sector([arc(20,50)],radians(30),p(35),heads[:1]))
        self.assertIsNone(sector([outside,arc(20,50)],radians(30),p(35)))
        for arcs in ([arc(20,50),outside],[outside,arc(20,25),arc(46,50)]):
            z=sector(arcs,radians(30),p(65),heads)
            self.assertAlmostEqual(z['start'],radians(20))
            z['tips']=[p(20),p(50)]
            def edge(angle):
                x,y=point((0.,0.),8,radians(angle))
                return ['edge',['line',[0,0,0],[x,y,0]],[]]
            a=[1,0,0,0,1,0,0,0,1,.07,.03,0.,2.]
            self.assertTrue(carried_by_edges(z,[edge(50),edge(20)],a))
            self.assertFalse(carried_by_edges(z,[edge(50),edge(80)],a))
            self.assertFalse(carried_by_edges(z,[edge(20),edge(20)],a))
            a[9]+=.001
            self.assertFalse(carried_by_edges(z,[edge(50),edge(20)],a))

    def test_offline_review(self):
        data=review_plan.example()
        data['evidence_checks']=[dict(flange(),compare=63),angular()]
        result=review_plan.review(data)
        self.assertEqual(result['ai_review']['by_route'],{'evidence':1})
        self.assertFalse(result['manufacturing_approved'])
        self.assertEqual(result['ai_review']['tasks'][0]['evidence']['via'],['plate','span','radius'])
