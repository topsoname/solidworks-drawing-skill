"""Signed stations, independent measurements and non-driving totals."""
import unittest
from chain_constraints import audit, reconcile


def run(*,value=41.25):
    return [dict(axis='x',key='a',start='left',end='bore',value=16.375,limits=(-.1,.25)),
            dict(axis='x',key='b',start='right',end='bore',value=24.875,sign=-1,limits=(-.05,.2)),
            dict(axis='x',key='overall',start='left',end='right',value=value,limits=(-.2,.35))]


def fresh(rows):
    return [dict(view='F',edges=[r['start'],r['end']],axis='h',value=r['value'],
                 role='overall' if r['key']=='overall' else 'pitch',
                 _link=dict(start=r['start'],end=r['end'],axis='x',
                            sign=r.get('sign',1),measured=r['value'])) for r in rows]


class Constraints(unittest.TestCase):
    def test_reversed_measurement_and_combined_limits(self):
        r,=audit(run())
        self.assertEqual(r['via'],['a','b'])
        self.assertEqual(r['status'],'closed')
        self.assertEqual(r['path_mm'],[41.1,41.7])
        self.assertTrue(r['overlap'])
        self.assertFalse(r['within_limits'])
        t=run()
        t[1].pop('limits')
        self.assertNotIn('path_mm',audit(t)[0])

    def test_nominal_conflict_cannot_be_hidden_by_tolerance_overlap(self):
        r,=audit(run(value=41.3))
        self.assertTrue(r['overlap'])
        self.assertEqual((r['status'],r['gap_mm']),('conflict',.05))
        r,=audit(run(value=42.1))
        self.assertFalse(r['overlap'])
        rows=fresh(run(value=42.1))
        with self.assertRaises(ValueError):reconcile(rows,None)

    def test_negative_leg_uses_the_opposite_deviation(self):
        rows=run()
        rows[0].update(end='right',value=41.25)
        rows[2].update(end='bore',value=16.375)
        self.assertEqual(audit(rows)[0]['path_mm'],[16.075,16.675])

    def test_references_do_not_drive_even_if_encountered_first(self):
        a,b,c=run()
        c.pop('limits')
        c['reference']=True
        self.assertEqual(audit([c,b,a])[0]['status'],'reference')
        self.assertEqual(audit([c,a]),[])
        t=fresh([c,a,b])
        r=reconcile(t,None)
        self.assertTrue(r[0]['reference'])
        self.assertTrue(all('reference' not in k for k in r[1:]))

    def test_identity_does_not_follow_equal_values_or_projection(self):
        a,b,c=run()
        self.assertEqual(audit([a,b,dict(c,axis='y')]),[])
        self.assertEqual(audit([a,dict(b,end='rear bore'),c]),[])
        t=fresh([a,dict(a,key='other')])
        self.assertEqual(len(reconcile(t,[])),1)
        t=fresh([a,dict(a,key='other')])
        t[1]['view']='B'
        self.assertTrue(reconcile(t,[])[1]['reference'])

    def test_controlled_sizes_are_preserved(self):
        rows=fresh(run())
        for t in rows:t['spec']={'tol':1}
        issues=[]
        self.assertEqual(len(reconcile(rows,issues)),3)
        self.assertEqual(len(issues),1)
        self.assertFalse(any(t.get('reference') for t in rows))
        rows=fresh(run())
        rows[-1]['locked']=True
        out=reconcile(rows,None)
        self.assertFalse(out[-1].get('reference'))
        self.assertEqual(sum(bool(t.get('reference')) for t in out),1)

    def test_decisions_checked_before_writing(self):
        from types import SimpleNamespace as NS
        from shop_actions import preflight
        from shop_rules import face_key
        from association_guard import AssociationError
        scan=NS(faces=[])
        data=NS(views={'F':{'mat':[1.,0.,0.,0.,1.,0.,0.,0.,1.,.1,.2,0.,.5]}},
                G={'F':{}},A={'F':{}})
        selectors=[]
        for i,x in enumerate((0.,16.375,41.25)):
            f=dict(j=i,props=[1,0,0],code=[4001,100,[x,0,0,x,10,5]])
            data.A['F'][i]=[i,-1]
            data.G['F'][i]=[i,'l',100+x*.5,200,100+x*.5,205.,0,0,[x,0,0],[x,10,0]]
            scan.faces.append(f)
            selectors.append(dict(faces=[face_key(f)]))
        def size(a,b,length,**spec):
            return dict(kind='size',view='F',axis='h',value=length,spec=spec,
                        edges=[selectors[a],selectors[b]],xy=[11.,25.])
        d1,d2=size(0,1,16.375),size(2,1,24.875)
        self.assertEqual(preflight(data,scan,[d1,d2,size(0,2,41.25,reference=True)])[1],[2,1])
        with self.assertRaises(AssociationError):
            preflight(data,scan,[d1,d2,size(0,2,41.25)])
        with self.assertRaises(AssociationError):
            preflight(data,scan,[d1,size(2,1,24.9)])
        with self.assertRaises(ValueError):
            preflight(data,scan,[size(0,2,41.25,reference=True,tol=1)])
        data.G['F'][0][2]+=.7
        with self.assertRaises(AssociationError):preflight(data,scan,[d1])

    def test_physical_difference_without_a_closed_path(self):
        a,b,c=run()
        self.assertEqual(audit([dict(a,measured=16.875)])[0]['gap_mm'],-.5)
        for row in (dict(a,value=float('nan')),dict(b,sign=0),dict(c,limits=(.2,-.1)),
                    dict(a,reference=True),dict(a,end='left'),dict(b,measured=float('inf'))):
            with self.assertRaises(ValueError):audit([row])


if __name__=='__main__':
    unittest.main()
