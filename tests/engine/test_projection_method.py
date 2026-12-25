from unittest import TestCase
from dimension_evidence import check
import review_plan

FIRST=dict(ends=[[[0,-3],[0,3]],[[12,-6],[12,6]]],circles=[[22,0,6],[22,0,3]])
THIRD=dict(ends=[[[16,-3],[16,3]],[[28,-6],[28,6]]],circles=[[6,0,6],[6,0,3]])


def evaluate_item(**data):
    return check(dict(id='drawing',kind='projection',**data))


class Orientation(TestCase):
    def test_correct_symbol_and_flip_exactly_one_group(self):
        for symbol,method,other in [(THIRD,'first',FIRST),(FIRST,'third',THIRD)]:
            r=evaluate_item(method=method,symbol=symbol)
            self.assertIn('declared_conflict',r['issues'])
            self.assertEqual(other,r['proposed_symbol'])
            fixed=evaluate_item(method=method,symbol=r['proposed_symbol'])
            self.assertEqual(fixed['method'],method)
            self.assertEqual(fixed['issues'],[])

    def test_full_mirror_rotation_and_permutation_preserve_meaning(self):
        for symbol,expected in ((THIRD,'third'),(FIRST,'first')):
            for sx,sy in ((1,1),(1,-1),(-1,1),(-1,-1)):
                def move(p):return [8-sx*p[1],12+sy*p[0]]
                rotated=dict(ends=[[move(p) for p in leg[::-1]] for leg in symbol['ends'][::-1]],
                             circles=[[*move(row),row[2]] for row in symbol['circles'][::-1]])
                self.assertEqual(evaluate_item(symbol=rotated)['method'],expected)
                reverse='first' if expected=='third' else 'third'
                alt=evaluate_item(symbol=rotated,method=reverse)['proposed_symbol']
                self.assertEqual(evaluate_item(symbol=alt)['method'],reverse)

    def test_do_not_vote_on_a_conflict_or_use_a_moved_view(self):
        r=evaluate_item(symbol=FIRST,views=dict(F=[8,2],U=[8,30],D=[8,-30],L=[-11,2],R=[-12,2]))
        self.assertIn('mixed_views',r['issues'])
        self.assertNotIn('method',r)
        self.assertNotIn('proposed_symbol',r)
        self.assertIn('unaligned_U',evaluate_item(views=dict(F=[0,0],U=[8,15]))['issues'])
        sheet=dict(F=[46,22],U=[46,42],L=[68,22],D=[46,9])
        self.assertEqual(evaluate_item(views=sheet,y_down=True)['method'],'first')
        q=dict(id='title',kind='projection',views=sheet,y_down=True,symbol=THIRD)
        a=review_plan.review(dict(evidence_checks=[q]))
        self.assertEqual(a['evidence'][0]['issues'],['symbol_view_conflict'])
        self.assertIn('圆台',a['ai_review']['tasks'][0]['reason'])

    def test_malformed_mark_cannot_pass_as_a_projection(self):
        for rings,issue in [([[9,0,3],[9,0,6]],'overlap'),([[22,0,6],[22,1,3]],'inconsistent_rings'),
                            ([[20,2,6],[20,2,3]],'off_axis'),([[22,0,6],[22,0,6]],'indistinct_ends')]:
            r=evaluate_item(symbol=dict(FIRST,circles=rings))
            self.assertIn(issue,r['issues'])
            self.assertNotIn('method',r)
        with self.assertRaises(ValueError):evaluate_item(views={'F':[1.,2.]})
        with self.assertRaises(ValueError):evaluate_item(method='incorrect',symbol=FIRST)
