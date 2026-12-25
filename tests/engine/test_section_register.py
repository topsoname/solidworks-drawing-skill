from unittest import TestCase
import review_plan
from dimension_evidence import check


def full(**kw):
    return dict(dict(id='cut',kind='section_register',method='third',y_down=True,
                front=[30,10],parent=[30,80],section=dict(axis=30,face=50),
                rows=[dict(id='near',at=68,marks=dict(axis=30,face=48)),
                      dict(id='other',at=87,marks=dict(axis=30,face=50))]),**kw)


class Register(TestCase):
    def test_same_axis_different_stops(self):
        s=full(shown=dict(view='U',at=68,arrows=[[0,-1],[0,2]]))
        out=review_plan.review(dict(evidence_checks=[s]))
        row=out['evidence'][0]
        self.assertEqual(row['view'],'D')
        self.assertEqual(row['cut'],dict(id='other',at=87,axis='y',arrow=[0,1]))
        self.assertEqual(row['issues'],['wrong_parent','cut_location','cut_arrow_1'])
        self.assertIn('母图',out['ai_review']['tasks'][0]['reason'])
        s['shown']=dict(view='D',at=87,arrows=[[0,1],[0,3]])
        self.assertEqual(check(s)['issues'],[])

    def test_all_aligned_sides_and_coordinate_systems(self):
        for down in (True,False):
            for method in ('first','third'):
                sign=1 if method=='third' else -1
                y=-1 if down else 1
                for name,axis,v in [('R',0,1),('L',0,-1),('U',1,1),('D',1,-1)]:
                    delta=[0,0]
                    delta[axis]=v*(y if axis else 1)
                    parent=[sign*80*x for x in delta]
                    row=check(full(front=[0,0],parent=parent,method=method,y_down=down))
                    self.assertEqual(row['view'],name)
                    self.assertEqual(row['cut']['arrow'],delta)
                    self.assertEqual(row['cut']['axis'],'xy'[axis])

    def test_never_resolve_by_shown_or_guess_a_missing_landmark(self):
        obj=full(shown={'at':87})
        for obs in ({},{'axis':30},{'axis':30,'face':50}):
            obj['rows'][0]['marks']=obs
            row=check(obj)
            self.assertNotIn('cut',row)
            self.assertEqual(row['issues'],['cut_row_ambiguous'])
        row=check(full(section={'face':45}))
        self.assertEqual(row['issues'],['cut_row_missing'])
        self.assertNotIn('cut',row)

    def test_symbol_precedes_unlabelled_view(self):
        s=full(symbol=dict(ends=[[[0,-3],[0,3]],[[12,-6],[12,6]]],
                           circles=[[22,0,6],[22,0,3]]))
        self.assertIn('declared_conflict',check(s)['issues'])
        self.assertNotIn('view',check(s))
        del s['method']
        self.assertEqual(check(s)['view'],'U')
        s['parent']=[39,60]
        self.assertEqual(check(s)['issues'],['parent_not_aligned'])
        del s['symbol']
        with self.assertRaises(ValueError):check(s)
