from unittest import TestCase
from trapezoid import review,screen,STANDARD
from thread_specs import thread_fields,parts


class MotionThreads(TestCase):
    def test_reference_mark_is_not_a_machine_decision(self):
        mark='Tr32×6-7g'
        self.assertIsNone(parts(mark))
        a=screen(mark,'shaft')
        self.assertEqual(a['source'],mark)
        self.assertTrue(any('c 或 e' in s for s in a['issues']))
        self.assertNotIn('replacement',a)
        self.assertTrue(screen('Tr32×6-6e','shaft')['issues'])
        self.assertTrue(screen('Tr32×6-7e','hole')['issues'])
        self.assertFalse(screen('Tr32×6-7e','shaft')['issues'])
        self.assertTrue(screen('Tr32×6-7H','pair')['issues'])

    def test_starts_and_pair(self):
        q=screen('Tr40×14(P7)LH-7H/7e','pair')
        self.assertEqual(q['issues'],[])
        self.assertEqual((q['starts'],q['hand'],q['lead'],q['pitch']),(2,'LH',14.,7.))
        self.assertTrue(screen('Tr40×16(P7)LH-7e','shaft')['issues'])
        self.assertTrue(screen('Tr40×14(P7)-7e/7H','pair')['issues'])
        self.assertTrue(screen('Tr40×14(P0)-7e','shaft')['issues'])

    def test_subject_to_applicable_standard(self):
        m='Tr24x5-7H'
        d=dict(size=m)
        data=dict(holes=[dict(id='b',thread=d)],callouts=[dict(thread=d)])
        result=list(review(data))
        self.assertEqual(len(result),1)
        self.assertIn('适用标准',result[0][-1]['issues'][0])
        self.assertFalse(list(review(dict(data,thread_standard=STANDARD))))
        self.assertTrue(screen(m,'hole','project-specific')['issues'])
        self.assertIn('梯形',thread_fields(dict(Type=30,FastenerSize=m))['thread_problem'])

    def test_metric_stays_in_its_own_system(self):
        self.assertFalse(list(review(dict(thread_checks=[dict(size='M10-6g',member='shaft')]))))
        self.assertEqual(parts('M10-6g'),('10','','-6g',''))
