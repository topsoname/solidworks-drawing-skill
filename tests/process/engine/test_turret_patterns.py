"""合成孔口和投影。识别阶段不提供预期标注或分布圆直径。"""
from math import cos, pi, sin
import unittest
import turret_patterns as tp


def synthetic(count=9, pitch=113.7, scale=.625, anchor=True, clones=True):
    """新建一套合成测例，不修改实件，包括非整比例、偏心、旋转及不连续边号。"""
    center = [786.18, 345.17]
    edges, adjacent = {}, {}
    ff = {1: dict(ft='pad', rev=False, props=[0, 0, 1], fc=[255]*3,
                  code=[4001, 50000., [-128., -128., 0., 128., 128., 0.]])}
    w = dict(feature='drilling', codes=[], Type=46, FastenerSize='M7',
             ThreadDepth=12., TapDrillDepth=17., TapDrillDiameter=6., ThreadDiameter=7.)

    def add(index, face, xyz, diameter, ft, inside):
        x,y = (p+v*scale for p,v in zip(center, xyz))
        r = diameter/2
        end = [x+r*scale, y, 14.]
        edges[index] = [index,'c',x,y,diameter,360.,14.,end,end,xyz]
        adjacent[index] = [1,face]
        bounds = [xyz[0]-r, xyz[1]-r, -17., xyz[0]+r, xyz[1]+r, 0.]
        ff[face] = dict(ft=ft, rev=inside, props=xyz+[0,0,1000,r], fc=None,
                        code=[4002, pi*diameter*17, bounds])
    for i in range(count):
        theta = .18+2*pi*i/count
        xyz = [cos(theta)*pitch/2, sin(theta)*pitch/2, 0]
        seed = not clones or i == 0
        add(93-3*i, 7+2*i, xyz, 6., 'drilling' if seed else 'array', True)
        if seed:
            w['codes'].append(7+2*i)
    if anchor:
        add(193, 187, [0.,0.,0.], 45., 'bearing', True)
    # 球座外圆和虚剖切圆均处在同一半径，不能被算成孔。
    add(205, 191, [pitch/2,0,0], 6., 'boss', False)
    add(230, 194, [0,-pitch/2,0], 6., 'cut', True)
    adjacent[230] = [-2,-2]
    return edges, adjacent, ff, [w], scale


class TurretTests(unittest.TestCase):
    def test_new_synthetic_part(self):
        for count,diam,scale in [(9,113.7,.625),(7,182.25,1.5),(11,157.84,.2)]:
            plan = tp.analyze_view('variant',*synthetic(count,diam,scale))
            p, = plan['patterns']
            self.assertEqual((p['count'],p['diameter'],p['even']),(count,diam,True))
            self.assertFalse({193,205,230} & set(p['members']))
            self.assertEqual(p['target'],93)

    def test_synthetic_ambiguous_rectangles_need_center(self):
        args = synthetic(count=4,anchor=False,clones=False)
        self.assertEqual(tp.analyze_view('variant',*args)['patterns'],[])
        p, = tp.analyze_view('variant',*args,centers=[(786.18,345.17)])['patterns']
        self.assertEqual(p['source'],'reference')
        p, = tp.analyze_view('variant',*synthetic(count=7,anchor=False,clones=False))['patterns']
        self.assertEqual(p['source'],'fitted')

    def test_synthetic_pattern_rejects_wrong_scale_and_owner(self):
        args = synthetic()
        self.assertFalse(tp.analyze_view('variant',*args[:-1],.4)['patterns'])
        args[3][0]['feature'] = 'changed'
        self.assertFalse(tp.analyze_view('variant',*args)['patterns'])
        with self.assertRaises(ValueError):
            tp.analyze_view('variant',*args[:-1],0.)
