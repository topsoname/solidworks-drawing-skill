"""A contact centroid need not be on material, even in a single connected patch."""
from fractions import Fraction as Q
from unittest import TestCase

from process_body_pair import contact
from process_contact_regions import regions
from process_facets import shell
from process_material import _surface
from .test_process_material import solid
from .test_process_windows import frame, rectangle, OPENING


def bridge(poly):
    return solid(poly, floor=4, height=lambda x, y: 6)


def patch(a, b):
    entry, = contact([a, b])['patches']
    return entry


def xyz(xs):
    return tuple(map(Q, xs))


class ContactRegionTests(TestCase):
    def test_two_separate_pads_on_one_face_pair(self):
        plate = shell(frame(OPENING))
        bar = bridge(rectangle(1, 3, 8, 2))
        for pair in ((plate, bar), (bar, plate)):
            item = patch(*pair)
            self.assertEqual(item['area_mm2'], ['6', '6'])
            self.assertEqual(item['centroid_location'], 'outside')
            self.assertEqual(xyz(item['centroid_mm']), (Q(35, 6), 4, 4))
            left, right = item['regions']
            self.assertEqual(left['fraction'], '1/3')
            self.assertEqual(right['fraction'], '2/3')
            self.assertEqual(left['centroid_mm'], ['1.5', '4', '4'])
            self.assertEqual(right['centroid_mm'], ['8', '4', '4'])
            for r in (left, right):
                self.assertEqual(r['centroid_location'], 'inside')
                self.assertEqual(len(r['boundary_mm']), 4)

    def test_complete_frame_has_a_hole_but_no_dividing_seam(self):
        item = patch(shell(frame(OPENING)), bridge(rectangle(0, 0, 10, 8)))
        region, = item['regions']
        self.assertEqual(region['area_mm2'], ['60', '60'])
        self.assertEqual(len(region['boundary_mm']), 8)
        self.assertEqual(xyz(region['centroid_mm']), (Q(31, 6), 4, 4))
        self.assertEqual(region['centroid_location'], 'outside')
        self.assertEqual(region['centroid_mm'], item['centroid_mm'])

    def test_width_not_sampling_density_decides_connectivity(self):
        plate = shell(frame(OPENING))
        for delta in (Q(-1, 10**5), Q(0), Q(1, 10**5)):
            pad = bridge(rectangle(1, 3, 8, 3+delta))
            item = patch(plate, pad)
            self.assertEqual(len(item['regions']), 1 if delta > 0 else 2)
            expected = 9 + delta*(8 if delta > 0 else 3)
            self.assertEqual(xyz(item['area_mm2']), (expected, expected))

    def test_centroid_on_the_rim_does_not_count_as_interior(self):
        # The window removes three quarters of the height. The C shape's
        # centroid is at x=2, on the vertical inner edge.
        a = shell(frame(rectangle(2, 1, 6, 6)))
        b = bridge(rectangle(0, 0, 6, 8))
        row = patch(a, b)
        self.assertEqual(row['centroid_location'], 'boundary')
        self.assertEqual(xyz(row['centroid_mm']), (2, 4, 4))

    def test_oblique_contact_after_cyclic_rotation(self):
        for k in range(3):
            def shift(p):
                return p[k:]+p[:k]
            def move(p):
                x, y, z = p
                return shift((x, y, z+x+2*y))
            a = solid(rectangle(0, 0, 6, 6), transform=move)
            b = solid(rectangle(1, 2, 2, 3), floor=3, height=lambda x, y: 5, transform=move)
            item = patch(a, b)
            self.assertEqual(xyz(item['centroid_mm']), shift((2, Q(7, 2), 12)))
            self.assertEqual(item['centroid_location'], 'inside')
            lo, hi = xyz(item['area_mm2'])
            self.assertLess(lo**2, 216)
            self.assertGreater(hi**2, 216)
            self.assertEqual({xyz(p) for e in item['regions'][0]['boundary_mm'] for p in e},
                             {move((x, y, 3)) for x, y in rectangle(1, 2, 2, 3)})

    def test_three_pads_under_one_plate(self):
        src = frame(rectangle(1, 1, 2, 4), rectangle(6, 2, 3, 4))
        item = patch(shell(src), bridge(rectangle(0, 3, 10, 1)))
        self.assertEqual([r['area_mm2'][0] for r in item['regions']], ['1', '3', '1'])
        self.assertEqual([r['centroid_mm'][0] for r in item['regions']], ['0.5', '4.5', '9.5'])
        self.assertEqual(sum(Q(p['fraction']) for p in item['regions']), 1)
        self.assertEqual(item['centroid_location'], 'inside')

    def test_oblique_bar_edges_are_clipped_at_the_window_walls(self):
        plate = shell(frame(rectangle(3, 2, 4, 4)))
        bar = bridge([(1, 2), (9, 4), (9, 6), (1, 4)])
        item = patch(plate, bar)
        self.assertEqual(item['area_mm2'], ['8', '8'])
        self.assertEqual([r['centroid_mm'] for r in item['regions']],
                         [['2', '3.25', '4'], ['8', '4.75', '4']])
        left, right = item['regions']
        self.assertIn([['3', '2.5', '4'], ['3', '4.5', '4']], left['boundary_mm'])
        self.assertIn([['7', '3.5', '4'], ['7', '5.5', '4']], right['boundary_mm'])

    def test_a_false_overlap_or_plane_cannot_be_used_to_derive_contacts(self):
        top = _surface(solid(rectangle(1, 2, 2, 3))[2]['top'])
        other = _surface(solid(rectangle(1, 2, 2, 3))[2]['base'])
        with self.assertRaisesRegex(ValueError, '面积'):
            regions(top, top, Q(5))
        with self.assertRaisesRegex(ValueError, '平面'):
            regions(top, other, Q(6))
