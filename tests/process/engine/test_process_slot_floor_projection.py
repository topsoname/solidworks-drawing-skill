"""Diagnose incorrect slot-floor extents on independent planar fixtures."""
from unittest import TestCase

from process_facet_view import EdgeMismatch, _edge, check
from process_visibility import project
from process_facets import normal
from .test_process_visibility import faceted, SETUP


def oriented(points, walls):
    loops = []
    for loop, k in walls:
        n = normal([points[p] for p in loop])
        assert n[abs(k)-1]
        loops.append(loop if n[abs(k)-1]*k > 0 else loop[::-1])
    return faceted({k:list(p) for k,p in points.items()}, loops)


def channel(rise=14, narrow=12):
    """Both walls converge, while the floor can rise independently."""
    def end(y, low, x, z):
        return [(0,y,low),(60,y,low),(60,y,48),(60-x,y,48),
                (60-x,y,z),(x,y,z),(x,y,48),(0,y,48)]
    data = end(0,12,12,22) + end(45,0,12+narrow,22+rise)
    data.extend([(0,24,12),(60,24,12),(60,24,0),(0,24,0)])
    walls = [('ABCDEFGH',-2),('IJKLMNOP',2),('AQTIPH',-1),('BRSJKC',1),
             ('ABRQ',-3),('QRST',-2),('TSJI',-3),('HGOP',3),('DCKL',3),
             ('GFNO',1),('DEML',-1),('FEMN',3)]
    return oriented(dict(zip('ABCDEFGHIJKLMNOPQRST',data)), walls)


def fork(floor_end=40):
    """The partly supported channel can exit through the end and the underside."""
    def side(y):
        return [(0,y,0),(55,y,0),(55,y,48),(21,y,48),(21,y,18),(0,y,18)]
    data = side(0) + side(46)
    data.extend((x,y,z) for x,z in [(21,48),(21,35),(55,48),(55,0),
                                      (floor_end,35),(floor_end,0)] for y in (11,33))
    walls = [('abcdef',-2),('ghijkl',2),('aglf',-1),('fekl',3),('edmopnjk',-1),
             ('dcqm',3),('nrij',3),('opvu',3)]
    if floor_end < 55:
        walls.extend([('mqswuo',2),('nrtxvp',-2),('uvxw',1),
                      ('bcqs',1),('trih',1),('abswxthg',-3)])
    else:
        walls.extend([('mquo',2),('nrvp',-2),('bcquvrih',1),('abhg',-3)])
    return oriented(dict(zip('abcdefghijklmnopqrstuvwx',data)), walls)


def strokes(view):
    return [(_edge(s['edge_mm']), s['style'], _edge(s['line_mm'])) for s in view['strokes']]


class SlotFloorCheck(TestCase):
    def test_floor_rise_does_not_change_top_ink_or_follow_the_slot_width(self):
        for narrowing in (0, 9):
            q = project(channel(0, narrowing), SETUP, channel(14, narrowing), same_frame=True)
            self.assertEqual(set(q['distinguishing_views']), set('FRBL'))
            self.assertEqual(set(q['only_source_changed']), set('UD'))
            rows = q['views']['L']['changes']
            self.assertTrue(any(s['change'] == 'added' and s['after']['style'] == 'hidden'
                                and s['line_mm'] == [['-45','36'],['0','22']] for s in rows))

    def test_end_runout_changes_the_front_dashes_and_top_exit(self):
        q = project(fork(55), SETUP, fork(), same_frame=True)
        self.assertEqual(len(q['distinguishing_views']), 6)
        for key, change, span in [('F','removed',((40,35),(55,35))),
                                  ('F','added',((40,0),(40,35))),
                                  ('U','removed',((55,11),(55,33))),
                                  ('U','added',((40,11),(40,33)))]:
            self.assertTrue(any(s['change']==change and _edge(s['line_mm'])==span
                                for s in q['views'][key]['changes']))

    def test_missing_vertical_continuation_locates_the_drawing_segment(self):
        view = project(fork(), SETUP)['views']['F']
        rows = strokes(view)
        check(view, reversed(rows))
        span = ((40,0),(40,35))
        bad = [s for s in rows if s[2] != span]
        with self.assertRaises(EdgeMismatch) as caught:
            check(view, bad)
        e = caught.exception
        self.assertEqual(e.details['kind'], 'missing')
        self.assertEqual(e.details['style'], 'hidden')
        self.assertEqual(e.details['span_mm'], span)
        xf = [1,0,0,0,0,1,0,-1,0,.071,.095,0,.25,0,0,0]
        e.at_view('F','主视图',xf)
        self.assertEqual(e.details['paper_span_mm'], ((81,95),(81,103.75)))
        self.assertIn('主视图',str(e))

    def test_partial_stroke_style_change_is_local_even_on_a_sloping_edge(self):
        view = project(channel(), SETUP)['views']['L']
        rows = strokes(view)
        original, = [s for s in rows if s[1]=='hidden']
        other = [s for s in rows if s!=original]
        owner, _, (a,b) = original
        mid = tuple((x+y)/2 for x,y in zip(a,b))
        wrong = other+[(owner,'hidden',(mid,a)),(owner,'visible',(b,mid))]
        with self.assertRaises(EdgeMismatch) as caught:
            check(view, wrong)
        p = caught.exception.details
        self.assertEqual((p['kind'],p['style'],p['observed_style']), ('style','hidden','visible'))
        for start, end in zip(p['span_mm'], (mid,b)):
            for x,y in zip(start, end):
                self.assertAlmostEqual(x, y, places=8)

    def test_two_segments_split_by_visible_rim_are_one_hidden_edge(self):
        view = project(fork(), SETUP)['views']['L']
        rows = strokes(view)
        dash = [s for s in rows if s[1]=='hidden' and s[2][0][0]==-11]
        self.assertEqual(len(dash), 2)
        owner = dash[0][0]
        other = [s for s in rows if s not in dash]
        check(view, other+[(owner,'hidden',((-11,35),(-11,0)))])
        with self.assertRaises(EdgeMismatch) as caught:
            check(view, other+[(owner,'hidden',((-11,35),(-11,8)))])
        self.assertEqual(caught.exception.details['span_mm'], ((-11,0),(-11,8)))
        self.assertEqual(caught.exception.details['kind'], 'missing')

    def test_wrong_ink_on_existing_edge_is_reported_only_on_the_extra_range(self):
        view = project(fork(), SETUP)['views']['F']
        rows = strokes(view)
        span = ((40,0),(40,35))
        row, = [r for r in rows if r[2] == span]
        data = dict(view, strokes=[s for s in view['strokes'] if _edge(s['line_mm'])!=span])
        data['strokes'].append(dict(edge_mm=row[0],style=row[1],line_mm=[(40,35),(40,9)]))
        with self.assertRaises(EdgeMismatch) as caught:
            check(data, rows)
        self.assertEqual(caught.exception.details['kind'], 'extra')
        self.assertEqual(caught.exception.details['span_mm'], ((40,0),(40,9)))
        # A small rounding change at the other endpoint must not hide the overrun.
        clipped = [r for r in rows if r != row]+[(row[0],row[1],((40,0),(40,34.999999)))]
        with self.assertRaises(EdgeMismatch) as rounded:
            check(data, clipped)
        self.assertEqual(rounded.exception.details['kind'], 'extra')
        self.assertEqual(rounded.exception.details['span_mm'], ((40,0),(40,9)))
