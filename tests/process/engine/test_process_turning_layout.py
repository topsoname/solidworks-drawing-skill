from process_turning_layout import proposed
from test_process_turning_targets import case
from rough_profile_cases import blind, sleeve, stair, twin,solid
from itertools import product
def paper():
 return dict(frame=[0.,0.,255.,255.],reserved=[],style=dict(height=3.5,advance=2.0368,first=9.5,step=7.5,arrow=4.08,tail=4.45,arrow_width=1.016))

from copy import deepcopy
from math import dist
from unittest import TestCase

from process_turning_native import _check_targets, _shape, _read_position


def job(make=blind,**kwargs):
    return dict(case(make,**kwargs),paper=paper())


class TurningLayout(TestCase):
    def test_paper_projection_does_not_change_operational_controls(self):
        for shape,ax,v,r,ratio in product((blind,sleeve,stair,twin),range(3),(True,False),(True,False),(.6,1.,1.25)):
            with self.subTest(kind=shape.__name__,ax=ax,vertical=v,reversed=r,scale=ratio):
                data=job(shape,axis=ax,vertical=v,reverse=r,ratio=ratio,offset=(-20,-15,-18))
                backup=deepcopy(data)
                p=proposed(data)
                self.assertEqual(data,backup)
                self.assertEqual(p['axis'],int(v))
                self.assertEqual(p['section'],shape in (blind,sleeve))
                for op in p['dimensions']:
                    a,b=op['tips']
                    i=op['direction']
                    self.assertEqual(i,1-int(v) if op['role']=='diameter' else int(v))
                    self.assertEqual(a[1-i],b[1-i])
                    self.assertGreater(b[i],a[i])
                    self.assertAlmostEqual(dist(a,b),ratio*op['value_mm'],places=5)
                    self.assertTrue(all(0<=x<=255 for x in op['envelope']))
                    if op['role']=='depth' and shape==blind:
                        self.assertEqual(op['shift'],0.)
                        self.assertNotIn('jogs',op)
                        self.assertEqual(op['zone'],'cavity')
                        mid=(p['body'][1-i]+p['body'][3-i])/2
                        self.assertLess(abs(op['level']-mid),9*ratio)
                        self.assertTrue(op['outside'])
                        for tip,ref in zip(op['tips'],op['targets']):
                            coord=ref['ends'][0][ax]
                            self.assertAlmostEqual(tip[i],(125 if v else 100)+(-1 if r else 1)*ratio*coord)
                    if op['role']=='overall':
                        self.assertEqual(op['heads'],[1,1])

    def test_blocked_region_and_title_reservation(self):
        data=job()
        data['paper']['reserved']=[proposed(data)['body']]
        with self.assertRaises(ValueError):proposed(data)
        data['paper']['reserved']=[]
        data['paper']['frame']=[88,90,175,190]
        with self.assertRaises(ValueError):proposed(data)

    def test_group_of_short_and_long_measurements(self):
        data=job(stair)
        data['station_rule']['mode']='chain'
        dims=proposed(data)['dimensions']
        chain=[d for d in dims if d['role']=='shoulder']
        self.assertEqual([q['outside'] for q in chain],[False,True])
        self.assertEqual([q['heads'] for q in chain],[[1,3],[3,1]])
        self.assertEqual(chain[0]['tips'][1],chain[1]['tips'][0])

    def test_section_caption_and_external_obstacles_do_not_pull_the_floor_out_of_the_bore(self):
        req=job(blind)
        def depth():
            return next(x for x in proposed(req)['dimensions'] if x['role']=='depth')
        old=depth()
        a,b,c,_=proposed(req)['body']
        req['paper']['reserved']=[[a-1,b-9.,c+1,b-.2]]
        adjusted=depth()
        self.assertEqual(adjusted['zone'],'cavity')
        self.assertEqual(adjusted['level'],old['level'])
        self.assertEqual(adjusted['faces'],old['faces'])
        self.assertEqual(adjusted['shift'],old['shift'])
        self.assertEqual(adjusted['targets'],old['targets'])

    def test_same_display_does_not_substitute_a_reversed_cut_or_detached_dot(self):
        d=job(stair)
        d['station_rule']['mode']='chain'
        p=proposed(d)
        control=next(q for q in p['dimensions'] if 3 in q['heads'])
        st=p['style']
        heads=[[x*.001,y*.001,0.,1.-i*2,0.,0.,.00408,.001016,control['heads'][i]]
               for i,(x,y) in enumerate(control['tips'])]
        view=dict(position=control['position_mm'],dd=dict(arrows=heads[::-1],display=[['value',st['height']]]))
        _read_position(view,control,st)
        heads[1][8]=1
        with self.assertRaises(ValueError):_read_position(view,control,st)

    def test_unrelated_cut_at_equal_station(self):
        data=job()
        p=proposed(data)
        raw=_shape(data)
        op=next(d for d in p['dimensions'] if d['role']=='depth')
        actual=[]
        for ref in op['targets']:
            f=raw['by_id'][ref['face']]
            actual.append(['edge',['line',*ref['ends']],[['face',*f['code'],f['props']]]])
        _check_targets(actual,op,raw)
        fake=deepcopy(actual)
        fake[0][1][1][2]+=.1
        with self.assertRaises(ValueError):_check_targets(fake,op,raw)
        fake=deepcopy(actual)
        fake[0][2][0][4][0]*=-1
        with self.assertRaises(ValueError):_check_targets(fake,op,raw)
