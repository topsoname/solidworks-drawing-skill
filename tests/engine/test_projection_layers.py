"""A hidden depth change can be a slot or a second bevel."""
import unittest
from importlib.util import find_spec
from tempfile import TemporaryDirectory
from pathlib import Path


def problem():
    def border(lo,hi):
        rect=[(-9,lo),(36,lo),(36,hi),(-9,hi)]
        return list(zip(rect,rect[1:]+rect[:1]))
    front=border(3,40)
    for level,height in [(3,11),(40,27)]:
        path=[(-9,level),(1,height),(24,height),(36,level)]
        front.extend(zip(path,path[1:]))
    def step(start,stop):
        return [((-9,stop),(36,stop)),*(( (x,start),(x,stop)) for x in [1,24])]
    return dict(given=dict(U=dict(visible=border(-2,50)+step(-2,13),hidden=step(13,26)),
                           F=dict(visible=front,hidden=[])),output=['L'],method='first')


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Layers(unittest.TestCase):
    def test_separate_and_render(self):
        from recover_views import solve
        with TemporaryDirectory() as base:
            path=Path(base)/'layers'
            result,_=solve(problem(),variants=path)
            self.assertEqual(result['scope'],'layered_prisms')
            self.assertEqual(result['state'],'ambiguous')
            self.assertFalse(result['complete'])
            self.assertEqual(len(result['examples']),2)
            self.assertEqual(len(list(path.glob('*.svg'))),4)
            self.assertEqual(result['inspect'][0]['view'],'L')
        answers=list(result['candidates'].values())
        self.assertEqual({len(r['views']['L']['hidden']) for r in answers},{0,4})
        # Verify against area times length, without fitting to the solver.
        full=45*37*52
        top=34*13
        bottom=34*8
        web=45*37-top-bottom
        self.assertEqual({round(r['proof']['volume_mm3'],4) for r in answers},
                         {full-top*15-cut*28 for cut in (web,bottom)})
        for row in answers:
            self.assertFalse(row['discrepancy_mm'])
            self.assertEqual(row['layers']['axis'],'Y')
            self.assertEqual(set(row['checks']),{'U','F'})
            self.assertEqual(len(row['layers']['regions']),3)

    def test_opposite_view_and_axis(self):
        from projection_layers import find
        from view_envelope import prepare
        pair=problem()['given']
        side=pair['F']
        # Rotate from the front to the right. x becomes y, y becomes -x.
        plan={name:[[(-y,x) for x,y in edge] for edge in group]
              for name,group in pair['U'].items()}
        results=list(find(prepare(dict(R=side,U=plan),.001)[0],.001))
        self.assertEqual(len(results),2)
        for row in results:
            self.assertEqual(row['layers']['axis'],'X')
            self.assertEqual(sorted(q['span'][1]for q in row['layers']['regions']),[-26,-13,2])

    def test_third_projection_disambiguates(self):
        from recover_views import solve
        from projection_layers import find
        from view_envelope import prepare
        job=problem()
        for r in solve(job)[0]['candidates'].values():
            left=r['views']['L']
            views=dict(job['given'],L={k:left[k] for k in ('visible','hidden')})
            results=list(find(prepare(views,.001)[0],.001))
            self.assertEqual([p['proof']['boundary'] for p in results],[r['proof']['boundary']])

    def test_no_hidden_guess(self):
        from projection_layers import find
        from view_envelope import prepare
        job=problem()['given']
        # Explicitly empty means the two recesses must stop together.
        job['U']['hidden']=[]
        equal=list(find(prepare(job,.001)[0],.001))
        self.assertEqual(len(equal),1)
        self.assertEqual(sorted(q['span'][0] for q in equal[0]['layers']['regions']),[-2,13,13])
        # Unspecified means these observations cannot support enumeration.
        del job['U']['hidden']
        self.assertFalse(list(find(prepare(job,.001)[0],.001)))
