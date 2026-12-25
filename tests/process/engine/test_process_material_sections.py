"""The same projected extent and volume can conceal missing stock."""
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product
from unittest import TestCase

from process_edge_projection import project_point
from process_material import describe
from process_material_sections import sections
from process_projection import DIRECTIONS, frames
from process_visibility import project
from .test_process_material import box, solid
from .test_process_visibility import SETUP, example, faceted
from .test_process_windows import frame, rectangle


def ridge(middle=True):
    """Two rising rails and an optional third, descending, between them."""
    ys = [0, 6, 11, 17, 22, 28] if middle else [0, 6, 22, 28]
    levels = [(8,24),(5,5)]
    if middle:
        levels.extend([(24,8),(5,5)])
    levels.append((8,24))
    loops = [[(0,0,0),(0,28,0),(32,28,0),(32,0,0)]]
    for y0, y1, (left, right) in zip(ys, ys[1:], levels):
        loops.append([(0,y0,left),(32,y0,right),(32,y1,right),(0,y1,left)])
    for y, a, b in zip(ys, [(0,0)]+levels, levels+[(0,0)]):
        if a[0] > b[0]:
            low, high = b, a
        else:
            low, high = a, b
        wall = [(0,y,low[0]),(32,y,low[1]),(32,y,high[1]),(0,y,high[0])]
        loops.append(wall if a == low else wall[::-1])
    for i, x in enumerate((0, 32)):
        cap = [(x,0,0),(x,28,0)]
        for j in reversed(range(len(levels))):
            cap.extend([(x,ys[j+1],levels[j][i]),(x,ys[j],levels[j][i])])
        loops.append(cap if i else cap[::-1])
    return faceted({p:list(p) for face in loops for p in face}, loops,
                   ('d' if middle else 'e')*64)


class SectionLocations(TestCase):
    def test_three_ramps_and_missing_rib_reconcile_from_24_mountings(self):
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1]==up[1]:
                continue
            setup = dict(front=front, up=up)
            result = project(ridge(False), setup, ridge(), same_frame=True)
            section = result['material']['sections']
            self.assertEqual(section['status'], 'review_only')
            self.assertFalse(section['released'])
            self.assertEqual(section['removed'], [])
            self.assertEqual(section['depth_axis'], '+'+front[1])
            total = 0
            for group in section['added']:
                total += Q(group['volume_mm3'])
                sample = group['sample']
                x, y, z = map(Q, sample['point_mm'])
                self.assertTrue(0<x<32 and 11<y<17 and 5<z<24-x/2)
                uv = project_point((x, y, z), frames(setup)['F'])
                self.assertEqual(tuple(map(Q,sample['uv_mm'])), uv[:2])
                self.assertEqual(len(group['limits']), 2)
                for limit in group['limits']:
                    self.assertTrue(limit['rim_mm'])
            self.assertEqual(total, 2112)
            if front == '-Y':
                self.assertEqual(sample['before_mm'], [['0','6'],['22','28']])
                self.assertEqual(sample['after_mm'], [['0','6'],['11','17'],['22','28']])
                self.assertEqual(sample['interval_mm'], ['11','17'])
            if front == '+Z':
                self.assertEqual(group['thickness_mm'], ['3','19'])
                self.assertEqual(group['sample']['length_mm'], '11')

    def test_equal_volumes_opposite_slopes_cross_inside_a_cell(self):
        parts = [box(height=lambda x,y: x+2), box(height=lambda x,y: 6-x)]
        info = describe(parts)
        data = sections(parts, ('+X','+Y','+Z'), info)
        for side, x in [('removed','3'), ('added','1')]:
            region, = data[side]
            self.assertEqual(region['volume_mm3'], '12')
            self.assertEqual(region['projected_mm2'], '6')
            self.assertEqual(region['thickness_mm'], ['0','4'])
            self.assertEqual(region['sample']['point_mm'], [x,'1.5','4'])
            self.assertEqual(region['sample']['interval_mm'], ['3','5'])
            self.assertEqual({e['model'] for e in region['limits']},{'before','after'})
        moved = sections(parts, ('+X','+Y','+Z'), dict(info, added_mm3='11'))
        self.assertEqual(moved['status'], 'hold')
        self.assertNotIn('removed', moved)

    def test_through_and_blind_have_the_same_upper_opening(self):
        hole = rectangle(2,2,5,4)
        first, second = frame(hole), frame(hole, floor=2)
        for a,b,side in [(first,second,'added'), (second,first,'removed')]:
            report = project(a,dict(front='+Z',up='+Y'),b,same_frame=True)
            item, = report['material']['sections'][side]
            self.assertEqual(item['volume_mm3'],'40')
            self.assertEqual(item['sample']['interval_mm'],['0','2'])
            self.assertEqual(item['sample']['length_mm'],'2')
            self.assertEqual(item['sample']['point_mm'],['4.5','4','1'])

    def test_two_windows_in_common_faces_need_two_independent_checks(self):
        target = frame(rectangle(1,1,3,3), rectangle(6,1,2,3))
        part = project(frame(),dict(front='+Z',up='+Y'),target,same_frame=True)
        a,b = part['material']['sections']['removed']
        self.assertEqual([a['volume_mm3'],b['volume_mm3']], ['36','24'])
        self.assertEqual([i['face']for i in a['limits']], [i['face']for i in b['limits']])
        self.assertEqual(a['sample']['point_mm'][0], '2.5')
        self.assertEqual(b['sample']['point_mm'][0], '7')

    def test_thin_concave_region_selects_a_point_on_the_part(self):
        shape = solid([(0,0),(9,0),(9,8),(8,8),(8,1),(1,1),(1,8),(0,8)])
        pair = [shape,box(10,13)]
        split = sections(pair, ('+X','+Y','+Z'), describe(pair))
        q, = split['removed']
        x,y,z = map(Q,q['sample']['point_mm'])
        self.assertTrue(x<1 or x>8 or y<1)
        self.assertEqual(q['volume_mm3'], '69')
        self.assertEqual(len(q['limits'][0]['rim_mm']), 8)

    def test_one_line_style_can_be_the_only_visible_difference(self):
        a,b = example(), example(True)
        first = project(a, SETUP, b, same_frame=True)
        self.assertEqual(first['distinguishing_views'],['R'])
        section = first['material']['sections']
        added, = section['added']
        self.assertEqual(added['volume_mm3'], '924')
        self.assertEqual(added['sample']['interval_mm'], ['10.5','21'])
        c = deepcopy(b)
        c['faces'].reverse()
        c['planar_edges'].reverse()
        for e in c['planar_edges']:
            e['ends'].reverse()
            e['faces'].reverse()
        self.assertEqual(project(a,SETUP,c,same_frame=True)['material']['sections'],section)
        same = project(b,SETUP,c,same_frame=True)['material']['sections']
        self.assertEqual([same[k] for k in ('removed','added')],[[],[]])

    def test_oblique_walls_uncentred_and_partly_covered_regions(self):
        def shift(point):
            x, y, z = point
            x += 3*y
            z += x+2*y
            y += z
            return y+113, z-29, x-61

        loop = [(0,0),(4,0),(4,3),(3,3),(3,1),(1,1),(1,3),(0,3)]
        first = solid(loop,transform=shift)
        last = solid([(x+1,y) for x,y in loop],1,lambda x,y:5,shift)
        data = describe([first,last])
        for basis in frames(SETUP).values():
            result = sections([first,last],basis,data)
            self.assertEqual(result['status'],'review_only')
            for side, expected in [('removed',18),('added',26)]:
                self.assertEqual(sum(Q(a['volume_mm3']) for a in result[side]), expected)
                for item in result[side]:
                    p = item['sample']
                    self.assertGreater(Q(p['length_mm']),0)
                    self.assertEqual(len(p['interval_mm']),2)

    def test_thickness_is_not_rounded_at_the_geometric_matching_tolerance(self):
        delta = Q(1,10**7)
        pair = [box(), box(delta,4+delta)]
        for bs in frames(SETUP).values():
            q = sections(pair,bs,describe(pair))
            a, = q['added']
            self.assertEqual(a['volume_mm3'],'0.0000009')
            x = Q(a['sample']['point_mm'][0])
            self.assertTrue(4 < x < 4+delta)
