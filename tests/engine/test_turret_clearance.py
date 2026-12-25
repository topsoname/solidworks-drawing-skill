"""合成孔口、尺寸数字和引线的空间校核。"""
from math import dist, hypot
import unittest
from turret_clearance import plan_dimensions, project_moves


def make_case(cx, cy, dia, scale, side):
    """改变孔径、孔号、文字朝向及比例，无需套用实件尺寸。"""
    r = dia*scale/2
    point = [cx+r, cy, 2.]
    g = {"demo": {381: [381, "c", cx, cy, dia, 360., 2., point, point, [0, 0, 0]]}}
    views = {"demo": {"scale": scale, "type": 7}}
    bar = cx+side*(r+10)
    end = bar+side*19
    u, v = bar-cx, 4.
    length = hypot(u, v)
    row = dict(n="native", t=4, type=6, p=[(bar+end)/2, cy+6, 0], value=dia,
               text=[["<MOD-DIAM>", min(bar, end)+1, cy+4, 0, 3.5, 0],
                     [str(dia), min(bar, end)+5, cy+4, 0, 3.5, 0]],
               line=[[cx+r*u/length, cy+r*v/length, bar, cy+4], [bar, cy+4, end, cy+4]])
    line = [min(bar, end)-3, cy+6, max(bar, end)+4, cy+6]
    return g, views, {"demo": [row, dict(n="guide", t=6, line=[line])]}, {"demo": {"native": [381]}}


class VaryingGeometry(unittest.TestCase):

    def test_native_semicircle_trim_controls_the_permitted_side(self):
        from types import SimpleNamespace as NS
        from math import pi
        from turret_clearance import bind_half_arcs, _arrow, _pose
        for sign,scale in ((1,1.),(-1,.5)):
            g,views,ann,refs=make_case(150,300,34.,scale,1)
            row=ann['demo'][0]
            row.update(type=5,value=17.)
            edge=g['demo'][381]
            edge[5]=180.
            edge[7]=[150.,300+17.*scale,2.]
            edge[8]=[150.,300-17.*scale,2.]
            m=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.15,.30,.002,scale]
            views['demo']['mat']=m
            xyz=[0.,0.,0.,0.,0.,1.,.017]
            cp=NS(UMaxValue=pi,UMinValue=0.,StartPoint=(0.,.017,0.),EndPoint=(0.,-.017,0.))
            part=NS(GetCurve=NS(CircleParams=xyz),GetCurveParams3=cp,
                    GetClosestPointOn=lambda x,y,z:(sign*abs(x),y,z))
            scene=NS(E={'demo':{381:part}},G=g,views=views)
            def info():
                return _arrow(row,g['demo'],scale,[381],m,views['demo'].get('half_mids'))
            self.assertIsNone(info())
            bind_half_arcs(scene,refs,lambda u:u)
            if sign==1:
                self.assertIsNotNone(info())
                self.assertIsNotNone(_pose(row,info(),*row['p'][:2]))
                self.assertTrue(plan_dimensions(g,views,ann,refs)['moves'])
            else:self.assertIsNone(info())
            views['demo']['half_mids'][381][2]+=.006
            self.assertIsNone(info())
            part.GetClosestPointOn=lambda *pt:pt
            bind_half_arcs(scene,refs,lambda u:u)
            self.assertNotIn('half_mids',views['demo'])
            self.assertIsNone(info())

    def test_relocated_mirrored_rescaled(self):
        for cx, cy, dia, scale, side in [(150, 300, 34., 1., 1), (350, 440, 70., .5, -1),
                                           (570, 280, 15., 2., -1)]:
            with self.subTest(dia=dia):
                args = make_case(cx, cy, dia, scale, side)
                result = plan_dimensions(*args)
                mark, = result["moves"]
                self.assertEqual(mark["edge"], 381)
                self.assertGreater(side*(mark["xy"][0]-cx), 0.)
                self.assertAlmostEqual(dist(mark["point"], (cx, cy)), dia*scale/2)
                replay = project_moves(args[2], result["moves"])
                self.assertFalse(plan_dimensions(args[0], args[1], replay, args[3])["moves"])

    def test_cannot_escape_limits_or_exclusions(self):
        args = make_case(200., 300., 34., 1., 1)
        res = plan_dimensions(*args, exclusions=[(180, 240, 290, 370)], limits=(100, 260, 300, 340))
        self.assertFalse(res["moves"])
        self.assertEqual(res["unresolved"][0]["reason"], "no_clear_site")


if __name__ == "__main__":
    unittest.main()
