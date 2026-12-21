"""Verify real end rings, planar material and the signed direction of a tapered hole."""
from copy import deepcopy
from hashlib import sha256
from math import atan, pi
from unittest import TestCase

from process_compare import compare, geometry_signature
from process_edges import matches
from process_sequence import sequence
from process_stage import stage
from process_turning_view import profile_view
from process_views import view_plan
from .test_process_compare import plane
from .test_process_taper import route


def plate(taper=False, reverse=False):
    radii = [5.5, 12.5] if taper else [5., 5.]
    if reverse:
        radii.reverse()
    faces = []
    for i, (low, high) in enumerate([(-32, 32), (-24, 24), (0, 24)]):
        for side, station in enumerate((low, high)):
            normal, box = [0, 0, 0], [-32, -24, 0, 32, 24, 24]
            normal[i] = 2*side-1
            box[i] = box[i+3] = station
            area = [48*24, 64*24, 64*48-pi*radii[side]**2][i]
            faces.append(plane(normal, box, area))
    if taper:
        dims = [4003, 18*pi*25, [-9.5, -16.5, 0, 15.5, 8.5, 24]]
        props = [3, -4, 24, 0, 0, 1000 if reverse else -1000, radii[1], atan(7/24)*1000]
    else:
        dims = [4002, 240*pi, [-2, -9, 0, 8, 1, 24]]
        props = [3, -4, 0, 0, 0, 1000, 5]
    faces.append(dict(code=dims, props=props, rev=True))
    report = dict(action='inspect', config='A', model_digest=sha256(repr(faces).encode()).hexdigest(),
                  faces=faces, holes=[], issues=[], wizards=[])
    if taper:
        report['taper_rims'] = [dict(faces=geometry_signature([faces[4+j], faces[-1]]),
                                     center=[3, -4, j*24], normal=[0, 0, 1],
                                     diameter=2*radii[j], sweep=360) for j in range(2)]
    return report


def verify(data=None, after=None, same_frame=True, before=None):
    return stage(data or route(), 'T', before or plate(), after or plate(True), same_frame=same_frame)


class TaperModel(TestCase):
    def test_complete_faces_and_true_rims_survive_reordering(self):
        result = verify()
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(result['view_from'], {'h': '+Z'})
        self.assertEqual(result['geometry']['actual'][0]['radial_stock'], ['0.5', '7.5'])
        self.assertEqual(result['outgoing']['h']['length'], '24')
        self.assertEqual(result['edge_plan'], result['taper_edges'])
        self.assertEqual(result['taper_gauge']['datum'], 'L')
        row = sequence(route(True, True), [plate(), plate(True)], same_frame=True)
        self.assertEqual(row['status'], 'review_only')
        self.assertFalse(row['released'])
        data = plate(True)
        data['faces'].reverse()
        data['taper_rims'].reverse()
        self.assertEqual(verify(after=data), result)
        self.assertEqual(compare(plate(), data, same_frame=True)['after']['unsupported_faces'], 1)

    def test_both_directions_supported_only_when_declared(self):
        data = route()
        data['planes'].update(L='-Z', S='+Z')
        self.assertEqual(verify(data)['status'], 'hold')
        result = verify(data, plate(True, True))
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(result['view_from'], {'h': '-Z'})
        self.assertEqual(verify(same_frame=False)['status'], 'hold')
        start = plate()
        start['faces'][1]['code'][1] += 2
        self.assertEqual(verify(before=start)['status'], 'hold')

    def test_cone_alone_or_unrelated_circular_edges_are_insufficient(self):
        for change in [
            lambda d, f, r: d.pop('taper_rims'),
            lambda d, f, r: d.update(holes=[{}]),
            lambda d, f, r: d.update(issues=['error']),
            lambda d, f, r: d.update(wizards=[{}]),
            lambda d, f, r: d.update(model_digest=plate()['model_digest']),
            lambda d, f, r: f.pop(0),
            lambda d, f, r: f.append(plate()['faces'][-1]),
            lambda d, f, r: f[-1].update(rev=False),
            lambda d, f, r: f[-1]['props'].__setitem__(7, 2*f[-1]['props'][7]),
            lambda d, f, r: f[-1]['props'].__setitem__(5, 1000),
            lambda d, f, r: f[-1]['code'].__setitem__(1, 800),
            lambda d, f, r: f[0]['props'].__setitem__(0, 1),
            lambda d, f, r: r.pop(),
            lambda d, f, r: r[1].update(faces=r[0]['faces']),
            lambda d, f, r: r[1].update(center=[3, -4, 23.99999]),
            lambda d, f, r: r[1].update(center=[3.00001, -4, 24]),
            lambda d, f, r: r[1].update(diameter=25.010000001),
            lambda d, f, r: r[0].update(sweep=180),
            lambda d, f, r: r[0].update(normal=[0, 1, 0]),
        ]:
            after = plate(True)
            change(after, after['faces'], after['taper_rims'])
            proof = verify(after=after)
            self.assertEqual(proof['status'], 'hold', after)
            self.assertFalse(proof['released'])

    def test_directed_edges_and_axial_view(self):
        model = plate(True)
        proof = verify(after=model)
        large, small = proof['taper_edges']
        top, bottom, cone = [model['faces'][i] for i in (5, 4, 6)]
        shape = [0, 'c', 0, 0, 25, 360, 0, 0, 0, [3, -4, 24]]
        self.assertTrue(matches(large, shape, [cone, top]))
        self.assertFalse(matches(large, shape, [cone, bottom]))
        self.assertFalse(matches(large, shape, [top, plate()['faces'][-1]]))
        self.assertFalse(matches(small, shape, [cone, top]))
        for front, up in [('+Z', '+X'), ('+X', '-Y'), ('-Z', '-Y'), ('+Y', '+X')]:
            plan = view_plan([64, 48, 24], proof['view_from'], dict(front=front, up=up), proof['outgoing'])
            role = profile_view(proof, plan['basis'])
            self.assertNotEqual(plan['basis'][role][2][1], 'Z')
            self.assertNotEqual(role, plan['feature_views']['h'])
