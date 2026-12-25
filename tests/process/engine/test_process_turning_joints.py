"""Physical arrow heads in a synthetic axial chain."""
from unittest import TestCase

from process_turning_joints import joints
from test_process_rough_stations import add, make


def fixture(left=1,right=0,*,reflect=False,reverse=False):
    data=dict(make(),stage='rough_turning',units='mm')
    if reflect:
        data['proof']['views'][data['view']]['transform'][0]=-1
        data['proof']['views'][data['view']]['transform'][8]=-1
    for key,first,last,side in (('overall',0,3,0),('a',0,1,left),('b',1,2,right)):
        if reverse:first,last=last,first
        add(data,key,first,last)
        entry=data['display'][key]
        entry['arrow']=side
        for i,h in enumerate(sorted(entry['dd']['arrows'])):
            h.extend([0.,(1-2*i)*(1-2*side),0.,0.,.00408,.001016,1])
    return data


class JointTests(TestCase):
    def test_order_and_reflection(self):
        for mirror in (False,True):
            for reverse in (False,True):
                r=joints(fixture(reflect=mirror,reverse=reverse),'F')
                self.assertEqual(len(r['pairs']),1)
                self.assertEqual(r['change'],['a','b'])
                a,b=sorted(r['jobs'],key=lambda j:j['ends'][0])
                self.assertEqual(a['styles'],[1,3])
                self.assertEqual(b['styles'],[3,1])
                self.assertEqual(a['ends'][1],b['ends'][0])
                self.assertEqual(a['name'],'b' if mirror else 'a')
                self.assertEqual(r['pairs'][0]['face'],1)

    def test_other_arrow_orders_and_automatic(self):
        for left in (0,1):
            for right in (0,1):
                d=fixture(left,right)
                for e in d['display'].values():
                    e['arrow']=3
                r=joints(d,'V')
                # The first span is only 4 mm on paper. A 4.08 mm head
                # from the neighbour would run through the far endpoint.
                self.assertEqual(r['complete'],left==right==0)
                self.assertEqual(len(r['jobs']),0 if left==right==0 else 2)
                if left==right==1:
                    self.assertEqual(r['pairs'][0]['reason'],'outer_stroke')

    def test_convergence_and_precision(self):
        d=fixture()
        r=joints(d,'U')
        for j in r['jobs']:
            for h,style in zip(sorted(d['display'][j['name']]['dd']['arrows']),j['styles']):
                h[8]=style
                h[1]+=.00000000000000001
                if style==3:h[3]=0
        again=joints(d,'U')
        self.assertEqual(again['jobs'],r['jobs'])
        self.assertTrue(again['complete'])

    def test_different_paper_level(self):
        d=fixture()
        row=d['display']['a']
        rec=d['proof']['records'][1]
        def level(v):return 34. if abs(v-30.)<1.e-8 else v
        for h in row['dd']['arrows']:h[1]=.034
        for line in rec['lines']:
            for p in line:p[1]=level(p[1])
        for seg in row['dd']['segs']:
            for i in (1,4):seg[i]=level(seg[i])
        self.assertEqual(joints(d,'V')['jobs'],[])

    def test_user_end_style(self):
        d=fixture()
        d['display']['a']['dd']['arrows'][1][8]=2
        with self.assertRaises(ValueError):joints(d,'Q')

    def test_no_guess_on_lost_target_or_inverted_head(self):
        d=fixture()
        d['display']['a']['dd']['arrows'][1][3]*=-1
        with self.assertRaises(ValueError):joints(d,'Q')
        d=fixture()
        d['proof']['records'][1]['targets'].pop()
        with self.assertRaises(ValueError):joints(d,'Q')
