"""Readability and identity of the two projected rims and two true cone silhouettes."""
from copy import deepcopy
from unittest import TestCase

from process_projection import DIRECTIONS, vector
from process_taper_view import generator, on_paper
from process_turning_view import profile_view
from process_views import view_plan
from turret_scan import _projector
from .test_process_taper import route
from .test_process_taper_stage import plate, verify


def matrix(basis):
    x, y, z = map(vector, basis)
    axes = [v for triple in zip(x, y, z) for v in triple]
    return [*axes, .25, .35, 0, 2.5, 0, 0, 0]


def evidence(front='+Z', up='+Y', probe=False, reverse=False):
    proof = verify(route(probe, reverse))
    plan = view_plan([64, 48, 24], proof['view_from'], dict(front=front, up=up), proof['outgoing'])
    roles = plan['feature_views']
    face = roles['h']
    side = profile_view(proof, plan['basis'])
    mats = {k: matrix(basis) for k, basis in plan['basis'].items()}
    project = _projector(mats[face])
    found = {}
    ends = proof['taper_edges']
    for t in ends:
        point = project([v/1000 for v in t['center']])[:2]
        found[t['entry'], 'h'] = dict(faces=t['taper_faces'], xy_mm=point)
    profile = _projector(mats[side])
    model = plate(True)
    lines = {}
    across = int(plan['basis'][side][2][1] == 'X')
    for sign in (-1, 1):
        pts = []
        for t in ends[::-1]:
            pt = list(t['center'])
            pt[across] += sign*t['diameter']/2
            pts.append(pt)
        token, ordered = generator(ends, mats[side], model['faces'][-1], pts)
        lines[token] = [profile([v/1000 for v in pt])[:2] for pt in ordered]
    return proof, roles, side, mats, found, model['taper_rims'][::-1], lines


class TaperViews(TestCase):
    def test_every_orthogonal_setup_preserves_face_and_axial_section(self):
        choices = set()
        for front in DIRECTIONS:
            for up in DIRECTIONS:
                if front[1] == up[1]:
                    continue
                args = evidence(front, up)
                _, roles, side, mats, _, _, _ = args
                circles = roles['h']
                choices.add(circles)
                self.assertEqual(len(mats), 3 if circles == 'B' else 2)
                result = on_paper(*args)
                self.assertTrue(result[circles]['taper_opening']['shared_cone'])
                self.assertEqual(result[side]['taper_profile']['paper_mm'], 60)
                self.assertEqual(result[side]['taper_gauge']['contact_stations'],
                                 [['16.032']*2, ['2.208']*2])
        self.assertEqual(choices, set(DIRECTIONS.values()))

    def test_near_path_at_the_small_end_reverses_station_order(self):
        args = evidence(probe=True, reverse=True)
        measured = on_paper(*args)[args[2]]['taper_gauge']
        self.assertEqual(measured['reference_rim'], 'small_end')
        self.assertEqual(measured['origin'], [3, -4, 0])
        self.assertEqual(measured['center_stations'], [['6']*2, ['18']*2])
        self.assertEqual(measured['contact_stations'], [['5.664']*2, ['17.664']*2])

    def test_no_silent_substitution_at_an_end(self):
        initial = evidence()
        for change in [
            lambda a: a[4].pop(('+Z', 'h')),
            lambda a: a[4][('-Z', 'h')].update(faces='other'),
            lambda a: a[4][('-Z', 'h')]['xy_mm'].__setitem__(1, 0),
            lambda a: a[5][0].update(diameter=25.005),
            lambda a: a[5].reverse(),
            lambda a: a[6].pop(1),
            lambda a: a[6][-1].reverse(),
            lambda a: a[6][1][0].__setitem__(0, 0),
            lambda a: a[3][a[2]].__setitem__(12, 1),
            lambda a: a[0]['taper_gauge'].update(end='-Y'),
            lambda a: a[0]['taper_gauge']['inferred']['contact_depths_from_large'][0].__setitem__(0, '0')
        ]:
            args = deepcopy(initial)
            change(args)
            with self.assertRaises(ValueError):
                on_paper(*args)

    def test_coincident_projection_does_not_establish_silhouette_identity(self):
        proof, _, side, mats, _, _, _ = evidence()
        targets = proof['taper_edges']
        actual = [[3, -16.5, 24], [3, -9.5, 0]]
        cone = plate(True)['faces'][-1]
        self.assertEqual(generator(targets, mats[side], cone, actual), (-1, actual))
        for wrong in [[[4, -16.5, 24], [4, -9.5, 0]], [[3, -16.5, 24], [3, 1.5, 0]]]:
            with self.assertRaises(ValueError):
                generator(targets, mats[side], cone, wrong)
        with self.assertRaises(ValueError):
            generator(targets, mats[side], plate(True, True)['faces'][-1], actual)
