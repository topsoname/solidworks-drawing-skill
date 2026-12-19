"""尺寸链按投影、比例和原生线段判定，不依赖零件图号。"""
from copy import deepcopy
from math import cos, sin, pi
import unittest

from turret_alignment import finish_dimensions, center_chains
from turret_clearance import project_moves
from turret_compact import interval
from turret_continuous import joints, measured, verify


def segment(name, x0, x1, level, *, text=None, angle=0., scale=1., at=None, base=5., tol=0):
    """输入为纸面单位。故意翻转一条界线，并把尺寸线放在两条界线之间。"""
    def xy(x, y):
        return [x*cos(angle)-y*sin(angle), x*sin(angle)+y*cos(angle)]
    lip = 2 if level>base else -2
    center = (x0+x1)/2 if at is None else at
    label = text or str(round((x1-x0)/scale))
    lines = [xy(x1,level+lip)+xy(x1,base), xy(x1,level)+xy(x0,level),
             xy(x0,base)+xy(x0,level+lip)]
    if tol==1:
        corners = [xy(center+dx,level+dy) for dx,dy in [(-4,0),(4,0),(4,4),(-4,4)]]
        lines = [p+q for p,q in zip(corners,corners[1:]+corners[:1])]+lines
    return dict(n=name, t=4, type=2, hole=False, ref=False, over=False, tol=tol,
                p=xy(center,level), value=(x1-x0)/scale, line=lines,
                text=[[label,*xy(center-len(label)*1.015,level),0.,3.5,angle]])


class ContinuousTests(unittest.TestCase):
    def solve(self, rows, scale=1., **opt):
        inputs = dict(geometry={'面':{}}, views={'面':dict(scale=scale)},limits=(-210,-210,230,230))
        inputs.update(opt)
        original = {'面':rows}
        prior = deepcopy(original)
        moves = center_chains(original,**inputs)
        self.assertEqual(prior, original)
        self.assertEqual(len(moves), len({j['name'] for j in moves}))
        placed = project_moves(original,moves)
        self.assertFalse(center_chains(placed,**inputs), '重复执行不能再移动')
        self.assertTrue(joints(original,inputs['views']) <= joints(placed,inputs['views']))
        return {z['n']:interval(z,scale) for z in placed['面']}, joints(placed,inputs['views']), moves

    def test_gap_tolerance_box_and_reversed_witnesses(self):
        for a in (0., pi/2, .43):
            def part(n,x,y,z,tol):
                return segment(n,x,y,z,scale=.25,angle=a,tol=tol)
            rows=[part('右',80,125,70,1),part('左',10,42,45,1),part('中',42,80,45,1)]
            spans,seams,moves=self.solve(rows,scale=.25)
            self.assertEqual(seams,{('面','左','中'),('面','中','右')})
            self.assertTrue(all(len(m['line'])==7 for m in moves))
            for name,at in [('右',102.5),('中',61),('左',26)]:
                self.assertAlmostEqual(spans[name]['t'],at,places=4)
            self.assertEqual(self.solve(rows[::-1],scale=.25)[1:],(seams,moves))

    def test_narrow_bridge_keeps_both_existing_ends(self):
        seq=[segment('左一',20,40,56),segment('左二',40,64,56),
             segment('桥',64,68,36,text='20',at=54),
             segment('尾',68,91,56),segment('末',91,121,56)]
        spans,seams,moves=self.solve(seq)
        self.assertEqual(len(seams),4)
        self.assertEqual(spans['桥']['t'],66)
        self.assertEqual(next(m for m in moves if m['name']=='桥')['side'],1)

    def test_width_too_small_divides_chain_without_losing_neighbors(self):
        rows=[segment('A',0,22,41),segment('B',22,24,58,text='10',at=32),
              segment('C',24,52,37),segment('D',52,71,48)]
        s,j,_=self.solve(rows)
        self.assertEqual(len(j),2)
        self.assertIn(('面','C','D'),j)
        self.assertNotEqual(s['B']['t'],23.)

    def test_interleaving_prioritizes_two_pairs_over_an_orphan(self):
        rows=[segment('A',12,46,33),segment('B',46,69,34),
              segment('C',46,62,62),segment('D',62,83,53)]
        _,j,_=self.solve(rows)
        self.assertEqual(j,{('面','A','B'),('面','C','D')})

    def test_locked_holes_and_different_sides_are_not_merged(self):
        leader=segment('p',0,30,25)
        end=segment('q',30,57,46)
        for bad in (dict(end,hole=True),dict(end,ref=True),dict(end,over=True),
                    dict(end,par=True),dict(end,linked=True),dict(end,value=7),
                    segment('q',30,57,12,base=26),segment('q',30.05,57,46)):
            self.assertFalse(self.solve([leader,bad])[2])
        self.assertFalse(self.solve([leader,end],locked={('面','p')})[2])
        self.assertFalse(self.solve([leader,end],exclusions=((-5.,0.,85.,67.),))[2])

    def test_plus_minus_and_nested_levels(self):
        rows=[segment('标',20,65,43,tol=4,text='90 ±0.03'),
              segment('右',65,96,63),segment('长',20,96,81)]
        s,j,_=self.solve(rows)
        self.assertEqual(j,{('面','标','右')})
        self.assertEqual(s['长']['lane'],81.)

    def test_close_gap_left_by_removed_row_without_creating_false_link(self):
        rows=[segment('甲',10,33,37),segment('乙',33,105,37),
              segment('丙',13,50,61),segment('丁',50,111,61)]
        s,j,m=self.solve(rows)
        self.assertEqual(len(m),2)
        self.assertEqual(len(j),2)
        self.assertAlmostEqual(s['丙']['lane']-s['甲']['lane'],10.)

    def test_existing_chain_moves_together_when_end_arrow_hits_outline(self):
        rows=[segment('甲',8,34,40),segment('乙',34,61,40)]
        geom={'面':{9:[9,'l',59.,36.,59.,44.]}}
        spans,j,moves=self.solve(rows,geometry=geom)
        self.assertEqual(len(moves),2)
        self.assertEqual(j,{('面','甲','乙')})
        self.assertGreater(abs(spans['甲']['lane']-40),4.)
        # 另一视图的投影边不得被当作本视图的被测面。
        other={'面':{},'局部':geom['面']}
        self.assertFalse(self.solve(rows,geometry=other,
                         views={'面':dict(scale=1.),'局部':dict(scale=1.)})[2])

    def test_partial_chain_with_datum_stays_together(self):
        rows=[segment('甲',0,20,40),segment('乙',20,45,40),segment('丙',45,70,59)]
        rows.append(dict(t=5,n='平行度',p=[0,50],text=[],line=[[0.,50.,0.,40.]]))
        self.assertFalse(self.solve(rows)[2])

    def test_adjacent_unequal_offsets_cannot_be_measured_by_text(self):
        # 两条界线端点相差很小，但实测投影仍有差距。不能用尾线和小数舍入拼凑。
        a=segment('甲',15.,31.,38.,text='16',at=22.)
        b=segment('乙',31.02,45.,56.,text='14',at=39.)
        b['line'].append([31.02,56.,31.,56.])
        self.assertEqual(self.solve([a,b])[1:],(set(),[]))

    def test_readback_detects_real_segment_displacement(self):
        rows=[segment('p',0,24,40),segment('q',24,50,40)]
        def proof():
            return dict(views={'面':dict(transform=[0.]*12+[1.])},records=[
                dict(name=r['n'],view='面',position=r['p'],placement=[(r['p'],0.)],
                     dimension=dict(type=2,value=.001*r['value']),
                     lines=[(l[:2],l[2:]) for l in r['line']]) for r in rows])
        expected={('面','p','q')}
        self.assertEqual(measured(proof()),expected)
        verify(proof(),expected)
        rows[1]['line'][1][1] += .4
        with self.assertRaises(ValueError):
            verify(proof(),expected)

    def test_combined_workflow_reports_physical_contacts(self):
        rows=[segment('先',11,47,41),segment('后',47,89,65)]
        result=finish_dimensions({'面':rows},{'面':{}},{'面':{'scale':1.}},{'面':{}},
                                 limits=(-100.,-100.,140.,140.))
        self.assertEqual(result['joints'],[('面','先','后')])
        self.assertEqual(result['stats']['chained_dimensions'],2)
        self.assertEqual(result['stats']['joints_before'],0)


if __name__=='__main__':
    unittest.main()
