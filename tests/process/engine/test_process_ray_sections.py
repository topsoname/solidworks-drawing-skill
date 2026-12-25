"""Material gaps, multiple occluders and area foreshortening."""
from fractions import Fraction as Q
from itertools import permutations, product
from unittest import TestCase

from process_projection import frames
from process_ray_sections import RayMap
from process_visibility import project
from .test_process_material import box, solid, surfaces
from .test_process_face_projection import check_face
from .test_process_visibility import SETUP, example


def comb(middle=3, far=4, **kwargs):
    return solid([(0, 0), (7, 0), (7, 3), (6, 3), (6, 1), (4, 1),
                  (4, middle), (3, middle), (3, 1), (1, 1), (1, far), (0, far)], **kwargs)


class RaySectionTests(TestCase):
    def test_a_second_equal_shadow_adds_no_hidden_area(self):
        face = check_face(comb(), 'side9')
        right = face['facing']['R']
        self.assertEqual(right['blocked_by'], {'side1': '2/3', 'side5': '2/3'})
        self.assertEqual(right['frontmost_by'], {'side1': '2/3'})
        self.assertEqual(right['visible_fraction'], '1/3')
        self.assertEqual(right['visible_area_mm2'], '3')
        self.assertEqual(face['normal_view']['visible_area_mm2'], ['3', '3'])
        self.assertEqual(face['largest_clear_views'], [])

    def test_nested_shadows_are_credited_to_the_nearest_face_per_region(self):
        right = check_face(comb(4, 5), 'side9')['facing']['R']
        self.assertEqual(right['blocked_by'], {'side1': '0.5', 'side5': '0.75'})
        self.assertEqual(right['frontmost_by'], {'side1': '0.5', 'side5': '0.25'})
        self.assertEqual(right['visible_fraction'], '0.25')

    def test_auxiliary_view_of_an_oblique_recess_is_metric(self):
        def rotate(p):
            x, y, z = p
            u, v = Q(3*x-4*y, 5), Q(4*x+3*y, 5)
            return (3*u+4*z)/5, v, (3*z-4*u)/5
        item = check_face(comb(4, 5, transform=rotate), 'side9')
        self.assertEqual(item['kind'], 'oblique')
        normal = item['normal_view']
        self.assertEqual(normal['area_mm2'], ['12', '12'])
        self.assertEqual(normal['visible_area_mm2'], ['3', '3'])
        self.assertEqual(normal['frontmost_by'], {'side1': '0.5', 'side5': '0.25'})

    def test_equal_projections_need_not_be_true_size(self):
        face = check_face(box(height=lambda x, y: 10-x+y), 'top')
        self.assertEqual(face['normal_ratio'], ['1', '-1', '1'])
        self.assertEqual(set(face['largest_clear_views']), {'F', 'R', 'U'})
        for row in face['facing'].values():
            self.assertEqual(row['visible_area_mm2'], '12')
        normal = face['normal_view']
        lo, hi = map(Q, normal['area_mm2'])
        self.assertLess(lo**2, 432)
        self.assertGreater(hi**2, 432)
        self.assertEqual(normal['visible_area_mm2'], normal['area_mm2'])

    def test_three_runs_of_material_and_two_air_gaps(self):
        rays = RayMap(surfaces(comb()))
        rows = rays.principal(frames(SETUP))
        self.assertEqual(rows[1], dict(views=['R', 'L'], footprint_mm2='12',
                         layers=[dict(intervals=1, area_mm2='6'), dict(intervals=3, area_mm2='6')],
                         material_mm3='42', between_mm3='24'))
        self.assertEqual({r['material_mm3'] for r in rows}, {'42'})
        self.assertEqual(rows[2]['between_mm3'], '0')

    def test_narrow_strip_survives_translation_and_nonuniform_thickness(self):
        tiny = Q(1, 10**8)
        item = comb(3, 3+tiny, height=lambda x, y: 4+y,
                    transform=lambda p: (p[0]+10**6, p[1]-350, p[2]+700))
        right = check_face(item, 'side9')['facing']['R']
        self.assertEqual(Q(right['visible_area_mm2']), tiny*(7+tiny/2))
        self.assertFalse(right['unobstructed'])

    def test_opposite_views_integrate_to_one_volume_in_every_orientation(self):
        report = example(True)
        for a, b in permutations('XYZ', 2):
            for i, j in product('+-', repeat=2):
                data = project(report, dict(front=i+a, up=j+b))
                expected = data['material']['solids'][0]['volume_mm3']
                faces = data['face_projection']
                for row in faces['thickness']:
                    self.assertEqual(row['material_mm3'], expected)
                    for view in row['views']:
                        area = sum(Q(f['facing'][view]['visible_area_mm2'])
                                   for f in faces['faces'].values() if view in f['facing'])
                        self.assertEqual(area, Q(row['footprint_mm2']))

    def test_bad_shell_or_reversed_face_cannot_have_valid_intervals(self):
        shape = box()
        shape[2]['top'].reverse()
        with self.assertRaisesRegex(ValueError, '次序'):
            RayMap(surfaces(shape)).principal(frames())
        del shape[2]['top']
        with self.assertRaisesRegex(ValueError, '次序'):
            RayMap(surfaces(shape)).principal(frames())
