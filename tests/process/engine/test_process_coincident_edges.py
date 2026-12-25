"""Check the two 3-D owners of a single projected edge at equal height."""
from unittest import TestCase

from process_facets import normal
from process_facet_view import _edge, check
from process_visibility import project
from .test_process_visibility import faceted, SETUP


def overhang(leg=16,tongue=16):
    # Synthetic solid. One recess under the overhang and a pad on the far side.
    coords=[(0,0),(36,0),(36,32),(0,32),
            (0,0),(25,0),(25,tongue),(36,tongue),(36,32),(11,32),(11,leg),(0,leg),
            (0,0),(11,0),(11,leg),(0,leg),(25,0),(36,0),(36,tongue),(25,tongue),
            (0,0),(11,0),(11,32),(0,32)]
    levels=[0]*4+[9]*8+[19]*8+[27]*4
    pts={chr(65+i):[x,y,levels[i]] for i,(x,y)in enumerate(coords)}
    walls=[('ADCB',-3),('ABRQFE',-2),('MNVU',-2),('DCIJWX',2),('ADXUMPLE',-1),('BCIHSR',1),
           ('EFGHIJKL',3),('NOKJWV',1),('MNOP',-3),('LKOP',-2),('UVWX',3),('FGTQ',-1),('GHST',2),('QRST',3)]
    loops=[]
    for loop,k in walls:
        n=normal([pts[p] for p in loop])
        loops.append(loop if n[abs(k)-1]*k>0 else loop[::-1])
    return faceted(pts,loops)


def side(data,x):
    return next(edge for edge in data['edge_projection']['edges']
                if edge['edge_mm'][0]==[str(x),'0','19'] and edge['edge_mm'][1][1]!='0')


class Coincident(TestCase):
    def test_same_screen_line_can_hide_two_more_physical_edges(self):
        result=project(overhang(),SETUP)
        near,back,far=[side(result,x) for x in (0,25,36)]
        self.assertEqual(near['true_and_visible'],['L'])
        self.assertEqual(back['true_and_visible'],['U'])
        self.assertEqual(far['true_and_visible'],['R','U'])
        for row in (back,far):
            view=row['views']['L']
            self.assertEqual(view['line_mm'],near['views']['L']['line_mm'])
            self.assertEqual(view['runs'],[dict(fraction=['0','1'],style='masked',
                 nearer_edge_mm=near['edge_mm'],nearer_style='visible')])
        self.assertEqual([sum(s['style']=='hidden' for s in result['views'][k]['strokes'])
                          for k in ('F','L','U')],[1,1,1])

    def test_wrong_visible_owner_is_located_in_an_unchanged_view(self):
        result=project(overhang(),SETUP)
        view=result['views']['L']
        runs=[(_edge(s['edge_mm']),s['style'],_edge(s['line_mm'])) for s in view['strokes']]
        check(view,runs)
        nearer=_edge(side(result,0)['edge_mm'])
        other=_edge(side(result,25)['edge_mm'])
        wrong=[(other if owner==nearer else owner,style,tuple(reversed(ends))) for owner,style,ends in runs]
        with self.assertRaisesRegex(ValueError,'同位.*来源') as caught:
            check(view,wrong)
        details=caught.exception.details
        self.assertEqual(details['expected_edge_mm'],nearer)
        self.assertEqual(details['observed_edge_mm'],other)
        self.assertEqual(details['direction'],'-X')
        self.assertEqual(details['span_mm'],((-16.,19.),(0.,19.)))

    def test_different_depth_splits_occlusion_at_the_actual_end(self):
        result=project(overhang(leg=13,tongue=20),SETUP)
        near,back,far=[side(result,x) for x in (0,25,36)]
        first,last=back['views']['L']['runs']
        self.assertEqual(first,dict(style='masked',fraction=['0','0.65'],
                         nearer_style='visible',nearer_edge_mm=near['edge_mm']))
        self.assertEqual(last,dict(style='hidden',fraction=['0.65','1']))
        self.assertEqual(far['views']['L']['runs'][1]['nearer_edge_mm'],back['edge_mm'])
        self.assertEqual(far['views']['L']['runs'][1]['nearer_style'],'hidden')
