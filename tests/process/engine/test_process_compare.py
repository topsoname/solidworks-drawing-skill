"""Compare synthetic scan geometry without relying on face order or feature labels."""
from copy import deepcopy
from hashlib import sha256
from math import asin, pi, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from process_compare import compare
from process_views import binding, view_plan, _orientation


def plane(normal, box, area):
    return dict(code=[4001, area, box], props=normal)


def bore(r=8., x=0., start=0., end=10., clipped=0.):
    return dict(code=[4002, 2*pi*r*(end-start)-clipped, [x-r, -r, start, x+r, r, end]],
                props=[x, 0., start, 0., 0., -1000., r], rev=True)


def keyway(r=8., w=4., base=11.):
    chord = sqrt(r*r-(w/2)**2)
    wall = bore(r, clipped=2*asin(w/(2*r))*r*10)
    wall['code'][2][4] = chord
    floor = plane([0, -1, 0], [-w/2, base, 0, w/2, base, 10], w*10)
    sides = [plane([normal, 0, 0], [x, chord, 0, x, base, 10], 10*(base-chord))
             for x, normal in ((-w/2, 1), (w/2, -1))]
    return [wall, floor, *sides]


def report(*extra):
    flat = [plane([0, 0, 1], [-32, -24, h, 32, 24, h], 2400) for h in (0, 10)]
    faces = [*flat, *deepcopy(extra)]
    return dict(action='inspect', config='A', model_digest=sha256(repr(faces).encode()).hexdigest(),
                faces=faces, holes=[], issues=[])


def diff(a, b):
    return compare(a, b, same_frame=True)


class CompareTests(TestCase):
    def test_no_unverified_coordinate_registration(self):
        with self.assertRaises(ValueError):
            compare(report(), report(), same_frame=False)
        with self.assertRaises(ValueError):
            diff(dict(report(), action='audit'), report())

    def test_no_feature_records_does_not_mean_no_bore(self):
        result = diff(report(), report(bore()))
        self.assertEqual(result['after']['inner_cylindrical_faces'], 1)
        self.assertEqual(result['after']['hole_records'], 0)
        self.assertEqual(len(result['cylinders']['added']), 1)
        self.assertNotIn('method', result['cylinders']['added'][0])
        self.assertFalse(result['released'])

    def test_no_enumeration_or_feature_order(self):
        a, b = bore(4., x=-12.), bore(4., x=12.)
        c = bore(4.25, x=-12.)
        r = diff(report(a, b), report(b, c))
        change, = r['cylinders']['changed']
        self.assertEqual(change['nominal_radial_change'], .25)
        self.assertEqual(change['after']['center'], [-12., 0.])

    def test_shoulder_and_split_faces_are_not_nearest_matched(self):
        split = report(bore(8., end=5.), bore(10., start=5.))
        result = diff(report(bore()), split)
        self.assertEqual(result['status'], 'hold')
        self.assertFalse(result['cylinders']['changed'])

    def test_rejects_reverse_removal_and_shifted_workpiece(self):
        self.assertEqual(diff(report(bore()), report(bore(7.)))['status'], 'hold')
        self.assertEqual(diff(report(bore()), report(bore(x=1.)))['status'], 'hold')
        self.assertEqual(diff(report(bore()), report(bore(end=6.)))['status'], 'hold')
        outer = dict(bore(), rev=False)
        after = dict(bore(7.), rev=False)
        change, = diff(report(outer), report(after))['cylinders']['changed']
        self.assertEqual(change['nominal_radial_change'], 1.)

    def test_keyseat_keeps_axis_to_floor_but_changes_opposite_span(self):
        r = diff(report(*keyway()), report(*keyway(8.2)))
        self.assertEqual(r['status'], 'review_only')
        change, = r['cylinders']['changed']
        before, after = [change[side]['keyseat_candidate'] for side in ('before', 'after')]
        self.assertEqual(before, dict(direction='+Y', width=4., axis_to_floor=11., across_bore=19.))
        self.assertEqual(after['across_bore'], 19.2)
        self.assertEqual(change['nominal_radial_change'], .2)
        self.assertFalse(change['after']['complete'])

    def test_incomplete_arc_alone_never_proves_a_keyseat(self):
        for faces in (keyway()[:-1], keyway()[0:1], keyway()+[keyway()[1]], [bore(clipped=3.)]):
            with self.subTest(faces=faces):
                r = diff(report(bore()), report(*faces))
                self.assertEqual(r['status'], 'hold')
                self.assertNotIn('keyseat_candidate', r['cylinders']['changed'][0]['after'])

    def test_unsupported_geometry_and_source_disputes(self):
        curved = dict(code=[4003, 10., [-2, -3, 0, 2, 3, 10]])
        for after in (report(curved), report(plane([.7, .7, 0], [1, 1, 0, 5, 5, 10], 55)),
                      dict(report(), issues=['incomplete'])):
            self.assertEqual(diff(report(), after)['status'], 'hold')

    def test_refuse_bad_geometry(self):
        for f in (dict(bore(), props=[]), dict(bore(), rev=None), bore(r=0),
                  dict(bore(), code=[4002, 1., [2, 2, 2, 1, 1, 1]])):
            with self.assertRaises(ValueError):
                diff(report(), report(f))

    def test_binding_refuses_a_different_stage_file(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'work.SLDPRT'
            p.write_bytes(b'middle')
            scan = dict(report(), model_digest=sha256(p.read_bytes()).hexdigest())
            self.assertEqual(binding('OP20', scan, p)['config'], 'A')
            for name in ('../stage', 'x:y', ' ', 'a'*40):
                with self.assertRaises(ValueError):
                    binding(name, scan, p)
            p.write_bytes(b'later')
            with self.assertRaises(ValueError):
                binding('OP20', scan, p)

    def test_rear_left_and_bottom_entries_receive_facing_projections(self):
        plan = view_plan([145, 62, 34], dict(p='-Z', q='-X', r='-Y'))
        c = plan['centers']
        self.assertEqual(set(c), set('FRUBLD'))
        self.assertEqual([k for k in sorted('BRFL', key=lambda k:c[k][0])], list('BRFL'))
        self.assertEqual([k for k in sorted('UFD', key=lambda k:c[k][1])], list('UFD'))
        self.assertEqual({c[k][1] for k in 'BRFL'}, {c['F'][1]})
        self.assertEqual({c[k][0] for k in 'UFD'}, {c['F'][0]})
        self.assertEqual(set(view_plan([50, 50, 10], {'p':'-Z'})['centers']), set('FRUB'))
        with self.assertRaises(ValueError):
            view_plan([50, 50, 10], {'p': 'oblique'})

    def test_model_to_view_direction_is_checked_after_reopening(self):
        xf = [1, 0, 0, 0, 1, 0, 0, 0, 1, .7, .4, .2, 2.5, 0, 0, 0]
        _orientation('F', xf)
        for key in ('B', 'R', 'U'):
            with self.assertRaises(ValueError):
                _orientation(key, xf)
        xf[8] = xf[0] = -1
        _orientation('B', xf)

    def test_first_angle_alignment_and_frame(self):
        for span in ([90, 80, 20], [2, 120, 65], [1100, 900, 850]):
            p = view_plan(span)
            f, r, u = [p['centers'][k] for k in 'FRU']
            self.assertEqual(f[0], u[0])
            self.assertEqual(f[1], r[1])
            self.assertLess(r[0], f[0])
            self.assertLess(u[1], f[1])
        with self.assertRaises(ValueError):
            view_plan([0, 1, 2])
