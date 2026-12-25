import unittest
from half_projection import evaluate
from dimension_evidence import check
from projection_frame import AXES
from projection_sources import crop


def job(**kw):
    return dict(dict(id='half',kind='half_projection',parent='F',view='U',origin=[10,20],
                     convention='retained',symmetric=True,bounds=[0,0,20,40]),**kw)


class Half(unittest.TestCase):
    def test_matching_exterior_is_not_a_half_section(self):
        r=check(job(y_down=True,ink=[[1,20],[10,36],[19,20]]))
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['observed'],'F')
        self.assertEqual(r['compatible_form'],'exterior')
        self.assertEqual(r['target_window'],[0,20,20,40])

    def test_front_full_cut_retains_back(self):
        r=check(job(form='full_section',shown_side='F'))
        self.assertEqual(r['issues'],['wrong_material_half'])
        self.assertEqual(r['target_window'],[0,20,20,40])
        self.assertEqual(r['expected'],'B')
        e=[dict(a=[10,1],b=[10,39],visible=True)]
        seg,=crop(e,r['target_window'])
        self.assertEqual(seg['a'],[10,20])

    def test_data_must_agree(self):
        for opts,why in [
            (dict(ink=[[10,20],[5,18],[10,21]]),'check_drawn_half'),
            (dict(ink=[[9,19]],shown_side='B'),'half_evidence_conflict'),
            (dict(shown_side='R'),'check_symmetry_axis'),
            (dict(origin=[10,21]),'off_centre_divider'),
            (dict(symmetric=False),'verify_symmetry'),
            (dict(ink=[[-1,32]]),'outside_full_view')]:
            r=check(job(form='full_section',**opts))
            self.assertIn(why,r['issues'])
            self.assertNotIn('target_window',r)
        j=job(shown_side='B')
        j.pop('convention')
        self.assertEqual(check(j)['issues'],['verify_half_convention'])
        for opts in [dict(view='B'),dict(form='half_section')]:
            with self.assertRaises(ValueError):evaluate(job(**opts))

    def test_model_half_invariant_to_sheet_axes(self):
        for parent,(_,_,m) in AXES.items():
            for view,(_,_,v) in AXES.items():
                if abs(m)==abs(v):continue
                for form in ('exterior','full_section'):
                    for down in (True,False):
                        spec=job(parent=parent,view=view,form=form,y_down=down)
                        r=check(spec)
                        self.assertEqual(r['issues'],[])
                        w=r['target_window']
                        a=[(x+y)/2 for x,y in zip(w,w[2:])]
                        spec.pop('form')
                        c=check(dict(spec,ink=[a]))
                        self.assertEqual(c['compatible_form'],form)
                        self.assertEqual(AXES[c['observed']][2],m if form=='exterior' else -m)
