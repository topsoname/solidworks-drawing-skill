"""Two views may permit both faceted and rotational cuts."""
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory


def task(stations=((-12,19),(0,7),(19,7),(34,12))):
    def draw(a,b,edge,normal):
        first,last=stations[0][0],stations[-1][0]
        box=[(first,a),(first,b),(last,b),(last,a)]
        path=[(x,edge+normal*height)for x,height in stations]
        strokes=list(zip(box,box[1:]+box[:1]))+list(zip(path,path[1:]))
        return dict(visible=strokes+[(p,(p[0],edge))for p in path[1:-1]],hidden=[])
    return dict(given=dict(U=draw(11,49,11,1),F=draw(7,58,58,-1)),output=['L'],method='first')


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Corners(unittest.TestCase):
    def test_reproject_both_profiles(self):
        from recover_views import solve
        with TemporaryDirectory() as root:
            folder=Path(root)/'proposals'
            report,ink=solve(task(),variants=folder)
            self.assertIsNone(ink)
            self.assertEqual(report['state'],'ambiguous')
            self.assertFalse(report['complete'])
            self.assertEqual(len(list(folder.glob('*.svg'))),6)
            self.assertEqual(len(report['examples']),3)
            choices={r['corner']['type']:r for r in report['candidates'].values()}
            self.assertEqual(set(choices),{'bevel','stepped','round'})
            for row in choices.values():
                self.assertEqual(row['discrepancy_mm'],0)
                self.assertEqual(set(row['checks']),{'F','U'})
            curves=choices['round']['views']['L']['curves']
            self.assertEqual(sorted(round(c['radius']) for c in curves),[7,12,19])
            self.assertTrue(report['inspect'])
            with self.assertRaises(FileExistsError):solve(task(),variants=folder)

    def test_two_sloped_sides_without_a_land(self):
        from recover_views import solve
        result,pic=solve(task(((2,8),(19,3),(41,11))),orthographic=True)
        self.assertIsNone(pic)
        self.assertEqual(result['scope'],'corner_profiles')
        self.assertEqual(len(result['candidates']),2)

    def test_unmatched_lip_and_extra_line(self):
        from view_envelope import prepare
        from corner_profiles import alternatives
        for key in ('hidden','visible'):
            job=task()
            job['given']['U'][key].append(((4,24),(9,24)))
            rows,box=prepare(job['given'],.001)
            self.assertFalse(alternatives(rows,box,.001))

    def test_changed_plane_pair(self):
        from recover_views import solve
        job=task()
        # Observe a mirrored profile from the rear with the plan still above the part.
        job['given']={'U':job['given']['U'],'B':job['given']['F']}
        for r in job['given'].values():
            r['visible']=[[(-x,y) for x,y in ab] for ab in r['visible']]
        job['given']['U']['visible']=[[(x,60-y) for x,y in ab]
                                     for ab in job['given']['U']['visible']]
        job['given']['B']['visible']=[[(-x,y) for x,y in ab]
                                     for ab in job['given']['B']['visible']]
        out,_=solve(job)
        self.assertEqual(out['scope'],'corner_profiles')
        self.assertEqual(len(out['candidates']),3)
