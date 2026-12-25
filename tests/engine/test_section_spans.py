"""Physical station and trim checks on section-generated witnesses."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from test_plane_controls import setup,plan
from shop_actions import preflight
from shop_rules import face_key
from association_guard import AssociationError
from bore_actions import readback


def sample():
    s,h,d,ops=setup()
    step=dict(kind='span',id='block',mode='outside',faces=[face_key(f) for f in s.faces[:2]])
    return s,h,d,ops,step


class SpanTests(TestCase):
    def test_station_in_section_with_frame_and_hole(self):
        s,h,d,ops,q=sample()
        task=plan(s,h,d,ops+[q])[-1]
        self.assertEqual((task['axis'],task['value'],task['ids']),('h',22.,[17,45]))
        self.assertEqual(task['proof']['faces'],[0,1])
        self.assertEqual(plan(s,h,d,[q])[0],task)
        with self.assertRaises(AssociationError):plan(s,h,d,[q,dict(q,faces=q['faces'][::-1])])
        with self.assertRaises(AssociationError):plan(s,h,d,[dict(q,mode='gap')])
        task['value']=21.5
        with self.assertRaises(AssociationError):preflight(d,s,[task])

    def test_only_same_depth_and_unique_owners(self):
        for variant in ('step','depth','surface','untrimmed','oblique','stock','land','overlap','owner'):
            with self.subTest(variant=variant):
                s,h,d,ops,q=sample()
                g=d.G['a'][45]
                if variant=='depth':
                    g[6:8]=[1.,1.]
                    g[8][0]=g[9][0]=1.
                if variant=='step':g[8][2]=1.
                if variant=='surface':
                    s.face_at=lambda j:SimpleNamespace(GetClosestPointOn=lambda *p:(0.,.05,.09))
                if variant=='untrimmed':del s.face_at
                if variant=='oblique':d.views['a']['mat'][2]=-.9
                if variant=='stock':s.faces[0]['shop_stock']=True
                if variant=='land':q['carrier']=q['faces'][1]
                if variant=='overlap':
                    g[3],g[5],g[8][1],g[9][1]=124.,142.,-26.,-8.
                if variant=='owner':
                    s.faces.append(dict(s.faces[1],j=57,code=[4001,990,[-12,-30,0,12,30,0]]))
                with self.assertRaises(AssociationError):plan(s,h,d,[q])

    def test_half_mm_lip_can_measure_but_cannot_hold_frame(self):
        from plane_controls import candidates
        s,h,d,ops,q=sample()
        g=d.G['a'][17]
        g[3],g[8][1]=179.5,29.5
        self.assertEqual(plan(s,h,d,[q])[0]['value'],22.)
        self.assertFalse(list(candidates(d,s,0,'a')))

    def test_readback_rejects_same_size_on_wrong_section_plane(self):
        s,h,d,ops,q=sample()
        job=plan(s,h,d,[q])[0]
        link=dict(job['proof'],binding=('A','m1'))
        target=[['edge',['line']+deepcopy(pair[::-1])] for pair in link['ends'][::-1]]
        row=dict(kind=4,dimension=dict(type=2,axis='h',hole=False,value=.022),targets=target)
        by={('A','m1'):row}
        readback(by,[link],[])
        target[0][1][1][0]=1.
        with self.assertRaises(AssociationError):readback(by,[link],[])
