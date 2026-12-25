import unittest
from unittest.mock import patch
from copy import deepcopy
from projection_bands import inspect
from view_envelope import prepare
from projection_witnesses import options


def ring(*loop):
    return list(zip(loop,loop[1:]+loop[:1]))


def ortho(width,y,station,h):
    return dict(visible=ring((0,0),(width,0),(width,y),(0,y))+
               [((station,0),(station,y)),((0,h),(width,h))],hidden=[])


def sections(l=70,w=50,h=30,at=17):
    a,b=w/2,h/2
    O=(0,0)
    P=(w,h)
    Q=(0,b)
    R=(a,h)
    T=(a,0)
    Z=(w,0)
    K=(a/2,b/2)
    H=(a,b)
    outer=ring(O,Z,P,R,H,Q)
    kiss=dict(visible=ring(O,Q,K,H,R,P,Z)+[(K,T),(R,T),(H,P)],hidden=[(O,K)])
    normal=dict(visible=outer+[(H,P)],hidden=[(O,H)])
    wrong=dict(visible=outer+[(O,P)],hidden=[])
    return dict(given=dict(F=ortho(l,h,at,b),U=ortho(l,w,at,a)),
                options=dict(contact=kiss,ordinary=normal,different=wrong),direction='R')


def rows(q,option):
    return prepare(dict(q['given'],R=q['options'][option]),.001)[0]


class Contact(unittest.TestCase):
    def test_locate_line_with_four_faces_in_model_coordinates(self):
        for w,h,l,s in [(70,35,28,15),(18,42,77,19)]:
            q=sections(l,w,h,s)
            result=inspect(rows(q,'contact'),'R',.001)
            self.assertEqual(result['state'],'edge_contact')
            self.assertEqual(result['nearest_discrepancy_mm'],0)
            self.assertEqual(result['contact_edges'],[((s,w/2,0.),(l,w/2,0.))])
            result=inspect(rows(q,'ordinary'),'R',.001)
            self.assertEqual(result['state'],'projection_match_only')
            self.assertFalse(result['contact_edges'])

    def test_left_view_reverses_model_axis(self):
        q=sections()
        other=q['given']
        def flip(data):
            return {k:[((-a,-b),(-c,-d)) for (a,b),(c,d) in edges] for k,edges in data.items()}
        left=dict(B=other['F'],U=flip(other['U']),L=q['options']['contact'])
        result=inspect(prepare(left,.001)[0],'L',.001)
        self.assertEqual(result['state'],'edge_contact')
        self.assertEqual(result['contact_edges'],[((-70,-25,0.),(-17,-25,0.))])

    def test_matching_ink_cannot_certify_material(self):
        q=sections()
        before=deepcopy(q)
        with patch('projection_witnesses.search',return_value=[]):
            result=options(q)
        self.assertEqual(q,before)
        self.assertFalse(result['witnessed'])
        self.assertEqual(set(q['options']),set(result['review']))
        defect=result['options']['different']['bands']
        self.assertEqual(defect['state'],'no_matching_profile')
        self.assertGreater(defect['nearest_discrepancy_mm'],0.)
        self.assertTrue(defect['disagreement'])
        self.assertEqual(result['options']['contact']['bands']['state'],'edge_contact')

    def test_do_not_guess_an_unregistered_depth_or_omitted_lines(self):
        q=sections()
        q['given']['F']['visible'][-2]=((18,0),(18,30))
        self.assertIsNone(inspect(rows(q,'ordinary'),'R',.001))
        q=sections()
        del q['given']['U']['hidden']
        self.assertIsNone(inspect(rows(q,'ordinary'),'R',.001))
        self.assertIsNone(inspect(prepare(q['given'],.001)[0],'U',.001))
