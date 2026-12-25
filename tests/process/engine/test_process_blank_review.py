"""Independent drawing data for the analytic extrusions in test_process_open_slots."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_blank_review import blank_review
from process_compare import geometry_signature
from test_process_open_slots import solid, match
from test_process_printed_size import length, label


def sample(scale=1., separate=False):
    blank = solid()
    source = solid(h=5., digest='b')
    m = [1.,0.,0.,0.,1.,0.,0.,0.,1.,.04,.03,0.,scale]
    end = [0.,0.,-1.,0.,1.,0.,1.,0.,0.,.18,.03,0.,scale]
    views = dict(front=dict(type=7, parent='', config='base', transform=m),
                 side=dict(type=4, parent='front', config='base', transform=end))
    layout = {key:dict(name=key, alignment=i, scale=scale, matrix=v['transform'][:],
                       type=v['type'], parent=v['parent'],
                       position=[40.+30.*scale if i == 1 else 180.+3.5*scale, 30.+19.*scale])
              for i, (key, v) in enumerate(views.items(), 1)}
    records, aux, display = [], [], {}
    proof = dict(views=views, records=records, auxiliary=aux, model=dict(sha256='a'*64))
    drawing = dict(units='mm', stage='plate_blanking', proof=proof, display=display)

    def face(x):
        props = x['props']
        return ['face', *x['code'], [v/1000 for v in props] if len(props) == 7 else props]

    def ref(i, z=7.):
        edges = blank['strip_contours']['+Z' if z else '-Z']
        wall, cap = blank['faces'][i], blank['faces'][-1 if z else -2]
        item, = [e for e in edges if e['faces'] == geometry_signature([cap, wall])]
        if 'mid' in item:
            shape = ['circle', [item['mid'][0], 16., z], [0.,0.,1.], 4., pi, *item['ends']]
        else:
            shape = ['line', *item['ends']]
        return ['edge', shape, [face(wall), face(cap)]]

    def paper(pt, side=False):
        return [(180. if side else 40.)+pt[0]*scale, 30.+pt[1]*scale]

    def lines(r, d, segs):
        r['lines'] = segs
        d['dd']['segs'] = [[*p, 0., *q, 0.] for p, q in segs]

    def item(key, size, targets, prefix='', side=False):
        name = 'span' if side else key
        view = 'side' if side else 'front'
        r, d = length(size, view, name)
        d['prefix'] = r['dimension']['fields'][0] = prefix
        label(r, d, prefix+str(size))
        d['position'] = r['position'] = [11.,22.]
        r['targets'] = targets
        display[key] = d
        records.append(r)
        return r, d

    def measure(key, pts, targets, level, k=0, prefix='', side=False):
        r, d = item(key, abs(pts[0][k]-pts[1][k]), targets, prefix, side)
        r['dimension']['axis'] = 'hv'[k]
        r['dimension']['arc'] = [int(t[0]=='sketch' or t[1][0]=='circle') for t in targets]
        if any(t[0]=='sketch' for t in targets):
            r['center_reference'] = True
        segs, arrows = [], []
        for pt in pts:
            tip = list(pt)
            tip[1-k] = level
            tip = paper(tip, side)
            segs.append([paper(pt, side), tip])
            arrows.append(tip)
        lines(r, d, segs+[arrows])
        d['dd']['arrows'] = [[x/1000,y/1000,0] for x,y in arrows]

    # The front loop starts with a flat, bevel, left wall, semicircle, right wall,
    # and bevel for each slot. Outer right, top and left sides follow at 14, 16, 18.
    center1 = ['sketch', 0, False, [-12.,-10.,7.], [-12.,4.,7.]]
    measure('span', [(0,37),(60,37)], [ref(18),ref(14)], 54)
    measure('height', [(1,0),(1,38)], [ref(0),ref(16)], -18, 1)
    measure('row', [(1,38),(18,16)], [ref(16),ref(3)], -9, 1)
    measure('start', [(0,37),(18,23)], [ref(18),center1], 46)
    measure('pitch', [(18,23),(42,16)], [center1,ref(9)], 46)
    measure('mouth', [(14,1),(22,1)], [ref(2),ref(4)], -8, prefix='' if separate else '2-')
    if separate:
        measure('other', [(38,1),(46,1)], [ref(8),ref(10)], -8)
    measure('stock', [(0,1),(7,1)], [ref(18,0.),ref(18)], -8, side=True)

    r, d = item('end', 4., [ref(3)], '2-R')
    r['dimension']['type'] = d['type'] = 5
    tip = paper([18,20])
    lines(r, d, [[tip, paper([18,16])], [tip, paper([18,27])]])
    d['dd']['arrows'] = [[tip[0]/1000,tip[1]/1000,0.,0.,1.,0.]]
    native = dict(style=3, connections=1, extensions=True, rotation=0.,
                  positions=[[-12.,-3.,7.],[12.,-3.,7.]])
    aux.append(dict(view='front', kind=13, targets=[ref(3),ref(9)], native_center=native, visible=1))
    aux.append(dict(view='', kind=6, visible=1, text='技术要求\n未注倒角 C1。'))
    for z, sign in ((0,-1),(7,1)):
        pos = paper((z,19), True)
        key = 'raw'+str(z)
        ang = -sign*pi/2
        r = dict(kind=7, symbol=2, view='side', name=key, visible=1, text=[], angle=ang,
                 targets=[ref(18,z)], position=pos)
        d = dict(t=7, name=key, view='side', dangling=False, angle=ang, position=pos, dd={})
        lines(r, d, [[pos, [pos[0]+sign*a,pos[1]+b]] for a,b in ((4,2),(2,-1))])
        display[key] = d
        records.append(r)
    return dict(drawing=drawing, layout=layout, stock=blank, source=source, registration=match())


class Review(TestCase):
    def test_two_members_one_or_two_real_widths(self):
        for scale in (.25, .5, 1., 1.5, 2.):
            for separate in (False, True):
                case = sample(scale, separate)
                prior = deepcopy(case)
                res = blank_review(case)
                self.assertTrue(res['complete'], res['checkpoints'])
                self.assertFalse(res['approved'] or res['released'])
                self.assertEqual(res['status'], 'review_only')
                self.assertEqual(res['chamfers'], dict(mouth=4, outside=4, leg_mm=1.))
                self.assertEqual(len(res['controls']), 9 if separate else 8)
                self.assertEqual(case, prior)

    def hold(self, case, reason):
        check = blank_review(case)
        self.assertFalse(check['complete'] or check['approved'] or check['released'])
        self.assertEqual(check['status'], 'hold')
        self.assertIn(reason, [p['kind'] for p in check['checkpoints']])

    def test_extra_or_omitted_member(self):
        for name, old, value in (('mouth','3-','3-8'), ('end','R','R4'), ('mouth','','8')):
            a = sample()
            r = next(r for r in a['drawing']['proof']['records'] if r['name'] == name)
            d = a['drawing']['display'][name]
            d['prefix'] = r['dimension']['fields'][0] = old
            label(r, d, value)
            self.hold(a, 'slot_quantity')

    def test_different_plane_or_missing_center_connection(self):
        for i in range(7):
            a = sample()
            rec = a['drawing']['proof']['auxiliary'][0]
            data = rec['native_center']
            if i == 0:
                data['connections'] = 0
            elif i == 1:
                data['extensions'] = False
            elif i == 2:
                data['positions'][0][2] = 0.
            elif i == 3:
                data['positions'][0][0] -= .01
            elif i == 4:
                rec['targets'].pop()
            elif i == 5:
                data['positions'].pop()
            else:
                rec['targets'][0] = deepcopy(rec['targets'][1])
            self.hold(a, 'slot_centers')

    def test_valid_value_wrong_target_or_witness(self):
        for i in range(9):
            a = sample(separate=True)
            draw = a['drawing']
            recs = draw['proof']['records']
            records = {r['name']:r for r in recs if r['view'] == 'front'}
            w = records['mouth']
            target = w['targets'][0]
            if i == 0:
                w['targets'][0] = records['other']['targets'][0]
            elif i == 1:
                w['targets'] = records['other']['targets']
            elif i == 2:
                w['lines'][0][0][1] -= .5
                draw['display']['mouth']['dd']['segs'][0][1] -= .5
            elif i == 3:
                records['pitch']['dimension']['arc'][0] = 0
            elif i == 4:
                records['start'].pop('center_reference')
            elif i == 5:
                target[2][0] = records['height']['targets'][0][2][0]
            elif i == 6:
                draw['display']['end']['dd']['arrows'][0][1] -= .008
            elif i == 7:
                records['pitch']['targets'][0] = ['sketch',0,False,[-12.,-10.,0.],[-12.,4.,0.]]
            else:
                draw['display']['end']['dd']['arrows'][0][3] = 1.
            self.hold(a, 'slot_attachment')

    def test_title_and_projection_integrity(self):
        for i in range(6):
            a = sample()
            v = a['layout']['side']
            if i == 0:
                v['alignment'] = 0
            elif i == 1:
                v['alignment'] = 3
            elif i == 2:
                v['position'][1] += 1.
            elif i == 3:
                v['matrix'][0] += .1
            elif i == 4:
                a['drawing']['proof']['model']['sha256'] = 'c'*64
            else:
                a['drawing']['proof']['views']['side']['config'] = 'wrong'
            self.hold(a, 'plate_views')

    def test_overall_must_be_a_direct_measurement(self):
        for k in ('row','span','pitch','start','stock'):
            a = sample()
            ref = a['drawing']['display'].pop(k)
            proof = a['drawing']['proof']
            proof['records'] = [r for r in proof['records']
                                if (r['view'],r['name']) != (ref['view'],ref['name'])]
            self.hold(a, 'slot_locations')

    def test_unmachined_faces_and_chamfer_note(self):
        for text in ('技术要求\n未注倒角 C2。','技术要求\n未注倒角 C1.5。','C1','技术要求\n未注倒角 C1×30°'):
            a = sample()
            a['drawing']['proof']['auxiliary'][1]['text'] = text
            self.hold(a, 'plate_chamfers')
        for i in range(5):
            a = sample()
            rec = a['drawing']['proof']['records']
            if i == 0:
                rec[-1]['symbol'] = 1
            elif i == 1:
                rec[-1]['targets'] = deepcopy(rec[-2]['targets'])
            elif i == 2:
                del a['drawing']['display']['raw7']
            elif i == 3:
                rec[-1]['position'][1] += 30.
            else:
                rec[-1]['targets'] = [rec[0]['targets'][1]]
            self.hold(a, 'plate_surfaces')
