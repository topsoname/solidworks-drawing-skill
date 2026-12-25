import unittest
from dimension_evidence import check
from taper_pin import inspect_solids
try:
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
    from terminal_seat import _translate
except ImportError:BRepAlgoAPI_Cut=None


class Pin(unittest.TestCase):
    def setUp(self):
        self.job=dict(id='a',kind='taper_pin',narrow_at='start',
                      pin=dict(span_mm=[-2,28],diameters_mm=[5,8]),
                      bores={'rear':dict(span_mm=[1,6],diameters_mm=[5.1,5.6]),
                             'core':dict(span_mm=[8,17],diameters_mm=[5.8,6.7])})

    def test_one_pin_one_shift(self):
        r=check(self.job)
        self.assertEqual(r['issues'],[])
        self.assertAlmostEqual(r['shift_mm'],2)
        self.job['bores']['core']['diameters_mm']=[5.75,6.65]
        r=check(self.job)
        self.assertIn('seat_positions_disagree',r['issues'])
        self.assertNotIn('shift_mm',r)
        self.assertAlmostEqual(r['shift_spread_mm'],.5)

    def test_reversed_as_a_set_is_still_reversed(self):
        self.job['narrow_at']='end'
        r=check(self.job)
        self.assertEqual(r['issues'],['small_end_reversed'])
        self.assertFalse(any(x['issues'] for x in r['seats'].values()))
        self.job.pop('narrow_at')
        self.assertIn('confirm_small_end',check(self.job)['issues'])

    def test_single_bore_reversed_and_unphysical_input(self):
        self.job['bores']['rear']['diameters_mm'].reverse()
        self.assertIn('rear:taper_reversed',check(self.job)['issues'])
        for k,v in [('bores',{}),('narrow_at','up'),('pin',{})]:
            with self.assertRaises((KeyError,ValueError)):check(dict(self.job,**{k:v}))


def single(body):
    t,=_objects(body,TopAbs_SOLID)
    return t


def cut(a,b):
    return single(BRepAlgoAPI_Cut(a,b).Shape())


def box(a,b):
    return BRepPrimAPI_MakeBox(gp_Pnt(-15,-15,a),30,30,b-a).Shape()


@unittest.skipUnless(BRepAlgoAPI_Cut,'optional geometry kernel')
class Contact(unittest.TestCase):
    def setUp(self):
        p=BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0,0,30),gp_Dir(0,0,1)),3.,2.,20.).Shape()
        sleeve=cut(box(32,48),BRepPrimAPI_MakeBox(gp_Pnt(-10,-16,36),20,32,8).Shape())
        self.models={'sleeve':cut(sleeve,p),'shaft':cut(box(37,43),p),
                     'pin':_translate(p,(0,0,1),3),
                     'key':BRepPrimAPI_MakeBox(gp_Pnt(30,-1,42),9,2,4).Shape()}
        self.spec=dict(kind='taper_pin',id='q',axis=[0,0,1],origin=[0,0,40],pin='pin',
                       ratio='1:10',bores={'sleeve':[-6,6],'shaft':[0]},
                       witness=dict(part='key',side='small'))

    def test_journal_flange_stations_same_on_reversed_axis(self):
        for sign in (1,-1):
            r=inspect_solids(dict(self.spec,axis=[0,0,sign]),self.models)
            self.assertEqual(r['issues'],[])
            self.assertTrue(r['trial_available'])
            self.assertAlmostEqual(r['translation_mm'][2],-3)
            self.assertEqual(len(r['seats']['sleeve']['relative_spans_mm']),2)
            self.assertEqual(r['actual_narrow_at'],'end' if sign==1 else 'start')

    def test_missing_member_and_midgap(self):
        self.spec['bores']['sleeve'].append(0)
        r=inspect_solids(self.spec,self.models)
        self.assertIn('sleeve:missing_pin_contact',r['issues'])
        self.assertFalse(r['trial_available'])
        self.models.pop('shaft')
        with self.assertRaises(ValueError):inspect_solids(self.spec,self.models)

    def test_witness_must_supply_direction_independently(self):
        self.spec['witness']['part']='shaft'
        with self.assertRaises(ValueError):inspect_solids(self.spec,self.models)
        self.spec['witness']['part']='key'
        for dz,reason in [(-4,'witness_straddles_origin'),(-8,'small_end_reversed')]:
            models=dict(self.models,key=_translate(self.models['key'],(0,0,1),dz))
            r=inspect_solids(self.spec,models)
            self.assertFalse(r['trial_available'])
            self.assertIn(reason,r['issues'])
            self.assertNotIn('translation_mm',r)
        r=inspect_solids(dict(self.spec,narrow_at='start'),self.models)
        self.assertIn('direction_evidence_conflict',r['issues'])

    def test_neighbour_blocks_the_joint_placement(self):
        r=inspect_solids(self.spec,dict(self.models,stop=box(28,31)))
        self.assertIn('solid_overlap:stop',r['issues'])
        self.assertFalse(r['trial_available'])
