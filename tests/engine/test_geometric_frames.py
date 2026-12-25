"""Round-trip the SW 2021 cell layout rather than flattened display strings."""
from unittest import TestCase,main
from association_guard import AssociationError
from geometric_frames import capture,cells,expected,label,normalize,preflight,write


class NativeFrame:
    def __init__(self):
        self.rows={}

    def SetFrameSymbols2(self,j,s,d,m,sd,*mods):
        self.rows[j]=dict(symbols=[s,m,*mods],dia=(d,sd))

    def SetFrameValues2(self,j,*values):
        self.rows[j]['fields']=values
        return True

    def GetFrameCount(self):return len(self.rows)
    def GetFrameSymbols3(self,j):return self.rows[j]['symbols']
    def GetFrameValues(self,j):return self.rows[j]['fields']
    def GetFrameDiameterSymbols(self,j):return self.rows[j]['dia']


def call(v):
    return v() if callable(v) else v


class FrameTests(TestCase):
    def test_single_common_numbered_and_ordered_cells(self):
        self.assertEqual(cells(''),())
        self.assertEqual(cells('BAC'),('B','A','C'))
        self.assertEqual(cells('A1'),('A1',))
        self.assertEqual(cells('A-B'),('A-B',))
        self.assertEqual(cells('A1-A2'),('A1-A2',))
        self.assertEqual(cells(['A1','A2']),('A1','A2'))
        self.assertEqual(cells(['AA','BB']),('AA','BB'))
        self.assertEqual(cells(['A1-A2','B','C']),('A1-A2','B','C'))
        for s in ['A-BC','A1-A2BC','AA','ABCD','A-','B B','1A','-A','A--B',
                  ['A','','C'],['A1-A2','A2'],['B','C','D','E'],['C','C'],None,1]:
            with self.assertRaises(AssociationError,msg=repr(s)):cells(s)
        for s in ('A-B','AB','Ax','1','',None,1):
            with self.assertRaises(AssociationError):label(s)

    def test_real_fields_and_compound_rows(self):
        gt=NativeFrame()
        prepared=normalize([['POSI','D0.1',['A1-A2','B','C']],['PERP','D0.02','A1-A2']],'axis')
        write(gt,prepared,call)
        self.assertEqual(gt.GetFrameValues(1),('0.1','','A1-A2','B','C'))
        self.assertEqual(gt.GetFrameValues(2),('0.02','','A1-A2','',''))
        self.assertEqual(capture(gt,call),expected(prepared))
        gt.rows[2]['symbols'][2]='unexpected'
        self.assertNotEqual(capture(gt,call),expected(prepared))

    def test_same_text_different_cells(self):
        class Wrong(NativeFrame):
            def GetFrameValues(self,j):return ('0.1','','A','AA','C')
        with self.assertRaises(AssociationError):
            write(Wrong(),normalize(('POSI','D0.1',['AA','A','C'])),call)

    def test_tolerance_zones(self):
        for code,n,ds,kind in [('STRAIGHT','D0.03','','axis'),('FLAT','0.015 CZ','','face'),
            ('PARA','0.02/100','A','plane'),('LPROF','0.1','','edge'),('SPROF','0.1','A','face'),
            ('SRUN','0.01','A','face'),('TRUN','0.01','A-B','face'),('CIRC','0.1','','surface'),
            ('CYL','0.08','','surface'),('POSI','0.05','AB','plane'),('POSI','D0.1','ABC','axis'),
            ('ANGULAR','0.05','A','plane'),('CONC','D0.01','A','axis')]:
            self.assertEqual(normalize([code,n,ds],kind),((code,n,cells(ds)),))
        for code,n,ds,kind in [('CYL','0.1','A','face'),('CIRC','D0.01','','face'),
            ('FLAT','0.1','','axis'),('PERP','D0.2','A','plane'),('PARA','0.2','','edge'),
            ('POSI','D0.1','ABC','face'),('POSI','D0.1','A','edge'),('STRAIGHT','0.01','A','edge'),
            ('PARA','DD0.03','A','axis'),('PARA','0.2/0','A','face'),('TRUN','0.2','','face'),
            ('FLAT','0','','face'),('FLAT','0.1mm','','face'),('UNKNOWN','0.5','A','face'),
            ('ANGULAR','0.5','A','other'),('FLAT',float('nan'),'','face')]:
            with self.assertRaises(AssociationError,msg=repr((code,n,ds,kind))):normalize([code,n,ds],kind)
        with self.assertRaises(AssociationError):normalize([('FLAT','0.1','')]*3)
        with self.assertRaises(AssociationError):normalize([[]])

    def test_unresolved_frames_queue_only_offending_items(self):
        from drawing_triage import build
        from geometric_frames import review_items
        correct=dict(kind='gtol',view='v',frames=[['PARA','0.03','A']])
        actions=[correct,dict(correct,frames=[['FLAT','0.04','A']]),dict(correct,feature='axis')]
        issues=list(review_items(actions))
        q=build(({},{}),{},extra=issues)
        self.assertEqual(q['by_route'],{'datum':2})
        self.assertEqual({r['evidence']['operation'] for r in q['tasks']},{1,2})

    def test_approval_before_any_write(self):
        dim=dict(kind='size',view='cut',id='pilot')
        control=dict(kind='gtol',view='cut',dimension='pilot',feature='axis',frames=[['PERP','D0.03','A']])
        face=dict(kind='gtol',view='cut',edge={'faces':['side']},frames=[['PARA','0.04','A']])
        base=dict(kind='datum',view='cut',edge={'faces':['support']},label='A')
        preflight([dim,control,face,base])
        for rows in [[dim,dict(control,feature='plane')],[control,dim],[face,dim,dim],
                     [dict(face,feature='axis')],[dim,dict(face,dimension='pilot')],[dict(base,label='A1-A2')],
                     [dim,dict(control,view='other')]]:
            with self.assertRaises(AssociationError):preflight(rows)


if __name__=='__main__':main()
