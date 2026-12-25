from unittest import TestCase
from annotation_ink import contact, native_run


class ActualInk(TestCase):
    def test_clear_slot_between_glyphs(self):
        six={(x,y) for x in (2,3) for y in range(1,6)}
        three={(x,y) for x in (9,10) for y in range(1,6)}
        dot={(5,5),(5,4)}
        line={(7,y) for y in range(8)}
        glyphs=six|three|dot
        spans=[(1,4),(4,6),(8,11)]
        self.assertFalse(contact(glyphs,line))
        report=native_run(glyphs|line,(13,8),spans)
        self.assertEqual(len(report['ink']),3)
        self.assertEqual(len(report['lines']),1)
        self.assertTrue(contact(glyphs,line|{(6,5)}))
        with self.assertRaises(ValueError):native_run(glyphs|line|{(6,5)},(13,8),spans)

    def test_section_letter_diagonal(self):
        # Bounding boxes overlap, but the line misses the actual inclined stroke.
        leg={(8-i,i) for i in range(7)}
        self.assertFalse(contact(leg,{(2,1),(2,2)}))
        self.assertTrue(contact(leg,{(4,3)}))
        self.assertTrue(contact(leg,{(3,5)}))
        self.assertFalse(contact(leg,{(3,5)},keep={(3,5)}))

    def test_arrow_wings_must_not_cover_a_witness(self):
        from annotation_ink import arrow_line_contacts
        def check(segment,u=1.,v=0.):
            rows=dict(first={'dd':dict(arrows=[[.01,.013,0,u,v,0,.004,.001,1]],
                                       segs=[[11,11,0,11,16,0]])},
                      second={'dd':dict(arrows=[],segs=[segment])})
            return arrow_line_contacts(rows)
        self.assertEqual(len(check([13,14,0,13,10,0])),1)
        self.assertEqual(len(check([12,16,0,8,16,0],0,1)),1)
        self.assertEqual(len(check([12,17,0,12,13,0],.6,.8)),1)
        self.assertFalse(check([10,6,0,10,18,0]))
        self.assertFalse(check([8,13,0,18,13,0]))
        self.assertFalse(check([11,13.5,0,11,16,0]))
        with self.assertRaises(ValueError):check([11,11,0,11,16,0],u=0.)
