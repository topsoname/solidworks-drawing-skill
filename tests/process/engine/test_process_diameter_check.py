from math import pi
from unittest import TestCase

from process_diameter_check import check_diameters
from process_rough_contour import trace
from rough_profile_cases import solid


def job(cut=False):
    profile=trace(solid([(8,0),(8,6),(28,6),(28,0)]))
    view='axial'
    mat=[1,0,0,0,1,0,0,0,1,.02,.04,0,1.]
    support=['face',4002,150,[8,-6,-6,28,6,6],[0.,0.,0.,1.,0.,0.,.006]]
    targets=[['edge',['circle',[28.,0.,0.],[1.,0.,0.],6.,2*pi],[support]]]
    if cut:
        targets=[['edge',['line',[8.,y,0.],[28.,y,0.]],[support]] for y in (-6.,6.)]
    rec=dict(view=view,name='id',kind=4,dimension={'axis':'v'},targets=targets,
             lines=[[[48,y],[62,y]] for y in (34,46)])
    proof=dict(views={view:dict(transform=mat)},records=[rec])
    sizes=[dict(name='id',key='width',kind='diameter',view=view,printed_mm='12',reference=False)]
    disp={'width':dict(dd=dict(arrows=[[.06,.046],[.06,.034]]))}
    return dict(profile=profile,proof=proof,display=disp,view=view,sizes=sizes)


class DiameterControls(TestCase):
    def test_cut_or_circle(self):
        for cut in (True,False):
            q=check_diameters(**job(cut))
            self.assertTrue(q['complete'])
            self.assertEqual([8.,28.],q['measurements'][0]['straight'])

    def test_same_value_cannot_justify_wrong_rim(self):
        d=job()
        d['proof']['records'][0]['targets'][0][1][1][0]=26.
        self.assertFalse(check_diameters(**d)['complete'])

    def test_section_edges_must_be_opposed_and_cover_same_interval(self):
        for point in ([8,-6,0],[8,0,6],[9,6,0]):
            d=job(True)
            line=d['proof']['records'][0]['targets'][1][1]
            line[1]=point
            line[2]=[28,*point[1:]]
            self.assertFalse(check_diameters(**d)['complete'])

    def test_wrong_adjacent_support_or_missing_diameter_symbol(self):
        d=job(True)
        d['proof']['records'][0]['targets'][0][2][0][4][6]=.008
        self.assertFalse(check_diameters(**d)['complete'])
        d=job()
        d['sizes'][0]['kind']='length'
        self.assertEqual('diameter_missing',check_diameters(**d)['checkpoints'][0]['kind'])

    def test_loss_of_association_visible_on_sheet(self):
        d=job()
        d['proof']['records'][0]['lines'][0][0][0]=46.
        self.assertFalse(check_diameters(**d)['complete'])
        d=job()
        d['display']['width']['dd']['arrows'][0][1]=.045
        self.assertFalse(check_diameters(**d)['complete'])
