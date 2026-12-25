"""A radius on the right arc may still visually point at a neighbouring chamfer."""
from copy import deepcopy
from unittest import TestCase

from process_slot_follow import follow
from process_slot_leader import path, read_path, witnesses
from test_process_slot_follow import marks


STYLE = dict(height=3.5,advance=2.,arrow=3.,arrow_width=.8,shelf=1.,tail=6.)
RIM = [((0,0),(0,9)),((0,9),(1,10)),((1,10),(19,10)),((19,10),(20,9)),((20,9),(20,0))]


class SlotLeader(TestCase):
    def test_exit_through_straight_rim_avoids_the_corner(self):
        def call(p, ext=(), style=STYLE):
            return path([14,4],2,p,4.,style,RIM,[],1,1,ext)
        # Heading to a valid patch of whitespace can still cross a tiny bevel.
        self.assertIsNone(call([29,16]))
        route = call([29,11])
        self.assertEqual(route['crossings'],1)
        self.assertEqual(route['witness_crossings'],0)
        self.assertGreater(route['corner_clearance_mm'],1.)
        self.assertEqual(route['elbow_mm'], [24.,9.])
        self.assertEqual(route['tail_mm'], [33.,9.])
        # Both an adjacent dimension arrow and an extension at the shelf matter.
        self.assertIsNone(call([29,11], [((17,4),(17,9))]))
        self.assertIsNone(call([29,11], [((27,8),(27,12))]))
        self.assertIsNone(call([29,11], style=dict(STYLE,arrow=6.)))

    def test_opposite_openings_and_text_shelf(self):
        rim = [[(x,-y) for x,y in edge] for edge in RIM]
        self.assertIsNotNone(path([6,-4],2,[-9,-7],4.,STYLE,rim,[],1,-1))
        self.assertIsNone(path([6,-4],2,[-9,-7],4.,STYLE,rim,[],1,1))
        self.assertIsNone(path([6,-4],2,[-9,-7],4.,STYLE,rim,[[-5,-10,-3,-8]],1,-1))

    def test_witness_starts_at_station_or_edge(self):
        rows = [dict(role='overall',type='v',tips=[[-5,0],[-5,10]]),
                dict(role='origin',type='h',tips=[[0,16],[14,16]])]
        self.assertEqual(witnesses(rows,[0,0,20,10],[[14,4]]),
                         [([0,0],[-5,0]),([0,10],[-5,10]),([0,10],[0,16]),([14,4],[14,16])])

    def test_native_shelf_is_rebuilt_from_the_display_not_assumed(self):
        p,s,d,c = marks()
        k = 'd6'
        op = p['dimensions'][6]
        self.assertTrue(follow(p,s,d,c)['complete'])
        for i in range(7):
            dd = deepcopy(d[k]['dd'])
            if i==0:
                dd['segs'].pop()
            elif i==1:
                dd['segs'][2][1]+=.1
            elif i==2:
                dd['segs'][0][4]+=.1
            elif i==3:
                dd['arrows'][0][4]*=-1
            elif i==4:
                dd['arrows'][0][6]=.123
            elif i==5:
                dd['arrows'][0][8]=3
            else:
                dd['segs'][0][0]=float('nan')
            with self.subTest(i=i), self.assertRaises(ValueError):
                read_path(op,dd,s,p['rim_mm'])
        # Changing a non-target annotation can obstruct an otherwise correct radius.
        x,y=op['leader']['elbow_mm']
        m=deepcopy(d)
        m['d0']['dd']['segs']=[[x,y-2,0.,x,y+2,0.]]
        issue,=follow(p,s,m,c)['checkpoints']
        self.assertEqual(issue['key'],k)
        self.assertIn('相邻尺寸',issue['detail'])
