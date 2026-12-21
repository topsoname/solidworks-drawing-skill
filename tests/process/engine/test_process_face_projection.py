"""A head-on view and a fully exposed face are independent properties."""
from fractions import Fraction as Q
from itertools import combinations
from unittest import TestCase

from process_face_projection import _face
from process_projection import frames
from process_visibility import project
from .test_process_material import box, solid, surfaces
from .test_process_visibility import SETUP, example


def check_face(shape, name):
    items = surfaces(shape)
    return _face(name, items, frames(SETUP), items[name][0][0])


class FaceProjectionTests(TestCase):
    def test_oblique_has_no_principal_edge_view_and_no_full_size_projection(self):
        face = check_face(box(height=lambda x, y: 2+x+2*y), 'top')
        self.assertEqual(face['kind'], 'oblique')
        self.assertEqual(face['edge_on'], [])
        self.assertEqual(set(face['facing']), {'L', 'F', 'U'})
        self.assertEqual(face['largest_clear_views'], ['F'])
        self.assertIsNone(face['normal_view']['role'])
        self.assertEqual(face['normal_view']['eye_ratio'], ['-0.5', '-1', '0.5'])
        self.assertTrue(face['normal_view']['unobstructed'])

    def test_normal_view_preserves_all_distances_and_has_a_right_handed_basis(self):
        for roof in (lambda x, y: 2+x+2*y, lambda x, y: 14-2*y, lambda x, y: 4):
            shape = box(height=roof)
            for name in shape[2]:
                view = check_face(shape, name)['normal_view']
                r, u, n = [tuple(map(Q, view[axis+'_ratio'])) for axis in ('right', 'up', 'eye')]
                self.assertGreater(sum(n[i]*(r[j]*u[k]-r[k]*u[j])
                                       for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1))), 0)
                for a, b in combinations(view['face_outline'], 2):
                    expected = sum((Q(x)-Q(y))**2 for x, y in zip(a['model_mm'], b['model_mm']))
                    lo = hi = 0
                    for axis in ('x_mm', 'y_mm'):
                        p, q = map(Q, a[axis])
                        x, y = map(Q, b[axis])
                        lo += max(p-y, x-q, 0)**2
                        hi += max((p-y)**2, (x-q)**2)
                    self.assertLessEqual(lo, expected)
                    self.assertLessEqual(expected, hi)

    def test_inclined_cannot_use_an_edge_on_direction_as_a_true_view(self):
        item = check_face(box(height=lambda x, y: 2+x), 'top')
        self.assertEqual(item['edge_on'], ['F', 'B'])
        self.assertEqual(item['largest_clear_views'], ['U', 'L'])
        self.assertEqual(item['facing']['U']['projected_area_mm2'], '12')
        self.assertEqual(item['kind'], 'inclined')

    def test_recess_hides_only_part_of_a_principal_wall(self):
        # The right lip rises to y=3. The facing left wall of the slot spans y=1..5.
        footprint = [(0, 0), (5, 0), (5, 3), (4, 3), (4, 1), (1, 1), (1, 5), (0, 5)]
        item = check_face(solid(footprint), 'side5')
        self.assertEqual(item['kind'], 'principal')
        self.assertEqual(item['normal_view']['role'], 'R')
        self.assertEqual(item['facing']['R']['blocked_by'], {'side1': '0.5'})
        self.assertEqual(item['largest_clear_views'], [])

    def test_two_overlapping_shadows_must_not_be_summed(self):
        footprint = [(0, 0), (7, 0), (7, 3), (6, 3), (6, 1), (4, 1),
                     (4, 3), (3, 3), (3, 1), (1, 1), (1, 4), (0, 4)]
        item = check_face(solid(footprint), 'side9')
        self.assertEqual(item['normal_view']['blocked_by'], {'side1': '2/3', 'side5': '2/3'})
        self.assertFalse(item['normal_view']['unobstructed'])

    def test_last_model_only_and_auxiliary_obstruction_despite_clear_top_view(self):
        report = project(example(), SETUP, example(True), same_frame=True)
        faces = report['face_projection']
        self.assertEqual(faces['counts'], {'principal': 7, 'inclined': 2, 'oblique': 0})
        self.assertEqual(set(faces['faces']), set(report['material']['after_faces']))
        selected, = [f for f in faces['faces'].values() if f['normal_ratio'] == ['11/12', '0', '1']]
        self.assertTrue(selected['facing']['U']['unobstructed'])
        self.assertFalse(selected['normal_view']['unobstructed'])
        self.assertEqual(selected['largest_clear_views'], ['U'])
        self.assertEqual(list(selected['facing']['R']['blocked_by'].values()), ['1'])

    def test_unresolved_axis_relation_is_not_rounded_into_a_class(self):
        pieces = surfaces(box(height=lambda x, y: 1+Q(x, 10**8)))
        with self.assertRaisesRegex(ValueError, '法向'):
            _face('top', pieces, frames(SETUP), (0, 0, 1))
