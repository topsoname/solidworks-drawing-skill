"""Topologically opposite cuts can have the same envelope, width and depth."""
from copy import deepcopy
from itertools import product
from math import pi
from unittest import TestCase

from process_compare import compare
from .test_process_compare import plane, report


def work(form='block', width=30., depth=3., offset=0., across=24., radius=3.):
    # Prepared billet 60 x 44 x 12 in mm.
    a, b = offset-width/2, offset+width/2
    z = 12-depth
    land = form == 'land'
    faces = [plane([0, 0, -1], [-30, -22, 0, 30, 22, 0], 2640)]

    def top(x0, x1, height):
        faces.append(plane([0, 0, 1], [x0, -22, height, x1, 22, height], (x1-x0)*44))

    for sign in (-1, 1):
        x, y = sign*30, sign*22
        limit = z if land else 12
        area = 720
        if form in ('land', 'channel'):
            area -= depth*((60-width) if land else width)
        faces.append(plane([sign, 0, 0], [x, -22, 0, x, 22, limit], 44*limit))
        faces.append(plane([0, sign, 0], [-30, y, 0, 30, y, 12], area))
    if form == 'block':
        top(-30, 30, 12)
    elif form in ('land', 'channel'):
        top(-30, a, z if land else 12)
        top(a, b, 12 if land else z)
        top(b, 30, z if land else 12)
        for x, sign in ((a, -1), (b, 1)):
            faces.append(plane([sign if land else -sign, 0, 0], [x, -22, z, x, 22, 12], depth*44))
    else:
        c, d, r = -across/2, across/2, radius
        area = width*across-(4-pi)*r*r
        faces.append(plane([0, 0, 1], [a, c, z, b, d, z], area))
        faces.append(plane([0, 0, 1], [-30, -22, 12, 30, 22, 12], 2640-area))
        for x, sign in ((a, 1), (b, -1)):
            faces.append(plane([sign, 0, 0], [x, c+r, z, x, d-r, 12], depth*(across-2*r)))
        for y, sign in ((c, 1), (d, -1)):
            faces.append(plane([0, sign, 0], [a+r, y, z, b-r, y, 12], depth*(width-2*r)))
        for (x, u), (y, v) in product(((a, 1), (b, -1)), ((c, 1), (d, -1))):
            cx, cy = x+u*r, y+v*r
            rect = [min(x, cx), min(y, cy), z, max(x, cx), max(y, cy), 12]
            faces.append(dict(code=[4002, pi*r*depth/2, rect], rev=True,
                              props=[cx, cy, z, 0., 0., 1., r]))
    data = report(*faces)
    data['faces'] = data['faces'][2:]
    return data


def diff(first, second):
    return compare(first, second, same_frame=True)


class Panel(TestCase):
    def test_material_side_and_cut_direction(self):
        for kind in ('land', 'channel', 'pocket'):
            after = work(kind, offset=1.2)
            actual = diff(work(), after)
            self.assertEqual(actual['status'], 'review_only', actual.get('issues'))
            new = actual['panel']['after']
            self.assertEqual(new['form'], kind)
            self.assertEqual(new['normal'], '+Z')
            self.assertEqual(new['spans']['X'], [-13.8, 16.2])
            self.assertEqual(new['depth'], '3')
            self.assertEqual(new['web'], '9')
            self.assertEqual(actual['cylinders']['added'], [])
            self.assertFalse(actual['released'])
            self.assertEqual(diff(after, work())['status'], 'hold')
        self.assertEqual(diff(work('channel'), work('land'))['status'], 'hold')
        self.assertEqual(diff(work('land'), work('channel'))['status'], 'hold')

    def test_removed_stock_at_each_side_is_signed(self):
        for kind, width in [('land', 26), ('channel', 34), ('pocket', 34)]:
            first = work(kind)
            next_cut = work(kind, width, 3.5, 1)
            output = diff(first, next_cut)
            self.assertEqual(output['status'], 'review_only')
            actual = output['panel']['removed']
            self.assertEqual(actual['depth'], '0.5')
            self.assertEqual(actual['walls']['X'], ['3', '1'] if kind == 'land' else ['1', '3'])
            self.assertEqual(diff(next_cut, first)['status'], 'hold')
            self.assertEqual(diff(first, work(kind, width, 4, 2.01))['status'], 'hold')
            self.assertEqual(diff(first, work(kind, width, 2))['status'], 'hold')

    def test_corner_material_even_when_the_straight_walls_expand(self):
        start = work('pocket', radius=2)
        # A radius increase of 2 needs compensation along both axes or sufficient
        # retreat on a single axis. Corner gaps of 0.5 on both are insufficient.
        for w, h, expected in [(30, 24, 'hold'), (31, 25, 'hold'), (31.2, 25.2, 'review_only'),
                               (30, 28, 'review_only'), (34, 24, 'review_only')]:
            result = diff(start, work('pocket', width=w, across=h, radius=4))
            self.assertEqual(result['status'], expected, (w, h, result['issues']))
        self.assertEqual(diff(work('pocket'), start)['status'], 'review_only')

    def test_face_order_has_no_effect_but_a_bad_patch_cannot_be_ignored(self):
        for kind in ('land', 'channel', 'pocket'):
            target = work(kind)
            altered = deepcopy(target)
            altered['faces'].reverse()
            self.assertEqual(diff(work(), altered), diff(work(), target))
            for i in range(len(target['faces'])):
                bad = deepcopy(target)
                bad['faces'][i]['code'][1] *= .95
                self.assertEqual(diff(work(), bad)['status'], 'hold')
        altered = work('pocket')
        altered['faces'][-1]['rev'] = False
        self.assertEqual(diff(work(), altered)['status'], 'hold')
        for values in (dict(issues=['ambiguous']), dict(wizards=[{}]), dict(holes=[{}])):
            self.assertEqual(diff(work(), dict(work('land'), **values))['status'], 'hold')
