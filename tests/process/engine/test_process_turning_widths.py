"""Independent controls remain independent after width labels are combined."""
from copy import deepcopy
from itertools import product
from math import pi
from unittest import TestCase

from process_rough_limits import _graph, _paths, _chain
from process_rough_stations import readback, _project
from process_rough_contour import trace
from process_turning_controls import scheme
from process_turning_layout import proposed
from process_turning_widths import groups, printed
from test_process_chamfer_outline import face
from test_process_printed_size import length, label
from test_process_turning_layout import job
from test_process_repeated_roots import bank,A


def example(shapes,*,datum='+',mode='auto',axis=0,ratio=1.,**kw):
    def make(**args):
        return bank(shapes,**args)
    request=job(make,axis=axis,ratio=ratio,**kw)
    request['station_rule']=dict(mode='chain',datum=datum+'XYZ'[axis],width_groups=mode)
    request['paper']['frame']=[-350,-350,500,500]
    return request


def observations(request):
    raw=request['profile']
    plan=proposed(request)
    view=plan['view']
    axis=trace(raw)['axis']
    mat=request['scene']['layout'][request['view']]['mat']
    k=plan['axis']
    proof=dict(views={view:dict(transform=mat,config=raw['config'])},records=[],
               model=dict(sha256=raw['model_digest']))
    display={}
    for op in plan['dimensions']:
        if op['role']=='diameter':
            continue
        name='w'+str(len(display))
        r,d=length(op['value_mm'],view=view,name=name)
        prefix=op.get('prefix','')
        r['dimension']['fields'][0]=d['prefix']=prefix
        r['dimension']['axis']='hv'[k]
        label(r,d,op['text'])
        r['targets']=[]
        r['lines']=[op['tips']]
        for t,tip in zip(op['targets'],op['tips']):
            pt=t['center']
            radius=t['radius']
            normal=[int(i==axis) for i in range(3)]
            rim=['circle',pt,normal,radius,2*pi]
            r['targets'].append(['edge',rim,[face(raw,f) for f in t['adjacent']]])
            c=_project(pt,1-k,mat)
            origin=tip[:]
            origin[1-k]=c+(1 if tip[1-k]>c else -1)*radius*mat[12]
            r['lines'].append([origin,tip])
        d['dd'].update(arrows=[[x*.001,y*.001]for x,y in op['tips']],
                       segs=[[*a,0.,*b,0.]for a,b in r['lines']])
        proof['records'].append(r)
        display[name]=d
    return dict(profile=raw,faces=raw['faces'],view=view,proof=proof,display=display,
                stage='rough_turning',units='mm',axis=axis,station_rule=request['station_rule'])


def envelopes(request):
    report=readback(observations(request))
    assert report['complete'],report['checkpoints']
    coords={k['face']:k['coordinate']for k in report['stations']}
    tree,marks=_graph(report['measurements'],coords)
    assert len(marks)==len(coords)-1
    spans={}
    for f in coords:
        for g,path in _paths(tree,f).items():
            if coords[f]<coords[g]:
                v=_chain(marks,path,0)
                spans[f,g]=v
    return spans


class WidthSets(TestCase):
    def test_direction_and_scope(self):
        for n,datum,axis,rev,vert in product((2,3,7),'+-',range(3),(True,False),(True,False)):
            req=example([A]*n,datum=datum,axis=axis,reverse=rev,vertical=vert)
            before=deepcopy(req)
            doc=observations(req)
            self.assertEqual(req,before)
            report=readback(doc)
            self.assertTrue(report['complete'],report['checkpoints'])
            rows=report['measurements']
            self.assertEqual(len(rows),2*n+1)
            self.assertEqual(len({tuple(r['faces'])for r in rows}),2*n+1)
            sizes=[v['text'][0] for v in doc['display'].values()]
            self.assertCountEqual(sizes,[str(15*n+25),str(n)+'×9',
                        '6' if n==2 else str(n-1)+'×6','14'if datum=='+'else'17'])
            self.assertEqual(len([r for r in rows if 'representative'in r]),2*n-3)
            self.assertFalse(any(r['paper_shift'] for r in rows if 'representative'in r))

    def test_axial_envelopes_match_individual_control_for_every_pair(self):
        for n,sign in product((2,3,7),'+-'):
            linked=envelopes(example([A]*n,datum=sign))
            separate=envelopes(example([A]*n,datum=sign,mode='individual'))
            self.assertEqual(len(linked),(2*n+2)*(2*n+1)//2)
            for pair in linked:
                a,b=linked[pair],separate[pair]
                for field in ['range_mm','nominal_mm']:
                    self.assertEqual(a[field],b[field])
                self.assertEqual(len(a['coefficients']),len(b['coefficients']))
                self.assertTrue(all(abs(float(v))==1 for v in a['coefficients'].values()))

    def test_one_omitted_width_can_change_independently(self):
        request=example([A]*3)
        first=min(trace(request['profile'])['segments'],key=lambda s:s['ends'])
        self.assertEqual(first['span'],17.)
        interval=envelopes(request)[tuple(first['planes'])]
        low,high=interval['range_mm']
        self.assertEqual(len(interval['coefficients']),7)
        self.assertEqual([low,high],['15.7','18.3'])

    def test_shape_and_explicit_controls(self):
        request=example([A,(9,3,3,8),A])
        self.assertEqual(proposed(request)['width_layout'],'grouped')
        for value in [dict(ends_mm=[22.,31.]),dict(ends_mm=[31.,37.])]:
            copy=deepcopy(request)
            copy['station_rule']['direct_segments']=[value]
            self.assertFalse(proposed(copy).get('width_groups'))
        changed=example([A,(10,2,2,8),A])
        self.assertFalse(proposed(changed).get('width_groups'))
        changed['station_rule'].update(width_groups='same_numbers')
        with self.assertRaises(ValueError):
            proposed(changed)
        for mode in ('common','mixed'):
            request['station_rule']=dict(mode=mode,datum='+X')
            if mode=='mixed':request['station_rule']['from_end_mm']=[37.]
            self.assertFalse(proposed(request).get('width_groups'))

    def test_no_bad_quantity_or_single_representative_can_cover_the_run(self):
        for token in ('','1×','03×','2×','4×','3-','3x','3××','3 ×'):
            data=observations(example([A]*3))
            record,=[r for r in data['proof']['records'] if r['dimension']['fields'][0]=='3×']
            row=data['display'][record['name']]
            record['dimension']['fields'][0]=row['prefix']=token
            label(record,row,token+'9')
            result=readback(data)
            if token=='3 ×':
                self.assertTrue(result['complete'])
            else:
                self.assertFalse(result['complete'])
        data=observations(example([A]*3))
        data['station_rule']['width_groups']='individual'
        self.assertFalse(readback(data)['complete'])
        del data['station_rule']
        self.assertFalse(readback(data)['complete'])

    def test_invalidated_member_in_the_middle_of_repeated_grooves(self):
        original=observations(example([A]*3))
        changed=observations(example([A,(10,2,2,8),A]))
        for key in ('profile','faces'):
            original[key]=changed[key]
        self.assertFalse(readback(original)['complete'])

    def test_narrow_space_keeps_individual_control(self):
        request=example([A]*3,ratio=.7)
        p=proposed(request)
        self.assertEqual(p['width_layout'],'individual')
        self.assertTrue(p['width_reason'])
        self.assertEqual([q['text'] for q in p['dimensions']if q['role']=='shoulder'],
                         ['9','6','9','6','9','14'])
        self.assertTrue(readback(observations(request))['complete'])
