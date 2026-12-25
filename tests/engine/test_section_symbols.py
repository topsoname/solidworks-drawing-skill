"""Section leaders are local obstacles even when they are not annotations."""
from types import SimpleNamespace as NS
import unittest
from association_guard import AssociationError
from section_symbols import decode,obstacles,clearance


def info(n,base):
    def arrow(x):
        return [x,.3,0,x,.306,0,.004,.001,1]
    return [2,n]+[4,-.03,0,0,.04,0,0]*n+arrow(base)+arrow(base+.12)+[
        base-.002,.309,0,base+.125,.309,0,.0035]


class Arrows(unittest.TestCase):
    def test_multiple_cuts_repeat_the_layer_field(self):
        v=NS(GetSectionLineInfo2=[2.,*info(1,.1),*info(3,.44)],GetSectionLineStrings=['A','BB'])
        names=obstacles({'F':v,'U':NS(GetSectionLineInfo2=[])},lambda x:x)
        self.assertEqual(len(names),8)
        self.assertTrue(all(h['view']=='F' for h in names))
        self.assertEqual(names[4]['label'],'BB')
        self.assertAlmostEqual(names[4]['box'][0],438.85)
        self.assertTrue(all(a['box'][2]-a['box'][0]<16 for a in names))
        self.assertEqual(len({p['end'] for p in names}),2)

    def test_real_extension_crossing_arrow_is_not_a_free_label(self):
        from section_symbols import conflicts,verify
        v=NS(GetSectionLineInfo2=[1.,*info(1,.1)],GetSectionLineStrings=['J'])
        marks=obstacles({'F':v},lambda x:x)
        row=dict(kind=4,view='front',name='n',
                 lines=[[[80.,300.],[130.,300.]],[[80.,300.4],[130.,300.4]]])
        self.assertEqual(list(conflicts([row],marks)),[('front','n','F','J',0)])
        report=dict(section_marks=marks)
        proof=dict(records=[row])
        with self.assertRaises(AssociationError):verify({'F':v},report,proof,lambda x:x)
        row['lines']=[[[106,300],[205,300]]]
        verify({'F':v},report,proof,lambda x:x)
        v.GetSectionLineStrings=['T']
        with self.assertRaises(AssociationError):verify({'F':v},report,proof,lambda x:x)

    def test_unreadable_metadata_is_not_free_space(self):
        for d in ([2,*info(1,.1)],[1,*info(1,.2),99.],[1,*info(2,.3)[:-2]],[1.,1.,.2]):
            with self.assertRaises(AssociationError):decode(d)
        self.assertFalse(decode(None))
        self.assertFalse(decode([0.]))

    def test_location_only_extends_exposed_leg_on_axis(self):
        mat=[1,0,0,0,1,0,0,0,1,.11,.15,0,.5]
        p=[(-37.,3.),(10.,3.),(10.,16.),(43.,16.)]
        def move(centers,others=()):
            return clearance(p,mat,[(-28,38),(-20,20),(-4,4)],centers,(10,10,300,400),others)
        self.assertIs(move([]),p)
        self.assertEqual(move([(4,3,3)]),[(-72.,3.),*p[1:]])
        self.assertEqual(move([(4,3,3),(16,16,2)]),[(-72.,3.),*p[1:-1],(82.,16.)])
        self.assertIs(move([(4,3,3)],[(66,149,75,152)]),p)
        self.assertEqual(move([(38,16,0)],[(66,149,75,152)])[-1],(82.,16.))

    def test_no_extension_inside_stock_or_past_sheet(self):
        m=[1,0,0,0,1,0,0,0,1,.12,.14,0,.25]
        p=[(-29,0),(39,0)]
        self.assertIs(clearance(p,m,[(-30,30),(-20,20),(-20,20)],[(0,0,2)],
                                (0,50,150,400),[]),p)


class AutomaticAxes(unittest.TestCase):
    def test_unrequested_main_axis_keeps_extension_clear(self):
        from section_symbols import automatic_centers
        line=[(0,-85),(0,85)]
        shape=dict(section=line,bounds=[(-98,98),(-75,75),(0,35)],align=[dict(xy=(0,0))])
        mat=[1,0,0,0,1,0,0,0,1,.20,.2,0,.5]
        centers=automatic_centers(shape)
        self.assertEqual(clearance(line,mat,shape['bounds'],centers,(5,5,400,350),[]),
                         [(0,-119),(0,119)])
        self.assertEqual(automatic_centers(dict(shape,section=None)),[])
