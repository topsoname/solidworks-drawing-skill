"""Rows are checked using their true local coordinates, never the foreshortened parent."""
from copy import deepcopy
import unittest

from association_guard import AssociationError
from axial_sections import sections,covers
from bore_pitch import _geometry
from solid_series import validate
from test_solid_series import series
from test_turret_auxiliary import P,N,M,K,J


def slope(pts=((0,0),(26,0)),kind='through'):
    rows,_,_,_=series(kind,pts)
    for h,(x,y) in zip(rows,pts):
        h['entry'].update(center=[25+.8*y,10-.6*y,5+x],normal=N)
        h['other']['normal']=M
    return rows


class SlopeRows(unittest.TestCase):
    def test_grid_is_local_and_pitch_is_not_inferred(self):
        rows=slope(((0,0),(0,24),(32,0),(32,24)))
        self.assertEqual(validate(rows),[[0,2],[1,3]])
        self.assertIsNone(_geometry(rows[0]))
        for i in (0,1,2):
            bad=deepcopy(rows)
            bad[2]['entry']['center'][i]+=.06
            with self.assertRaises(AssociationError):
                validate(bad)
        with self.assertRaises(AssociationError):
            validate(rows[:-1])
        for h in rows:h['entry']['normal']=(0.,.8,.6)
        with self.assertRaises(AssociationError):
            validate(rows)

    def test_choose_section_from_real_parent_and_through_all_members(self):
        shape=dict(bounds=((0,70),(0,30),(-10,60)))
        for pts in (((0,0),(26,0)),((0,0),(0,12))):
            rows=slope(pts,'stepped')
            h=dict(rows[0],series=rows)
            cut,=sections(shape,[h],{'F':P,'J':J,'K':K},[])
            self.assertEqual(cut['base'],'K')
            self.assertTrue(all(covers((5+x,14+y),cut['line']) for x,y in pts))
            with self.assertRaises(AssociationError):
                sections(shape,[h],{'F':P},[])

    def test_annotate_once_keep_both_cut_axes_reject_same_paper_chord(self):
        from solid_series import cut_mates
        from turret_reproject import Projection
        from test_bore_actions import model
        rows,_,_,_=series('blind',[(0,0),(0,30)])
        _,_,d,_=model('blind')
        g=d.G['a']
        for i in (0,1):
            v=deepcopy(g[i])
            v[0]=i+30
            v[3]+=30
            v[5]+=30
            for p in v[8:10]:p[1]+=30
            g[i+30]=v
            d.A['a'][i+30]=[-2,-2]
        def hits():
            q=Projection(d.views['a'],g,d.A['a'])
            return list(cut_mates(q,rows,rows[0]['entry']['face']))
        pair,=hits()
        self.assertEqual(set(pair['edges']),{30,31})
        self.assertEqual(pair['value'],8.)
        for i in (30,31):
            for p in g[i][8:10]:
                p[0]=.1
        self.assertEqual(hits(),[])
        for i in (30,31):
            for p in g[i][8:10]:p[0]=0.
        del g[31]
        self.assertEqual(hits(),[])
