"""Two areas of the same infinite plane can require independent cutting depths."""
from test_process_rough_stations import add,make
from rough_profile_cases import solid
from process_rough_stations import review
from process_rough_limits import _axial
from unittest import TestCase


def coplanar(axial=10):
 p=solid([(axial,0),(axial,8),(0,8),(0,14),(10,14),(10,20),(25,20),(25,0)])
 p.update(model_digest='d'*64,config='fixture')
 d=make()
 d.update(faces=p['faces'],profile=p)
 d['proof'].update(model=dict(sha256=p['model_digest']))
 d['proof']['views'][d['view']].update(config=p['config'])
 add(d,'overall',2,6)
 add(d,'step',2,4)
 return d


class IndependentShoulderTests(TestCase):
    def test_step_does_not_prove_the_bore_floor(self):
        for station in (8,10,12):
            d=coplanar(station)
            r=review(**d)
            self.assertFalse(r['complete'])
            miss,=[m for m in r['checkpoints'] if m['kind']=='direct_missing']
            self.assertEqual(miss['ends'],[0,station])
            if station==10:
                self.assertEqual(miss['faces'],[2,0])
            add(d,'depth',0,2)
            q=review(**d)
            self.assertTrue(q['complete'],q['checkpoints'])
            self.assertEqual([x['faces'] for x in q['measurements']],[[2,6],[2,4],[2,0]])

    def test_shared_coordinate_is_not_a_unique_user_datum(self):
        d=coplanar()
        add(d,'depth',0,2)
        with self.assertRaisesRegex(ValueError,'one physical face'):
            review(**d,required=[(0,10)])
        add(d,'copy',2,0)
        hit,=review(**d)['checkpoints']
        self.assertEqual(hit['kind'],'repeated')
        self.assertEqual(hit['names'],['depth','copy'])

    def test_independent_size_variations_remain_separate(self):
        d=coplanar()
        add(d,'depth',0,2)
        r=review(**d)
        pairs={p['face']:dict(stock_mm=1.,finished_mm=p['coordinate']-p['normal'])
               for p in r['stations']}
        anchors,opposing,pending=_axial(r,pairs)
        self.assertFalse(pending)
        self.assertEqual(len(anchors),4)
        for point,other in ((0,4),(4,0)):
            item,=[a for a in anchors if a['anchor_face']==point]
            by_id={v['face']:v for v in item['planes']}
            self.assertEqual(item['anchor_mm'],10)
            self.assertEqual(by_id[point]['range_mm'],['1','1'])
            self.assertEqual(by_id[other]['range_mm'],['0.6','1.4'])
            self.assertEqual(set(by_id[other]['coefficients']),{'depth','step'})
        # Changing an edge identity without changing the nominal numbers
        # cannot silently turn the two controls back into one.
        r['measurements'][-1]['faces']=[2,4]
        with self.assertRaises(ValueError):
            _axial(r,pairs)
