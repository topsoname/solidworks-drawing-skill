from copy import deepcopy
from unittest import TestCase

from process_rough_template import measure_form, note_space, _resolve, block_bounds
from process_turning_paper import paper_plan
from test_process_turning_paper import sample


def frame(x,y,w,h):
    return [[x,y,x+w,y],[x+w,y,x+w,y+h],[x+w,y+h,x,y+h],[x,y+h,x,y]]


def block(x,y,w,h,k=1.,rot=False):
    basis=[0,1,0,-1,0,0,0,0,1] if rot else [1,0,0,0,1,0,0,0,1]
    matrix=basis+[x*.001,y*.001,0,k,0,0,0]
    lines=[]
    for a,b,c,d in frame(0,0,w,h):
        lines.extend([2,a*.001,b*.001,0,c*.001,d*.001,0])
    return dict(matrix=matrix,lines=lines)


def source():
    lines=frame(9,6,280,195)+frame(96,6,193,46)+frame(180,6,109,28)
    # Reversed, split frame line, an extra copy, a zone mark and a title diagonal.
    lines[2]=[289.,201.,89.,201.]
    lines.extend([[9,201,89,201],[180,201,246,201],[150,201,150,209],[120,14,130,20]])
    return dict(paper='A4',sheet_mm=[297,210],segments=lines,margin_mm=1.,line_mm=.35,
                blocks=[block(261,52,14,3,2),block(96,6,20,29,rot=True),block(118,12,66,14,.3)],
                links=dict(number=[219,11],name=[219,30],scale=[184,36],category=[275,55]),
                notes=dict(position=[82.,111.,0.],extent=[81.8,96.,0.,122.,111.3,0.]))


class Frame(TestCase):
    def test_use_real_inner_rails_and_transformed_blocks(self):
        obj=source()
        saved=deepcopy(obj)
        result=measure_form(**obj)
        self.assertEqual(obj,saved)
        self.assertEqual(result['frame'],[9,6,289,201])
        self.assertEqual(result['fixed'],[[96,6,289,52],[67,6,96,26],[261,52,289,58]])
        self.assertEqual(result['field'],[10,59,288,200])
        self.assertEqual(result['line_mm'],.35)
        self.assertAlmostEqual(result['note_space']['size'][0],40.2)
        self.assertAlmostEqual(result['note_space']['size'][1],15.3)

    def test_actual_anchor_follows_measured_note_not_global_estimate(self):
        measured=measure_form(**source())
        request=sample()
        request['templates']=[measured]
        del request['notes_mm']
        first=paper_plan(request)
        self.assertTrue(first['complete'])
        for plan in first['plans']:
            q=plan['notes']
            self.assertAlmostEqual(q['anchor'][0]-q['box'][0],.2)
            self.assertAlmostEqual(q['box'][3]-q['anchor'][1],.3)
            self.assertAlmostEqual(q['box'][2]-q['box'][0],40.2)
        request['notes_mm']=[71,21]
        self.assertEqual(first,paper_plan(request))
        measured['note_space']['inset'][0]=-2.
        with self.assertRaises(ValueError):paper_plan(request)

    def test_different_text_formats_with_same_property_name(self):
        fields=dict(number='$PRP:"Part Number"')
        marks=[('<FONT size=16PTS>$PRP:"Part Number"',[7,9]),('$PRP:"Part"',[17,19])]
        self.assertEqual(_resolve(marks,fields),dict(number=[7,9]))
        with self.assertRaises(ValueError):_resolve(marks+marks,fields)
        with self.assertRaises(ValueError):_resolve(marks[1:],fields)

    def test_reject_incomplete_or_wrong_frame_evidence(self):
        for case in ('gap','title','other','no_block','sub','z','duplicate','zero','lettering','empty'):
            with self.subTest(case=case):
                v=source()
                if case=='gap':v['segments'][2][2]+=1.
                if case=='title':v['links']['scale']=[20,40]
                if case=='other':v['segments'].append([52,90,65,94])
                if case=='no_block':v['blocks']=v['blocks'][1:]
                if case=='sub':v['blocks'][0]['sub']=1
                if case=='z':v['blocks'][0]['matrix'][11]=.035
                if case=='duplicate':v['blocks'][0]['lines'].append(1)
                if case=='zero':v['blocks'][0]['matrix'][12]=0.
                if case=='lettering':v['notes']['position'][0]=122.
                if case=='empty':v['segments']=[]
                with self.assertRaises(ValueError):measure_form(**v)

    def test_actual_sheet_and_text_coordinates(self):
        self.assertEqual(block_bounds(block(31,4,20,27,rot=True)),[4,4,31,24])
        self.assertEqual(note_space([20,86,0],[21,70,0,52,85,0]),dict(size=[32,16],inset=[0,0]))
        with self.assertRaises(ValueError):note_space([20,86,0],[21,70,0,52,85,1])
