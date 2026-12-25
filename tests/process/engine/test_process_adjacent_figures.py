"""Tests for two outside tips competing with the adjacent printed values."""
from itertools import product
from math import pi
from unittest import TestCase

from process_turning_joints import joints
from process_turning_layout import proposed
from process_turning_tips import conflicts,digits,observed_digits
from process_turning_widths import width_text
from test_process_collar_rows import plan,A
from test_process_turning_tips import chain
from test_process_turning_widths import observations


def linked(req):
    proof=observations(req)
    ops=proposed(req)
    for rec,op in zip(proof['proof']['records'],[v for v in ops['dimensions']if v['role']!='diameter']):
        d=proof['display'][rec['name']]
        k=op['direction']
        h=ops['style']['height']
        d['arrow']=int(op['outside'])
        d['position']=op['position_mm'][:]
        first=d['position'][:]
        first[k]-=width_text(op['text'])*ops['style']['advance']/2
        rec['placement']=[[first,k*pi/2]]
        d['dd']['display']=[[op['text'],h,first,k*pi/2]]
        for i,z in enumerate(d['dd']['arrows']):
            unit=[0.,0.]
            unit[k]=(1-2*i)*(1-2*d['arrow'])
            z.extend([0.,*unit,0.,.00408,.001016,op['heads'][i]])
    return proof


class AdjacentFigures(TestCase):
    def test_keep_one_sided_or_unrelated_arrows(self):
        a,b=chain(12.,9.)
        def place(r,label,at):
            r['digits']=digits(r['points'],0,label,at,2.0368)
        place(a,'12',6.)
        place(b,'3×9',16.5)
        self.assertFalse(conflicts([a,b]))
        place(a,'2×12',6.)
        self.assertEqual(conflicts([a,b]),{0:'adjacent_figures'})
        # The short dimension is now outside the link at the free end.
        place(b,'3×9',31.)
        self.assertFalse(conflicts([a,b]))
        self.assertEqual(b['digits'],())
        place(b,'9',16.5)
        self.assertFalse(conflicts([a,b]))

    def test_the_run_start_and_anchor_measure_the_real_template_advance(self):
        for k,letter in product((0,1),('2×9','5×12','22.5','5','8×10.5')):
            a,b=[30.,35.],[30.,35.]
            b[k]+=12.
            anchor=a[:]
            anchor[k]+=6.
            start=anchor[:]
            start[k]-=width_text(letter)*1.98/2
            saved=dict(position=anchor,dd=dict(display=[[letter,3.5,start,k*pi/2]]))
            read=observed_digits([a,b],k,saved)
            expected=digits([a,b],k,letter,anchor[k],1.98)
            self.assertEqual(len(read),len(expected))
            for x,y in zip(read,expected):
                self.assertAlmostEqual(x,y)
            saved['dd']['display'][0][-1]+=.5*pi
            self.assertFalse(observed_digits([a,b],k,saved))

    def test_new_readback_and_repair_agree_after_reflection_and_rotation(self):
        for vertical,rev,datum,axis in product((True,False),(True,False),'+-',(0,1,2)):
            req=plan([A]*3,datum=datum,axis=axis,vertical=vertical,reverse=rev)
            proof=linked(req)
            report=joints(proof,'S')
            self.assertTrue(report['complete'])
            use,=[p for p in report['pairs'] if p['reason']=='adjacent_figures']
            a,b=[proof['display'][use[ref]]for ref in ('left','right')]
            self.assertCountEqual([a['text'][0],b['text'][0]],['2×12','3×9'])
            for i,r in enumerate((a,b)):
                tip=r['dd']['arrows'][1-i]
                self.assertEqual(tip[8],3)
                tip[8]=1
            more=joints(proof,'S')
            self.assertCountEqual(more['change'],[a['name'],b['name']])
            self.assertFalse(more['complete'])
