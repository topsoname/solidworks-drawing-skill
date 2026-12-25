"""Interrupted surfaces, identical grooves and independent diameter verification."""
from copy import deepcopy
from itertools import product
from math import pi
from unittest import TestCase

from process_diameter_check import check_diameters
from process_diameter_groups import groups
from process_printed_size import printed_sizes
from process_rough_contour import trace
from process_rough_stations import _project
from process_turning_layout import proposed
from rough_profile_cases import solid, groove, twin
from test_process_chamfer_outline import face
from test_process_printed_size import length, label
from test_process_turning_tips import grooves,work


def evidence(request):
    shape=trace(request['profile'])
    mat=request['scene']['layout']['Q']['mat']
    plan=proposed(request)
    records=[]
    display={}
    for q in plan['dimensions']:
        if q['role']!='diameter':
            continue
        name='g'+str(len(display))
        k=plan['axis']
        r,d=length(q['value_mm'],view='turned',name=name)
        target,=q['targets']
        cylinder=face(request['profile'],q['face'])
        center=target['center']
        p=[int(i==shape['axis']) for i in range(3)]
        r['targets']=[['edge',['circle',center,p,target['radius'],2*pi],[cylinder]]]
        r['dimension']['axis']='vh'[k]
        prefix=q.get('prefix','')+'<MOD-DIAM>'
        r['dimension']['fields'][0]=d['prefix']=prefix
        label(r,d,q['text'].replace('Φ','<MOD-DIAM>'))
        r['lines']=[]
        for tip in q['tips']:
            a=tip[:]
            a[k]=_project(center,k,mat)
            r['lines'].append([a,tip])
        d['dd'].update(arrows=[[x*.001,y*.001]for x,y in q['tips']],
                       segs=[[*a,0.,*b,0.]for a,b in r['lines']])
        records.append(r)
        display[name]=d
    return dict(proof=dict(views={'turned':dict(transform=mat)},records=records),
                display=display,stage='rough_turning',units='mm')


def verify(data,raw,mode='auto'):
    visible=printed_sizes(data)
    groups=check_diameters(trace(raw),data['proof'],data['display'],'turned',
                           visible['sizes'],mode=mode)
    return visible,groups


class CommonDiameters(TestCase):
    def test_interrupted_not_raised_and_no_grouping_by_value_alone(self):
        self.assertEqual(groups(trace(twin())),[])
        g,=groups(trace(groove()))
        self.assertEqual(g['kind'],'interrupted')
        self.assertEqual(g['quantity'],1)
        x=trace(grooves())
        self.assertEqual([g['kind'] for g in groups(x)],['interrupted','interrupted','floors'])
        self.assertEqual(groups(x,'individual'),[])
        with self.assertRaises(ValueError):groups(x,'same_value')

    def test_all_views_preserve_eight_actual_measurements_in_four_labels(self):
        for axis,rev,vert in product(range(3),(False,True),(False,True)):
            request=work(axis=axis,reverse=rev,vertical=vert)
            data=evidence(request)
            before=deepcopy(data)
            visible,checked=verify(data,request['profile'])
            self.assertEqual(data,before)
            self.assertTrue(visible['complete'],visible['checkpoints'])
            self.assertTrue(checked['complete'],checked['checkpoints'])
            self.assertEqual(sorted(s['quantity']for s in visible['sizes']),[1,1,1,2])
            rows=checked['measurements']
            self.assertEqual(sorted(r['diameter'] for r in rows),[16,16,18,20,20,20,27,27])
            self.assertEqual(len({r['face'] for r in rows}),8)
            self.assertEqual(sum('representative'in r for r in rows),4)
            self.assertEqual(sum(bool(r['edges']) for r in rows),4)
            self.assertFalse(verify(data,request['profile'],'individual')[1]['complete'])

    def test_repeated_floor_tips_do_not_cross_larger_witnesses(self):
        from process_turning_tips import clearance
        for rev,vert in product((True,False),repeat=2):
            req=work(reverse=rev,vertical=vert)
            planned=proposed(req)
            floor,=[q for q in planned['dimensions'] if q.get('relation')=='floors']
            self.assertTrue(floor['avoid_witness'])
            self.assertFalse(floor['outside'])
            self.assertEqual(floor['text'],'2-Φ16')
            show=evidence(req)['display']
            wall,=[v for v in show.values() if v['value']==16.]
            k=floor['direction']
            for i,h in enumerate(wall['dd']['arrows']):
                h.extend([0.,0.,0.,0.,.00408,.001016,1])
                h[3+k]=1-2*i
            for v in show.values():
                if v is not wall:v['dd']['arrows']=[]
            self.assertTrue(clearance(show,'turned')['complete'])
            for h in wall['dd']['arrows']:
                h[3+k]*=-1
            result=clearance(show,'turned')
            self.assertFalse(result['complete'])
            self.assertEqual(len(result['checkpoints']),2)
            self.assertEqual({p['name'] for p in result['checkpoints']},{wall['name']})
            self.assertEqual(len({p['other'] for p in result['checkpoints']}),1)

    def test_individual_control_respects_separate_measurements(self):
        req=work()
        req['station_rule']['diameter_groups']='individual'
        data=evidence(req)
        visible,checked=verify(data,req['profile'],'individual')
        self.assertTrue(visible['complete'] and checked['complete'])
        self.assertEqual(len(visible['sizes']),8)
        self.assertFalse(verify(data,req['profile'],'auto')[1]['complete'])

    def test_other_side_of_slope_or_wrong_end_cannot_cover_the_gap(self):
        req=work()
        printed=evidence(req)
        for key in ('one_leg','both_legs','moved'):
            data=deepcopy(printed)
            record,=[r for r in data['proof']['records'] if r['dimension']['value']==.02]
            d=data['display'][record['name']]
            if key=='moved':
                record['targets'][0][1][1][0]+=4
            else:
                for i in range(1 if key=='one_leg' else 2):
                    record['lines'][i][0][0]+=1.
                    d['dd']['segs'][i][0]+=1.
            visible,checked=verify(data,req['profile'])
            self.assertTrue(visible['complete'])
            self.assertFalse(checked['complete'])

    def test_prefix_quantity_checked_against_current_geometry(self):
        req=work()
        for prefix in ('','1-','01-','3-','two-','2x','22-'):
            data=evidence(req)
            rec,=[r for r in data['proof']['records'] if r['dimension']['value']==.016]
            d=data['display'][rec['name']]
            rec['dimension']['fields'][0]=d['prefix']=prefix+'<MOD-DIAM>'
            label(rec,d,d['prefix']+'16')
            a,b=verify(data,req['profile'])
            self.assertFalse(a['complete'] and b['complete'])

    def test_a_changed_groove_bottom_requires_a_new_plan(self):
        data=evidence(work())
        for variant in ('width','diameter'):
            x,y=(32.75,8) if variant=='width' else (32.5,7.98)
            new=solid([(0,0),(0,13.5),(5.5,13.5),(6.5,12.5),(6.5,9),
                       (14.5,9),(14.5,12.5),(15.5,13.5),(18.5,13.5),(19.5,12.5),
                       (19.5,10),(23.5,10),(23.5,8),(27.5,8),(27.5,10),
                       (x,10),(x,y),(36.5,y),(36.5,10),(40.5,10),(42.5,8),(42.5,0)],
                      offset=(5,7,11))
            planned=groups(trace(new))
            if variant=='diameter':
                self.assertEqual(len(planned),2)
            else:
                self.assertEqual(planned[-1]['kind'],'floors')
                self.assertEqual(planned[-1]['quantity'],2)
                # The right rim still matches. The other end of its
                # measured cylindrical surface has moved by .25 mm.
                self.assertIn('轴向范围',verify(data,new)[1]['checkpoints'][0]['detail'])
            self.assertFalse(verify(data,new)[1]['complete'])

    def test_common_diameter_not_shared_width_or_corner(self):
        from test_process_repeated_roots import A,bank
        from test_process_turning_layout import job
        for axis,rev,vert in product(range(3),(False,True),(False,True)):
            def variant(**kw):
                return bank([A,(9,3,3,8),(10,2,2,8)],**kw)
            req=job(variant,axis=axis,reverse=rev,vertical=vert,ratio=1.)
            req['station_rule']=dict(mode='chain',datum='+'+'XYZ'[axis])
            req['paper']['frame']=[-40,-40,480,500]
            data=evidence(req)
            visible,checked=verify(data,req['profile'])
            self.assertTrue(checked['complete'],checked['checkpoints'])
            self.assertEqual(sorted(q['quantity']for q in visible['sizes']),[1,3])
            self.assertCountEqual([r['straight'][1]-r['straight'][0]
                    for r in checked['measurements'] if r['diameter']==28],[5,3,6])

    def test_opposite_limit_and_surface_area_on_actual_cylinder(self):
        for code in ('area','left','right'):
            req=work()
            data=evidence(req)
            r,=[r for r in data['proof']['records'] if r['dimension']['value']==.016]
            support,=r['targets'][0][2]
            if code=='area':
                support[2]+=.1
            else:
                support[3][0 if code=='left' else 3]+=.03
            result=verify(data,req['profile'])[1]
            self.assertFalse(result['complete'])
            self.assertIn('轴向范围',result['checkpoints'][0]['detail'])
