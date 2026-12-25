"""No-arrow leaders must actually continue the associated bevel."""
from itertools import product
from math import dist,pi,sqrt
from types import SimpleNamespace
from unittest import TestCase

from process_chamfer_check import check_chamfers
from process_chamfer_path import extension
from process_printed_size import printed_sizes
from process_turning_bevels import plan_bevels,_set_along
from test_process_chamfer_check import drawing
from test_process_printed_size import length,label
from test_process_turning_bevels import section


def shown(lines,origin=(28.,7.),center=(30.,9.)):
    d=dict(position=list(center),dd=dict(arrows=[],display=[['C2',3.5,list(origin),0.]],
            segs=[[*b,0.,*a,0.] for a,b in lines[::-1]]))
    return dict(lines=lines),d


def sample():
    case=drawing()
    r,d=length(view='axial',name='C')
    r.update(case['proof']['records'][0])
    case['proof']['records']=[r]
    case['display']['bevel']=d
    d['type']=r['dimension']['type']=10
    d['value']=1000*pi/4
    r['dimension'].update(value=pi/4,secondary=dict(value=.002*sqrt(2),tolerance={'type':0}))
    rec,entry=shown([[[22,12],[27,7]],[[27,7],[32,7]],[[22,12],[23,11]]])
    r.update(rec)
    r['placement']=[[[28.,7.],0.]]
    d['position']=entry['position']
    d['dd'].update(entry['dd'])
    label(r,d,'C2')
    return case


def printed(case):
    return printed_sizes(dict(stage='rough_turning',units='mm',proof=case['proof'],display=case['display']))


RULE=dict(form='ordinary_45',leader='along_edge')


class Extension(TestCase):
    def test_two_real_references_and_full_shelf(self):
        case=sample()
        self.assertTrue(printed(case)['complete'])
        result=check_chamfers(**case,rule=RULE)
        self.assertTrue(result['complete'])
        step,=result['measurements']
        self.assertEqual(step['leader'],'along_edge')
        self.assertEqual(step['path']['elbow'],[27,7])
        self.assertAlmostEqual(step['extension_mm'],sqrt(50),places=5)
        self.assertFalse(check_chamfers(**drawing(),rule=RULE)['complete'])

    def test_ghost_extension_or_detached_shelf(self):
        a,b=[20,14],[22,12]
        path=[[22,12],[27,7]]
        shelf=[[27,7],[32,7]]
        self.assertEqual(extension(a,b,*shown([path,shelf]))['outer'],[32,7])
        for lines in ([path,shelf,[[20,14],[18,16]]],[path,shelf,[[22,12],[28,6]]],
                      [path,[[27.1,7],[32,7]]],[path,[[27,7],[31.9,7]]],
                      [path,[[27,7],[31,6]]],[path,shelf,[[22,12],[21,13]]],
                      [[[22,12.1],[27,7]],shelf],[path,shelf,[[23,11],[24,10]]]):
            with self.subTest(lines=lines),self.assertRaises(ValueError):
                extension(a,b,*shown(lines))

    def test_partial_text_or_swapped_end(self):
        lines=[[[22,12],[27,7]],[[27,7],[30,7]]]
        with self.assertRaises(ValueError):
            extension([22,12],[20,14],*shown(lines,origin=(26.,7.),center=(28.,9.)))
        lines=[[[15,19],[20,14]],[[10,19],[15,19]]]
        result=extension([22,12],[20,14],*shown(lines,origin=(10.,19.),center=(12.,21.)))
        self.assertEqual(result['start'],[20,14])
        self.assertEqual(result['outer'],[10,19])

    def test_missing_matrix_gap_or_misread_does_not_pass_by_text(self):
        for bad in (None,False,{},[[],[]]):
            case=sample()
            case['display']['bevel']['dd']['arrows']=bad
            self.assertFalse(printed(case)['complete'])
        case=sample()
        case['proof']['views']['axial']['transform'][12]=.8
        self.assertFalse(printed(case)['complete'])
        case=sample()
        del case['proof']['views']['axial']['transform']
        self.assertFalse(printed(case)['complete'])
        case=sample()
        case['display']['bevel']['dd']['segs'][0][0]+=.2
        self.assertFalse(printed(case)['complete'])
        self.assertFalse(check_chamfers(**case,rule=RULE)['complete'])

    def test_possible_orientations_and_scales(self):
        for v,r,t in product((False,True),(False,True),(.35,1.,1.25)):
            plan=plan_bevels(section(v,r,t),RULE)
            item,=plan['placements']
            self.assertEqual(item['estimated_crossings'],0)
            a,b=item['root_mm'],item['tip']
            elbow,end=item['elbow_mm'],item['outer_mm']
            center=item['position_mm']
            x=center[0]-plan['style']['advance']
            origin=[x,elbow[1]]
            path=extension(a,b,*shown([[elbow,end],[b,elbow]],origin,center))
            self.assertLess(dist(b,path['start']),.002)
        with self.assertRaises(ValueError):
            plan_bevels(section(),dict(RULE,leader='hide_arrow'))

    def test_no_side_effect_on_saved_or_preannotated_document(self):
        for file,sheets,items in [('active',['one'],[]),('',[1,2],[]),
                                  ('',[1],[dict(kind=4,dimension=dict(type=10))])]:
            doc=SimpleNamespace(GetPathName=file,GetSheetNames=sheets)
            with self.assertRaises(ValueError):
                _set_along(doc,dict(records=items))
