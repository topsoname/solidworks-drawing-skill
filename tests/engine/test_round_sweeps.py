"""Use actual mouths and both projections before accepting a round form."""
from importlib.util import find_spec
from math import pi
import unittest


def wheel(radius,x=0,y=0):
    return dict(center=[x,y],radius=radius)


def shaft(bore_end=0):
    f=dict(visible=[[(-18,0),(18,0)],[(18,0),(18,13)],[(-18,0),(-18,13)],
                    [(-18,13),(18,13)],[(11,13),(9,35)],[(-11,13),(-9,35)],
                    [(-9,35),(9,35)]],hidden=[[(6,26),(6,35)],[(-6,26),(-6,35)],
                    [(-6,26),(6,26)],[(4,bore_end),(4,26)],[(-4,bore_end),(-4,26)]])
    if bore_end:f['hidden'].append([(-4,bore_end),(4,bore_end)])
    return dict(F=f,U=dict(visible=[wheel(r)for r in (18,11,9,6,4)],hidden=[]))


def paired(v,w,r,c=(3.,1.,-4.)):
    from projection_frame import AXES
    i=abs(AXES[w][2])
    k=6-i-abs(AXES[v][2])
    def pt(x,y):
        base=list(c)
        base[i-1]+=x
        base[k-1]+=y
        return [base[abs(t)-1]*(1 if t>0 else -1)for t in AXES[v][:2]]
    return dict(visible=[dict(center=pt(x,0),radius=r)for x in [-r,r]]+
                [[pt(-r,y),pt(r,y)] for y in [-r,r]],hidden=[])


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Circular(unittest.TestCase):
    def test_pair_with_blind_or_through_center(self):
        from recover_views import solve
        for z in (0,5):
            job=dict(method='third',given=shaft(z),output=['L','U'])
            result,svg=solve(job,orthographic=True)
            self.assertIn('<svg',svg)
            self.assertEqual(result['state'],'consistent_envelope')
            self.assertFalse(result['complete'])
            row=result['candidates']['1']
            plan=row['round_form']
            self.assertEqual(plan['type'],'turned')
            self.assertEqual(plan['axis'],'Z')
            self.assertEqual(plan['stations'][0]['inside'],[0.,0.] if z else [4.,4.])
            self.assertEqual(plan['stations'][-1]['inside'],[6.,6.])
            expected=pi*(18**2*13+22*(11**2+11*9+9**2)/3-6**2*9-4**2*(26-z))
            self.assertAlmostEqual(row['volume_mm3'],expected,places=5)
            self.assertEqual(len(row['views']['U']['curves']),5)

    def test_no_silent_blind_guess_or_disappearing_third_view(self):
        from recover_views import solve
        g=shaft(5)
        g['F']['hidden'].pop()
        result,_=solve(dict(given=g))
        self.assertFalse(result['candidates'])
        del g['F']['hidden']
        with self.assertRaises(ValueError):solve(dict(given=g))
        g=shaft(5)
        g['R']=shaft(0)['F']
        self.assertEqual(solve(dict(given=g))[0]['state'],'review')

    def test_sphere_and_common_of_perpendicular_cylinders(self):
        from recover_views import solve
        circle=dict(visible=[wheel(11)],hidden=[])
        result,svg=solve(dict(method='first',given=dict(U=circle,L=circle),output=['F']),orthographic=True)
        self.assertIsNone(svg)
        self.assertEqual(result['state'],'ambiguous')
        self.assertEqual({p['round_form']['type']for p in result['candidates'].values()},
                         {'sphere','common'})
        self.assertTrue(result['inspect'])
        self.assertEqual(result['inspect'][0]['view'],'F')
        self.assertEqual(len(result['candidates']['1']['views']['F']['curves']),1)
        self.assertEqual(len(result['candidates']['2']['views']['F']['visible']),6)

    def test_two_observed_tangent_pairs_determine_visible_mitre(self):
        from recover_views import solve
        from projection_frame import AXES
        for v,w,r in [('U','L',9.),('B','U',16.3),('F','D',11.)]:
            left=paired(v,w,r)
            given={v:left,w:paired(w,v,r)}
            target=next(name for name,axes in AXES.items()
                        if abs(axes[2]) not in (abs(AXES[v][2]),abs(AXES[w][2])))
            result,_=solve(dict(given=given,output=[target]))
            self.assertEqual(result['state'],'consistent_envelope')
            row=result['candidates']['1']
            self.assertEqual(row['round_form']['type'],'mitres')
            self.assertAlmostEqual(row['volume_mm3']/r**3,4*pi-8/3,places=7)
            self.assertEqual(len(row['views'][target]['visible']),6)
            self.assertFalse(row['views'][target]['hidden'])
            left['visible'].pop()
            self.assertEqual(solve(dict(given=given))[0]['state'],'review')
