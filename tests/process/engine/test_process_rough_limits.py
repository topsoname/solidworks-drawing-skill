"""Signed stock tests with independent controls and a synthetic tapered blank."""
from copy import deepcopy
from itertools import product
from math import hypot, pi
from unittest import TestCase

from process_rough_limits import _axial, _diameter, _zones, _wall_zones, rough_limits, GRADE
from process_deferred_limits import root_sensitivity
from process_rough_contour import trace
from test_process_deferred_cone import trial
from test_process_printed_size import length
from rough_profile_cases import solid


def control():
    # Cylinder 24 x 30, end and diameter dimensions at 1:1.
    t=trial()
    report=t['profile']
    f=report['faces']
    v='long'
    sw=[1,0,0,0,1,0,0,0,1,.02,.05,0,1.]
    proof=dict(model=dict(sha256=report['model_digest']),
               views={v:dict(config='s',transform=sw)},records=[])
    a,d=length(30,v,'length')
    rim=['face',4002,*f[1]['code'][1:],[0.,0.,0.,-1.,0.,0.,.012]]
    refs=[['edge',['circle',[x,0.,0.],[1.,0.,0.],12.,2*pi],
           [['face',*f[j]['code'],f[j]['props']],rim]] for x,j in ((0,0),(30,2))]
    a['targets']=refs
    a['dimension']['axis']='h'
    a['lines']=[[[20.,62.],[20.,72.]],[[50.,62.],[50.,72.]],[[20.,70.],[50.,70.]]]
    d['dd']['arrows']=[[.02,.07],[.05,.07]]
    b,e=length(24,v,'diameter')
    b['targets']=[refs[1]]
    b['dimension']['axis']='v'
    b['dimension']['fields'][0]=e['prefix']='<MOD-DIAM>'
    b['text'][0][0]=e['text'][0]=e['dd']['display'][0][0]='<MOD-DIAM>24'
    b['lines']=[[[50.,38.],[62.,38.]],[[50.,62.],[62.,62.]],[[60.,38.],[60.,62.]]]
    e['dd']['arrows']=[[.06,.038],[.06,.062]]
    for record,display in ((a,d),(b,e)):
        display['dd']['segs']=[[*p,0.,*q,0.]for p,q in record['lines']]
        proof['records'].append(record)
    drawing=dict(stage='rough_turning',units='mm',axis=0,view=v,faces=f,profile=report,
                 proof=proof,display={'length':d,'diameter':e})
    return dict(basis=GRADE,gap=t['gap'],deferred=[t['deferred']],drawing=drawing)


def proof():
    measures=[]
    for a,b,n in ((0,9,'a'),(9,35,'b'),(58,70,'c'),(70,82,'d'),(0,82,'e')):
        measures.append(dict(name=n,ends=[a,b],printed_mm=str(b-a),reference=False))
    stations=[]
    pairs={}
    for i,(x,n) in enumerate(((0,-1),(9,-1),(35,1),(58,-1),(70,1),(82,1))):
        stations.append(dict(coordinate=x,normal=n,face=i))
        pairs[i]=dict(stock_mm=1.5,finished_mm=x-1.5*n)
    where={q['coordinate']:q['face'] for q in stations}
    for d in measures:
        d['faces']=[where[x] for x in d['ends']]
    return dict(measurements=measures,stations=stations),pairs


class StockChecks(TestCase):
    def test_proof_to_nominal_model(self):
        q=rough_limits(control())
        self.assertEqual('review_only',q['status'])
        self.assertFalse(q['guaranteed'] or q['released'] or q['approved'])
        self.assertEqual(['1.9','2.1'],q['deferred'][0]['fixed_shoulders_and_radius_mm'])
        self.assertEqual('2.9',q['opposing']['best_shared_upper_bound_mm'])
        self.assertEqual('2.8',q['axial'][0]['minimum_mm'])

    def test_missing_plan_does_not_substitute_a_journal(self):
        a=control()
        del a['deferred']
        q=rough_limits(a)
        self.assertEqual('hold',q['status'])
        self.assertEqual('limiting_cone',q['checkpoints'][0]['kind'])
        self.assertEqual([3.,27.],q['checkpoints'][0]['overlap']['interval_mm'])

    def test_direct_delta_and_world_rotation(self):
        a=trial(True)
        obs=a['gap']['observed']
        row=dict(diameter=24.,side='outer',straight=[0.,30.])
        zones=_zones(row,obs['stage'][1],obs,0)
        self.assertEqual([17.6,20.],zones[0]['diameters_mm'])
        self.assertEqual(2.,zones[0]['minimum_radial_mm'])

    def test_one_diameter_covers_two_lands_at_different_stations(self):
        obs=trial(True)['gap']['observed']
        stage={i:dict(obs['stage'][1],j=i) for i in (11,19)}
        base=dict(name='D',diameter=24.,side='outer')
        rows=[dict(base,face=11,straight=[0,4]),dict(base,face=19,straight=[26,30])]
        for order in (rows,rows[::-1]):
            by_face,by_name=_wall_zones(order,stage,obs,0)
            self.assertEqual(by_face[11][0]['interval_mm'],[3.,4])
            self.assertEqual(by_face[19][0]['interval_mm'],[26,27.])
            self.assertEqual({r['face']:r['minimum_radial_mm'] for r in by_name['D']},
                             {11:3.15,19:2.0})
        with self.assertRaises(ValueError):
            _wall_zones(rows+rows,stage,obs,0)

    def test_diameter_not_radial_and_correct_material_side(self):
        for side,d in [('outer',37),('inner',43)]:
            r=_diameter(dict(name='q',face=1,side=side,printed_mm='40'),dict(finished_mm=d,stock_mm=1.5))
            self.assertEqual(['1.35','1.65'],r['range_mm'])
            self.assertEqual('39.7' if side=='outer' else '40.3',r['limiting_sizes_mm']['q'])

    def test_scope_and_rebuild(self):
        a=control()
        a['basis']='default'
        with self.assertRaises(ValueError):
            rough_limits(a)
        a=control()
        a['drawing']['proof']['model']['sha256']='c'*64
        with self.assertRaises(ValueError):
            rough_limits(a)
        a=control()
        del a['drawing']['display']['length']
        self.assertEqual('hold',rough_limits(a)['status'])

    def test_compare_independent_permutations_of_control_limits(self):
        stations,pairs=proof()
        axial,shift,missing=_axial(stations,pairs)
        self.assertFalse(missing)
        cases=[]
        best=[]
        for s in product((-1,1),repeat=5):
            a,b,c,d,e=[k*x for k,x in zip(s,(.2,.2,.2,.2,.3))]
            offsets=[0,a,a+b,e-d-c,e-d,e]
            n=[-1,-1,1,-1,1,1]
            for i,r in enumerate(axial):
                row=[1.5+(v-offsets[i])*sign for v,sign in zip(offsets,n)]
                if i>=len(cases):cases.append([])
                cases[i].append(row)
            best.append(1.5+(min(v for v,k in zip(offsets,n) if k>0)-
                             max(v for v,k in zip(offsets,n) if k<0))/2)
        for rows,r in zip(cases,axial):
            self.assertAlmostEqual(min(min(x) for x in rows),float(r['minimum_mm']))
            for values,plane in zip(zip(*rows),r['planes']):
                self.assertAlmostEqual(min(values),float(plane['range_mm'][0]))
                self.assertAlmostEqual(max(values),float(plane['range_mm'][1]))
        self.assertAlmostEqual(min(best),float(shift['best_shared_upper_bound_mm']))

    def test_root_with_live_callout_and_endpoint_limits(self):
        report=solid([(0,0),(0,20),(8,20),(8,14),(10,12),(35,12),(35,0)],{3:(10,14)})
        profile=trace(report)
        first,second=profile['segments']
        diameters=[dict(s,printed_mm=str(s['diameter']),face=s['wall_face']) for s in (first,second)]
        cone=dict(product_interval_mm=[6.,32.],cone_diameters_mm=[20.,17.4],
                  radial_minimum_mm=4.2-2*hypot(1,.05))
        radii=dict(verified=[dict(members=[3],display='R2',name='corner')],complete=True)
        sizes=[dict(kind='radius',name='corner',printed_mm='2')]
        planes=[dict(station_mm=x,face=f,normal=1,product_station_mm=x-1.,range_mm=gap)
                for f,x,gap in ((0,0,[1,1]),(2,8,[.8,1.2]),(5,35,[.7,1.3]))]
        cases=[dict(anchor_mm=0.,anchor_face=0,planes=planes)]
        result=root_sensitivity(profile,cone,diameters[1],diameters,radii,sizes,cases)
        limits=result['limits'][0]
        self.assertEqual('size_only',limits['status'])
        # Independent minimum on the complete circular quadrant for every
        # combination. A root is not a sharp shoulder at the nominal station.
        from math import cos,sin
        values=[]
        for d,x,r in product((23.8,24.2),(7.8,8.2),(1.8,2.2)):
            values.append(min(d/2+r*(1-sin(t))-10+.05*(x-6+r*(1-cos(t)))
                              for t in (i*pi/4000 for i in range(2001))))
        for v,w in zip((min(values),max(values)),limits['radial_mm']):
            self.assertAlmostEqual(v,float(w),places=6)
        # An independent recess floor at the same X is not the taper shoulder.
        planes.append(dict(planes[1],face=8,range_mm=[-2,2]))
        self.assertEqual(result,root_sensitivity(profile,cone,diameters[1],diameters,radii,sizes,cases))
        planes[1]['range_mm']=[-2,1.2]
        other=root_sensitivity(profile,cone,diameters[1],diameters,radii,sizes,cases)
        self.assertEqual('transition_changes',other['limits'][0]['status'])

    def test_wrong_quantity_correspondence(self):
        a=control()
        a['deferred'].append(deepcopy(a['deferred'][0]))
        with self.assertRaises(ValueError):
            rough_limits(a)
