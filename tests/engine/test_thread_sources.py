from unittest import TestCase
from metric_pitch import match_sources, SERIES
from review_plan import review


def pair(**kwargs):
    x=dict(id='joint',kind='thread_sources',standard=SERIES,hole='M10×1.25',shaft='M10x1.25',
           sources=dict(parts_list='M10 × 1.25',reference='M10×1',draft='M10X1'))
    x.update(kwargs)
    return x


class NominalSources(TestCase):
    def test_two_valid_but_different_fine_pitches(self):
        q=pair()
        report=review(dict(evidence_checks=[q]))
        row=report['evidence'][0]
        self.assertTrue(row['nominal_pair_agrees'])
        self.assertEqual(row['proposal']['thread'],'M10 × 1.25')
        self.assertEqual(row['sources']['reference']['different'],['pitch'])
        self.assertTrue(report['ai_review']['tasks'])
        q['sources']['draft']=row['proposal']['thread']
        self.assertEqual(match_sources(q)['issues'],['reference:thread_identity_conflict'])
        self.assertNotIn('proposal',match_sources(q))

    def test_mates_disagree_or_list_not_confirmed(self):
        for q in [pair(shaft='M10'),pair(shaft='M10x1.25-LH'),pair(hole='M10xPh2.5P1.25')]:
            r=match_sources(q)
            self.assertFalse(r['nominal_pair_agrees'])
            self.assertNotIn('proposal',r)
        self.assertNotIn('proposal',match_sources(pair(sources=dict(parts_list='M10x1',draft='M10X1'))))

    def test_preserve_grade_and_length_groups(self):
        for q in [pair(shaft='M10x1.25-6g'),pair(sources=dict(parts_list='M10x1.25',draft='M10-L')),
                  pair(sources=dict(parts_list='M10x1.25-6g',draft='M10'))]:
            self.assertTrue(match_sources(q)['nominal_pair_agrees'])
            self.assertNotIn('proposal',match_sources(q))

    def test_length_and_unspecified_standard(self):
        q=pair(sources=dict(reference='M10×35'))
        self.assertEqual(match_sources(q)['sources']['reference']['status'],'unresolved')
        r=match_sources(pair(standard='local'))
        self.assertTrue(r['nominal_pair_agrees'])
        self.assertFalse(r['series_checked'])
        self.assertTrue(r['issues'])
        self.assertFalse(match_sources(pair(standard='local',shaft='M10'))['nominal_pair_agrees'])

    def test_equivalent_coarse_and_invalid_fields(self):
        q=pair(hole='M10',shaft='M10×1.5',sources=dict(draft='M10'))
        self.assertEqual(match_sources(q)['issues'],[])
        for x in [dict(bom='M10'),{},dict(draft=42)]:
            with self.assertRaises(ValueError):match_sources(pair(sources=x))
