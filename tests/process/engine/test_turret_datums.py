"""Generate a four-pad fixture with independently selectable seating and bore evidence."""
from math import pi
import unittest

from turret_datums import infer


def fixture(sign=1, shift=0., scale=1., all_stops=False):
    faces,bores={},{}
    def add(key,kind,box,area,params):
        a,b=box[:3],box[3:]
        limits=[sorted((sign*scale*a[0]+shift,sign*scale*b[0]+shift)),
                [scale*a[1],scale*b[1]],[scale*a[2],scale*b[2]]]
        bounds=[pair[k]for k in (0,1)for pair in limits]
        if kind==4001:
            props=[sign*params[0],*params[1:]]
        else:
            props=[sign*scale*params[0]+shift,scale*params[1],scale*params[2],
                   sign*params[3],params[4],params[5],scale*params[6]]
        faces[key]=dict(j=key,code=[kind,scale**2*area,bounds],props=props,rev=kind==4002)
    for seat,(x,y) in enumerate(((0,0),(0,87),(127,0),(127,87))):
        add(seat,4001,[x-18,y-14,0,x+18,y+14,0],910.,[0,0,1])
        for index,(dx,dy) in enumerate(((-10,-7),(10,-7),(-10,7),(10,7))):
            j=100+4*seat+index
            u,v=x+dx,y+dy
            add(j,4002,[u-2,v-2,-8,u+2,v+2,0],pi*4*8,[u,v,0,0,0,1000,2])
            bores[j]=[[j,seat]]
        if seat>=2 or all_stops:
            for side in (-1,1):
                t=x+18*side
                add(10*(seat+1)+side,4001,[t,y-14,0,t,y+14,4],108.,[-side,0,0])
    for k,(a,b,r) in enumerate(((30,42,16),(42,54,24),(54,66,16))):
        add(200+k,4002,[a,41-r,-35-r,b,41+r,-35+r],
            (b-a)*2*pi*r,[a,41,-35,1000,0,0,r])
    return faces,bores


class DatumTests(unittest.TestCase):
    def test_primary_column_and_its_inner_shoulder(self):
        for sign,shift,scale in ((1,0.,1.),(-1,83.,1.5),(1,-51.,.625)):
            with self.subTest(sign=sign,scale=scale):
                faces,bores=fixture(sign,shift,scale)
                result=infer(list(reversed(list(faces.values()))),bores)
                self.assertEqual(result['A1'],[2,3])
                self.assertEqual(result['A2'],[0,1])
                self.assertEqual(result['B'],[29,39])
                self.assertEqual(result['B_opposite'],[31,41])
                self.assertEqual(result['C'],[200,202])
                self.assertEqual(result['C_diameter'],32.*scale)
                self.assertEqual(result['seat_width'],36.*scale)
                self.assertNotIn('fit',result)

    def test_equal_evidence_for_both_columns_does_not_imply_order(self):
        result=infer(*fixture(all_stops=True))
        self.assertEqual(result['A'],[0,1,2,3])
        self.assertIn('ambiguous_shoulder_row',result['ambiguities'])
        self.assertFalse(any(result[k] for k in ('A1','A2','B','C')))

    def test_no_inner_pair_never_substitutes_outer(self):
        faces,bores=fixture()
        del faces[29]
        result=infer(faces,bores)
        self.assertEqual(result['B_opposite'],[31,41])
        self.assertFalse(result['B'])
        self.assertIn('no_unique_inner_shoulder',result['ambiguities'])

    def test_single_pad_missing_a_physical_opening(self):
        faces,bores=fixture()
        del bores[106]
        result=infer(faces,bores)
        self.assertIn('no_verified_four_pad_pattern',result['ambiguities'])
        self.assertFalse(result['A'])

    def test_one_large_diameter_cannot_establish_the_datum_by_itself(self):
        faces,bores=fixture()
        del faces[200]
        result=infer(faces,bores)
        self.assertEqual(result['B'],[29,39])
        self.assertFalse(result['C'])
        self.assertIn('no_unique_segmented_bore',result['ambiguities'])


if __name__ == '__main__':
    unittest.main()
