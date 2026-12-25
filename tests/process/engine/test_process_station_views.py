"""A physical shoulder cannot be substituted for a bore surface in another view."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_rough_stations import readback
from test_process_independent_shoulders import coplanar
from test_process_rough_stations import add


def transfer(data, name, view='detail', reverse=True, vertical=True, scale=2.):
    """Reproject the real witnesses, dimensions and display to another sheet position."""
    proof=data['proof']
    info=deepcopy(proof['views'][data['view']])
    sign=-1 if reverse else 1
    # The paper origin in the input test view is (20,51) with scale 1:2.
    mat=([0,sign,0,1,0,0,0,0,-sign] if vertical else [sign,0,0,0,1,0,0,0,sign])
    info['transform']=mat+[.161,.109,0.,scale]
    proof['views'][view]=info
    rec,=[r for r in proof['records']if r['name']==name]
    d=data['display'][name]
    rec['view']=d['view']=view
    def xy(p):
        u,v=sign*2*scale*(p[0]-20),2*scale*(p[1]-51)
        x,y=(v,u) if vertical else (u,v)
        return [161+x,109+y]
    rec['lines']=[[xy(a),xy(b)]for a,b in rec['lines']]
    d['dd']['segs']=[[*a,0.,*b,0.]for a,b in rec['lines']]
    d['dd']['arrows']=[[x/1000 for x in xy([1000*u,1000*v])]for u,v in d['dd']['arrows']]
    rec['dimension']['axis']='v' if vertical else 'h'
    text=d['dd']['display'][0]
    text[2:]=[xy(text[2]),pi/2 if vertical else 0.]
    rec['placement']=[text[2:]]
    return rec,d


def parts(**kw):
    d=coplanar()
    d.update(stage='rough_turning',units='mm',station_rule=dict(mode='common',datum='-X'))
    add(d,'depth',2,0)
    transfer(d,'depth',**kw)
    return d


class StationViews(TestCase):
    def test_join_scaled_reversed_and_vertical_details_by_actual_planes(self):
        for sign in (False,True):
            for vertical in (False,True):
                for scale in (.25,2.):
                    d=parts(reverse=sign,vertical=vertical,scale=scale)
                    d['proof']['records'].reverse()
                    result=readback(d)
                    self.assertTrue(result['complete'],result['checkpoints'])
                    self.assertEqual(result['longitudinal_views'],['longitudinal','detail'])
                    rows={r['name']:r for r in result['measurements']}
                    self.assertEqual(rows['step']['span'],rows['depth']['span'])
                    self.assertEqual(rows['step']['faces'],[2,4])
                    self.assertEqual(rows['depth']['faces'],[2,0])
                    self.assertEqual(rows['depth']['view'],'detail')
                    self.assertFalse(result['released'] or result['approved'])
                    self.assertEqual(result['datum']['recesses'][0]['depth_mm'],10)
                    self.assertEqual({r['view']for r in result['datum']['stations']},{'detail','longitudinal'})

    def test_wrong_coplanar_reference_with_all_labels_unchanged(self):
        d=parts()
        # Equal lengths, same model station. Swapping targets alone does not prove the witness.
        depth=d['proof']['records'][-1]
        depth['targets']=deepcopy(d['proof']['records'][1]['targets'])
        check=readback(d)
        self.assertFalse(check['complete'])
        self.assertIn(('association','detail','depth'),
            [(v['kind'],v.get('view'),v.get('name')) for v in check['checkpoints']])

    def test_second_control_of_the_same_step_is_not_the_missing_floor(self):
        d=parts()
        d['proof']['records'].pop()
        del d['display']['depth']
        add(d,'also',2,4)
        transfer(d,'also')
        result=readback(d)
        repeated,=[p for p in result['checkpoints'] if p['kind']=='repeated']
        self.assertEqual(repeated['views'],['longitudinal','detail'])
        self.assertEqual(repeated['faces'],[2,4])
        self.assertTrue(any(p.get('face')==0 and p['kind']=='unlocated_station'
                            for p in result['checkpoints']))

    def test_opposite_origin_even_when_all_stations_are_connected(self):
        d=parts()
        d['proof']['records'].pop()
        del d['display']['depth']
        add(d,'inverse',6,0)
        transfer(d,'inverse')
        r=readback(d)
        self.assertFalse(r['complete'])
        self.assertIn('unexpected_span',[p['kind']for p in r['checkpoints']])
        self.assertNotIn('unlocated_station',[p['kind']for p in r['checkpoints']])

    def test_equal_native_names_must_have_their_own_view(self):
        d=parts()
        d['display']['step']['view']=d['view']
        d['display']['depth']['name']=d['proof']['records'][-1]['name']='step'
        self.assertTrue(readback(d)['complete'])
        del d['display']['depth']['view']
        self.assertIn('ambiguous_view',[p['kind'] for p in readback(d)['checkpoints']])

    def test_display_must_belong_to_its_actual_view_and_config(self):
        d=parts()
        d['display']['depth']['view']=d['view']
        self.assertFalse(readback(d)['complete'])
        d=parts()
        d['proof']['views']['detail']['config']='before machining'
        self.assertIn('station_configuration',[p['kind'] for p in readback(d)['checkpoints']])
        d=parts()
        del d['proof']['views']['detail']
        self.assertIn('missing_view',[p['kind'] for p in readback(d)['checkpoints']])

    def test_legacy_unique_names_and_no_false_cross_view_closure(self):
        d=parts()
        del d['display']['depth']['view']
        add(d,'ref',2,4,reference=True)
        transfer(d,'ref',view='reflected',vertical=False)
        self.assertTrue(readback(d)['complete'])
        add(d,'loop',0,6)
        transfer(d,'loop',view='long detail',vertical=False)
        r=readback(d)
        cycle,=[p for p in r['checkpoints'] if p['kind']=='closed_chain']
        self.assertEqual(set(cycle['views']),{d['view'],'detail','long detail'})

    def test_end_view_does_not_become_axial_via_its_horizontal_sizes(self):
        d=parts()
        add(d,'diameter',2,4)
        rec,v=transfer(d,'diameter',view='face',vertical=False)
        d['proof']['views']['face']['transform'][:9]=[0,0,1,0,1,0,-1,0,0]
        r=readback(d)
        self.assertTrue(r['complete'])
        self.assertNotIn('face',r['longitudinal_views'])

    def test_same_label_different_dimensions_keep_two_independent_stock_terms(self):
        from process_rough_limits import _axial, _axial_key, _locate
        from process_stock_review import review
        from process_rough_contour import trace
        def stock(data):
            result=readback(data)
            self.assertTrue(result['complete'],result['checkpoints'])
            pairs={p['face']:dict(stock_mm=2.,finished_mm=p['coordinate']-2*p['normal'])
                   for p in result['stations']}
            groups,conflict,missing=_axial(result,pairs)
            self.assertFalse(missing)
            terms={_axial_key(d):d for d in result['measurements']}
            self.assertEqual(len(terms),3)
            a=dict(view=data['view'],scope='sample',axial=groups,opposing=conflict,radial=[],
                   deferred=[],controls=dict(axial=result['measurements']),checkpoints=[])
            a['stock_review']=review(a,terms,2.)
            _locate(a,data,trace(data['profile']))
            return groups,a['stock_review']
        d=coplanar(8)
        d.update(stage='rough_turning',units='mm',station_rule=dict(mode='common',datum='-X'))
        add(d,'depth',2,0)
        expected,v=stock(d)
        rec,x=transfer(d,'depth')
        d['display']['step']['view']=d['view']
        rec['name']=x['name']='step'
        groups,w=stock(d)
        self.assertEqual([g['minimum_mm']for g in expected],[g['minimum_mm']for g in groups])
        self.assertEqual(v['opposing']['sum_mm'],w['opposing']['sum_mm'])
        self.assertEqual({(l['view'],l['printed']) for item in w['attention']
                          for l in item['locations'] if l['name']=='step'},
                         {('detail','8'),('longitudinal','10')})

    def test_short_contact_explanation_uses_the_right_view_not_last_name_wins(self):
        from process_turning_lands import working_lengths, _explain
        from process_rough_contour import trace
        d=coplanar(8)
        d.update(stage='rough_turning',units='mm',station_rule=dict(mode='common',datum='-X'))
        add(d,'depth',2,0)
        rec,x=transfer(d,'depth')
        d['display']['step']['view']=d['view']
        rec['name']=x['name']='step'
        r=readback(d)
        profile=trace(d['profile'])
        ctr=dict(axial=r['measurements'],diameter=[],chamfer=[],printed=[])
        mins=[]
        for seg in profile['segments']:
            j=seg['wall_face']
            ctr['diameter'].append(dict(face=j,name='d'+str(j),printed_mm=str(seg['diameter'])))
            mins.append(dict(face=j,minimum_mm=100))
        for v in ctr['axial']:
            ctr['printed'].append(dict(view=v['view'],kind='length',name=v['name'],
                                       reference=False,text=v['printed_mm']))
        cal=working_lengths(profile,ctr,mins)
        _explain(cal,dict(view=d['view'],controls=ctr))
        labels={(t['view'],t['text'],tuple(t['planes'])) for p in cal['checkpoints']
                for t in p['contributors'] if t['name']=='step'}
        self.assertEqual(labels,{('detail','8',(2,0)),('longitudinal','10',(2,4))})
