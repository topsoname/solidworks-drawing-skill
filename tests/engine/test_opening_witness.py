from unittest import TestCase
from dimension_evidence import check
from section_passage import inspect
import review_plan


def slot(mirror=1):
    # Oblique, unequal scale. The image span is deliberately unlike the print.
    def p(x,y):return [31+mirror*x*3,72+x*2-y*5]
    return dict(id='front',kind='opening_witness',epsilon=.2,across=[0,-1],
                centres=[p(0,0),p(15,0)],
                rims=dict(along=[p(-4,0),p(19,0)],across=[p(1,4),p(6,-4)]),
                stations=dict(along={'end':p(27,9)},across={'top':p(25,9)}),
                links=[dict(key='t',tips=[p(-9,9),p(-9,0)],value=14),
                       dict(key='p',tips=[p(15,-16),p(0,-16)],value=23),
                       dict(key='e',tips=[p(15,-16),p(27,-16)],value=14)]),p


class Opening(TestCase):
    def test_equal_offsets_never_supply_width(self):
        for mirror in (1,-1):
            case,p=slot(mirror)
            row=check(case)
            self.assertEqual(row['missing'],['width'])
            self.assertEqual(row['expected'],dict(arc_pitch=23))
            self.assertEqual([q['purpose'] for q in row['attachments'].values()],
                             ['centre_location','arc_pitch','centre_location'])
            case['links'].append(dict(key='total',tips=[p(-4,16),p(19,16)],value=37))
            row=check(case)
            self.assertEqual(row['expected'],dict(arc_pitch=23,width=14,overall=37,radius=7))
            self.assertEqual(row['via']['width'],dict(total=1,p=-1))
            self.assertFalse(row['issues'])

    def test_radius_outer_wall_and_centre(self):
        case,p=slot()
        case['links']+=[dict(key='gap',tips=[p(28,9),p(28,4)],value=8)]
        row=check(case)
        self.assertEqual(row['expected']['width'],12)
        self.assertEqual(row['via']['width'],dict(t=2,gap=-2))
        case['links'].append(dict(key='r',known='radius',value=6,reference=True))
        self.assertEqual(check(case)['checks'][0]['status'],'consistent')
        case['links'][-1].update(value=8,reference=False)
        row=check(case)
        self.assertNotIn('expected',row)
        self.assertIn('source_conflict',row['issues'])

    def test_projection_alias_and_uncontrolled_reference(self):
        case,p=slot()
        case['links'].append(dict(key='w',tips=[p(20,-4),p(20,4)],value=10,reference=True))
        self.assertEqual(check(case)['missing'],['width'])
        case['stations']['across']['also']=p(20,4)
        self.assertIn('ambiguous_tip',check(case)['issues'])
        case,p=slot()
        case['links'].append(dict(key='z',tips=[p(10,3),p(50,-4)],value=10))
        self.assertIn('off_axis_tips',check(case)['issues'])
        with self.assertRaises(ValueError):check(dict(case,across=[3,2]))

    def test_round_and_triangular_heads(self):
        case=dict(id='seat',kind='opening_witness',along=[1,0],centres=[[9,7]],epsilon=.1,
                  rims=dict(across=[[9,2],[9,12]]),stations=dict(across=dict(base=[12,-9])),
                  links=[dict(key='height',tips=[[20,7],[20,-9]],value=28)])
        self.assertEqual(check(case)['missing'],['diameter'])
        case['links'].append(dict(key='bore',tips=[[[19,-3],[21,-3],[20,2]],
                                                    [[19,17],[20,12],[21,17]]],value=12))
        row=check(dict(case,compare={'diameter':24}))
        self.assertEqual(row['expected']['diameter'],12)
        self.assertEqual(row['issues'],['reference_conflict'])

    def test_route_without_guessing(self):
        data=review_plan.example()
        data['evidence_checks']=[slot()[0]]
        result=review_plan.review(data)
        self.assertEqual(result['ai_review']['by_route'],{'evidence':1})
        action=result['ai_review']['tasks'][0]
        self.assertEqual(action['evidence']['missing'],['width'])


def cheeks(a,b):
    return [[[-12,a],[-4,a],[-4,b],[-12,b]],[[4,a],[14,a],[14,b],[4,b]]]


def opening(*loops,back=28):
    return dict(complete=True,loops=list(loops),entry=[[-4,0],[4,0]],back=[16,back],epsilon=.001)


def floor(*end):
    return opening([[-12,0],[-4,0],[-4,12],*end,[4,12],[4,0],[12,0],[12,28],[-12,28]])


class Passages(TestCase):
    def test_floor_and_drill_point_keep_wall_end(self):
        self.assertEqual(inspect(floor([1,12]))['status'],'flat_blind')
        q=inspect(floor([0,15]))
        self.assertEqual((q['status'],q['through']),('point_blind',False))
        self.assertEqual(q['wall_end'],[0,12])
        self.assertEqual(q['tip'],[0,15])
        self.assertNotIn('through',inspect(floor([2,15])))
        self.assertNotIn('through',inspect(floor([-1,12],[-1,18],[1,18],[1,12])))

    def test_one_side_not_an_outlet(self):
        s=opening(*cheeks(0,28))
        self.assertTrue(inspect(s)['through'])
        self.assertNotIn('through',inspect(dict(s,complete=False)))
        self.assertNotIn('through',inspect(dict(s,back=[12,33])))
        s['loops'][0][2][1]=26
        self.assertEqual(inspect(s)['status'],'unequal_walls')

    def test_split_cheeks_do_not_get_an_air_depth(self):
        s=opening(*cheeks(0,8),*cheeks(19,28))
        q=inspect(s)
        self.assertTrue(q['through'])
        self.assertEqual(q['status'],'interrupted_through')
        self.assertEqual(q['wall_spans'],[[[0,0],[0,8]],[[0,19],[0,28]]])
        s['loops'].append([[-1,10],[2,10],[2,11],[-1,11]])
        self.assertEqual(inspect(s)['status'],'obstructed_cut')

    def test_inclination_and_stroke_splits(self):
        s=opening(*cheeks(0,28))
        s['loops'][0].insert(2,[-4,7])
        def p(x,y):return [3*x+4*y+3,4*x-3*y-7]
        for key in ['entry','loops']:
            if key=='entry':s[key]=[p(*q) for q in reversed(s[key])]
            else:s[key]=[[p(*q) for q in loop] for loop in s[key]]
        s['back']=p(*s['back'])
        self.assertTrue(inspect(s)['through'])
        self.assertEqual(inspect(s)['wall_end'],p(0,28))

    def test_local_exit_and_later_obstacle(self):
        s=opening(*cheeks(0,28),[[-8,34],[12,32],[12,40],[-8,40]])
        self.assertEqual(inspect(s)['status'],'material_beyond_exit')
        self.assertNotIn('through',inspect(s))
        s=opening(*cheeks(0,28),[[2,3],[5,9],[5,3],[2,9]])
        self.assertEqual(inspect(s)['status'],'non_simple_cut')

    def test_callout_cannot_replace_a_cut(self):
        case=dict(id='h',kind='hole_callout',measure='pilot_through',callout='Ø9')
        self.assertEqual(check(case)['need'],'exit_or_floor')
        src=dict(feature='h',origin='axial_section',section=floor())
        case.update(sources=[src])
        self.assertIs(check(case)['expected'],False)
        self.assertEqual(check(dict(case,callout='Ø9通孔'))['issues'],['source_conflict'])
        src['section']=opening(*cheeks(0,28))
        self.assertIs(check(case)['expected'],True)
        self.assertEqual(check(dict(case,callout='M10↧17 Ø9',measure='thread_through'))['need'],'thread_end')
        self.assertNotIn('expected',check(dict(case,measure='pilot_depth')))
        src.update(feature='other')
        self.assertNotIn('expected',check(case))


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
except ImportError:
    pass
else:
    from section_planes import sections

    class RealSection(TestCase):
        def test_two_indistinguishable_front_rims(self):
            body=BRepPrimAPI_MakeBox(32,16,30).Shape()
            passage=dict(id='pilot',entry=[[12,30],[20,30]],back=[31,0])
            spec=dict(kind='full',parent='U',at=8,id='q',passages=[passage])
            for z in [-2,6]:
                cut=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(16,8,z),gp_Dir(0,0,1)),4,36).Shape()
                shape=BRepAlgoAPI_Cut(body,cut).Shape()
                row,=sections(shape,'F',[spec])
                self.assertEqual(row['passages'][0]['through'],z<0)
                with self.assertRaises(ValueError):
                    sections(shape,'F',[dict(spec,kind='half',side='left',divider=16)])
