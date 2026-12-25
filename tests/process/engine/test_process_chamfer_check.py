from unittest import TestCase
from process_chamfer_check import _tip, check_chamfers
from process_rough_contour import trace
from rough_profile_cases import solid


def drawing():
    profile=trace(solid([(0,0),(0,14),(20,14),(22,12),(22,0)]))
    points=[[20,14,0],[22,12,0]]
    ref=[['edge',['line',*points],[['face',4003]]],
         ['edge',['line',points[1],[22,0,0]],[['face',4001]]]]
    record=dict(kind=4,name='C',targets=ref,view='axial',lines=[
        [[22,12],[24,10]],[[23,11],[28,8]],[[28,8],[33,8]]])
    proof=dict(views={'axial':dict(transform=[1,0,0,0,1,0,0,0,1,0,0,0,1])},records=[record])
    display={'bevel':dict(dd=dict(arrows=[[.023,.011,0.]]))}
    sizes=[dict(name='C',key='bevel',kind='chamfer',view='axial',text='C2',reference=False,
                printed_mm='2')]
    return dict(profile=profile,proof=proof,display=display,view='axial',sizes=sizes)


class Bevel(TestCase):
    def test_real_extension_and_direct(self):
        d=drawing()
        q=check_chamfers(**d)
        self.assertTrue(q['complete'])
        self.assertAlmostEqual(q['measurements'][0]['extension_mm'],2**.5,5)
        self.assertEqual(_tip([1,2],[0,3],[2,1],[[[1,2],[5,3]]]),0.)

    def test_neighbor_must_reach_the_same_physical_corner(self):
        for ends in (([22,-12,0],[22,0,0]),([22,12,0],[22,3,0]),([22,12,0],[22,0,1])):
            d=drawing()
            d['proof']['records'][0]['targets'][1][1]=['line',*ends]
            self.assertFalse(check_chamfers(**d)['complete'])
        d=drawing()
        d['proof']['records'][0]['targets'][1][1]=['line',[22,12,0],[22,-12,0]]
        self.assertTrue(check_chamfers(**d)['complete'])

    def test_infinite_line_and_gap_do_not_connect(self):
        for p in ([23,11],[23.25,11],[25,9]):
            d=drawing()
            d['display']['bevel']['dd']['arrows'][0]=[x/1000 for x in p]
            lines=d['proof']['records'][0]['lines']
            lines[1][0]=p
            if p==[23,11]:
                lines[0][0]=[22.1,11.9]
            self.assertFalse(check_chamfers(**d)['complete'])

    def test_same_value_different_target_or_missing_feature(self):
        d=drawing()
        d['proof']['records'][0]['targets'][0][1][1]=[20.,-10.,0.]
        self.assertFalse(check_chamfers(**d)['complete'])
        d=drawing()
        d['sizes']=[]
        self.assertEqual(check_chamfers(**d)['checkpoints'][0]['kind'],'unaccounted_cone')
