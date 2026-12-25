"""Analytic slotted extrusions and their native-style projected references (mm)."""
from itertools import permutations, product
from math import dist, pi
from unittest import TestCase

from process_blank_check import compare_outline, sheet
from process_open_slots import openings

from process_compare import geometry_signature


def solid(count=2, h=7., c=1., radius=4., depth=16., transform=None, digest='a',
          short=0., holes=()):
    """Permute or reverse the model axes independently of the drawing."""
    scale = float(h)
    w, size = 24.*count+12., 38.
    points = [18.+24.*i for i in range(count)]
    area = w*size-count*(2*radius*depth+pi*radius**2/2)-(2+count)*c**2
    area -= (points[0]-radius)*short + sum(pi*d*d/4 for _, _, d in holes)
    bounds, faces, loops, circles = [], [], {}, []
    r = radius
    apply = transform or (lambda pt: list(pt))

    def edge(a, b, arc=None):
        if dist(a, b) < 1.e-9:
            return
        p = [apply([*q, z]) for z in (0., h) for q in (a, b)]
        if arc is not None:
            p.append(apply([arc, depth+r, 0.]))
        span = [fn(row) for fn in (min, max) for row in zip(*p)]
        if arc is None:
            length = dist(a, b)
            dx, dy = b[0]-a[0], b[1]-a[1]
            f = dict(code=[4001, length*h, span], props=apply([dy/length, -dx/length, 0.]), rev=False)
        else:
            length = pi*r
            f = dict(code=[4002, length*h, span],
                     props=[*apply([arc, depth, 0.]), *apply([0., 0., 1000.]), r], rev=True)
        f['j'] = len(faces)
        faces.append(f)
        bounds.append((f, length, a, b, arc))

    start = (c, short)
    for x in points:
        y = start[1]
        edge(start, (x-r-c, y))
        edge((x-r-c, y), (x-r, y+c))
        edge((x-r, y+c), (x-r, depth))
        edge((x-r, depth), (x+r, depth), x)
        edge((x+r, depth), (x+r, c))
        edge((x+r, c), (x+r+c, 0.))
        start = (x+r+c, 0.)
    closing = (start, (w-c, 0.), (w, c), (w, size-c), (w-c, size), (c, size), (0., size-c), (0., short+c), (c, short))
    for a, b in zip(closing, closing[1:]):
        edge(a, b)
    for x, y, diameter in holes:
        radius = diameter/2
        span = [apply([x-radius, y-radius, 0.]), apply([x+radius, y+radius, h])]
        box = [fn(points) for fn in (min, max) for points in zip(*span)]
        wall = dict(j=len(faces), code=[4002, pi*diameter*h, box],
                    props=[*apply([x, y, 0.]), *apply([0., 0., 1000.]), radius], rev=True)
        faces.append(wall)
        circles.append((x, y, radius, wall))
    for z in (0., h):
        n = apply([0., 0., 1. if z else -1.])
        c0 = [apply(p) for p in ((0., 0., z), (w, size, z))]
        span = [fn(row) for fn in (min, max) for row in zip(*c0)]
        cap = dict(j=len(faces), code=[4001, area, span], props=n, rev=False)
        faces.append(cap)
        rows = []
        for f, length, a, b, x in bounds:
            pair = [apply([*p, z]) for p in (a, b)]
            e = dict(length=length, ends=pair if z else pair[::-1], outer=True,
                     faces=geometry_signature([cap, f]))
            if x is not None:
                e['mid'] = apply([x, depth+r, z])
            rows.append(e)
        for x, y, radius, wall in circles:
            seam = apply([x+radius, y, z])
            rows.append(dict(length=2*pi*radius, ends=[seam, seam], mid=apply([x-radius, y, z]),
                             outer=False, faces=geometry_signature([cap, wall])))
        name = next(('+' if v > 0 else '-')+'XYZ'[i] for i, v in enumerate(n) if v)
        loops[name] = list(reversed(rows)) if z else rows
    return dict(model_digest=digest*64, solid_count=1, config='base', strip_contours=loops,
                volume_mm3=area*scale, faces=faces)


def match():
    return dict(transform=[1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, -.001], stage_digest='a'*64,
                finished_digest='b'*64, stage_config='base', finished_config='base',
                thickness_mm=7., finished_mm=5.5)


class OpenSlots(TestCase):
    def test_different_size_and_gauge_are_separate(self):
        a = solid()
        b = solid(h=5., digest='b')
        base, report = compare_outline(a, b, match(), '+Z')
        self.assertEqual((report['to_model_mm'], report['excess_total_mm']), ([1., 1.], 1.5))
        self.assertEqual(report['matched_edges'], 20)
        rows = openings(base)
        self.assertEqual([s['center'] for s in rows['slots']], [[18., 16., 7.], [42., 16., 7.]])
        self.assertEqual([s['runs'] for s in rows['slots']], [[15., 15.], [15., 15.]])
        self.assertEqual((rows['mouth_count'], rows['corner_count']), (4, 4))

    def test_signed_axes_reordering_and_both_skins(self):
        for perm in permutations(range(3)):
            for signs in product((1, -1), repeat=3):
                def rotate(p):
                    return [s*p[j] for j, s in zip(perm, signs)]
                h = solid(count=3, h=3., radius=5., depth=21., c=1.5, transform=rotate)
                h['faces'].reverse()
                axis = perm.index(2)
                for sign in '+-':
                    t = sheet(h, sign+'XYZ'[axis])
                    obs = openings(t)
                    depth = perm.index(1)
                    self.assertEqual(obs['depth'], depth)
                    self.assertEqual(obs['across'], perm.index(0))
                    self.assertEqual(sorted(obs['chamfers'].values()), [1.5]*10)
                    for row in obs['slots']:
                        self.assertEqual(row['width'], 10.)
                        self.assertEqual(row['center_to_mouth'], 21.)
                        self.assertEqual(row['opening'], ('-' if signs[depth] == 1 else '+')+'XYZ'[depth])

    def test_same_perimeter_and_area_do_not_establish_registration(self):
        a = solid()
        b = solid(h=5., digest='b')
        for value in (.00001, .01, -.02):
            reg = match()
            reg['transform'][9] = value
            with self.assertRaises(ValueError):
                compare_outline(a, b, reg, '+Z')
        for fault in (dict(finished_mm=7.1), dict(thickness_mm=6.), dict(stage_config='moved'),
                      dict(finished_digest='c'*64), dict(transform=[1,0,0,0,1,0,0,0,-1,0,0,0])):
            with self.assertRaises(ValueError):
                compare_outline(a, b, {**match(), **fault}, '+Z')

    def test_mouth_and_corner_changes_detected_without_count_comparison(self):
        a = solid()
        for b in (solid(h=5., c=2., digest='b'), solid(h=5., radius=3., digest='b'),
                  solid(h=5., depth=18., digest='b'), solid(h=5., c=0., digest='b')):
            with self.assertRaises(ValueError):
                compare_outline(a, b, match(), '+Z')
        clean = openings(sheet(solid(count=1, c=0), '-Z'))
        self.assertEqual(clean['chamfers'], {})
        self.assertEqual(clean['slots'][0]['runs'], [16., 16.])

    def test_missing_midpoint_corrupt_volume_and_disagreeing_edges(self):
        for i in range(6):
            h = solid()
            a = h['strip_contours']['-Z']
            middle = next(row for row in a if 'mid' in row)
            if i == 0:
                del middle['mid']
            elif i == 1:
                middle['mid'][1] -= 8.
            elif i == 2:
                h['volume_mm3'] += 1
            elif i == 3:
                a.pop()
            elif i == 4:
                h['solid_count'] = 2
            else:
                a[0]['faces'] = a[1]['faces']
            with self.assertRaises(ValueError):
                sheet(h, '+Z')
