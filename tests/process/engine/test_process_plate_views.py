"""Protect the full slot / round-hole chain and its projected centre strokes."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_blank_check import sheet
from process_open_slots import openings
from process_plate_centers import shared_centers
from process_plate_layout import _nearest
from process_printed_size import read_size
from process_slot_controls import _read_passage
from process_slot_layout import arrange
from process_slot_paper import _projected, plate_paper
from process_slot_scheme import dimension_scheme
from process_slot_targets import actual_edge, project
from test_process_open_slots import match
from test_process_plate_chain import datums, model
from test_process_printed_size import label, length
from test_process_slot_paper import sample


def target(stock,key,back=False):
    def face(f):
        p = f['props']
        return ['face',*f['code'],[x/1000 for x in p] if len(p)==7 else p]
    edge = stock['back' if back else 'front'][key]
    rim = ['circle', edge['center'], [0.,0.,1.], edge['diameter']/2,
           pi if edge['outer'] else 2*pi, *edge['endpoints']]
    return ['edge',rim,[face(stock['caps'][int(not back)]),face(stock['walls'][key])]]


def marks():
    stock = sheet(model(),'+Z')
    view = dict(name='m',axes=[0,1,2],position=[0.,0.],transform=[1,0,0,0,1,0,0,0,1,0,0,0,2.])
    scheme = dimension_scheme(stock,openings(stock),datums())
    groups = []
    for group in scheme['components']:
        refs = [target(stock,key) for key in group]
        points = {key:stock['front'][key]['center'] for key in group}
        paths = []
        for key,point in points.items():
            p = project(point,view)
            radius = stock['front'][key]['diameter']
            for k in (0,1):
                for sign in (-1,1):
                    def end(t):
                        q = p[:]
                        q[k] += t*sign
                        return q
                    paths.append([*p,*end(1.)])
                    if not any(key in (a,b) and (points[b if a==key else a][k]-point[k])*sign>0
                               for a,b in scheme['links']):
                        paths.append([*end(2.),*end(radius+1.)])
        for a,b in scheme['links']:
            if a not in group:
                continue
            p,q = [project(points[key],view) for key in (a,b)]
            k = int(p[1]!=q[1])
            p[k]+=2.
            q[k]-=2.
            paths.append([*q,*p])
        data = dict(positions=list(points.values())[::-1],rotation=0.,extensions=True,font=True,
                    size=.5,style=3 if len(group)>1 else 2,connections=int(len(group)>1))
        groups.append(dict(kind=13,view='m',targets=refs,visible=1,native_center=data,
                           plate_strokes_mm=paths))
    return stock,view,groups,scheme


class PlateViews(TestCase):
    def test_groups_check_the_actual_strokes_not_only_metadata(self):
        t,v,groups,scheme=marks()
        coords,links=shared_centers(t,v,groups,scheme)
        self.assertEqual(len(coords),6)
        self.assertEqual(len(links),5)
        self.assertEqual([s['axis'] for s in links].count('vertical'),3)
        for group in groups:
            lines=group['plate_strokes_mm']
            for i in range(len(lines)):
                group['plate_strokes_mm']=lines[:i]+lines[i+1:]
                with self.assertRaises(ValueError):
                    shared_centers(t,v,groups,scheme)
            group['plate_strokes_mm']=lines
        g=next(g for g in groups if len(g['targets'])>1)
        a,b,c,d=g['plate_strokes_mm'][-1]
        # A short, perfectly centred stroke must not pass when both ends are missing.
        g['plate_strokes_mm'][-1]=[.6*a+.4*c,.6*b+.4*d,.6*c+.4*a,.6*d+.4*b]
        with self.assertRaises(ValueError):
            shared_centers(t,v,groups,scheme)

    def test_actual_rim_depth_complete_sweep_and_support(self):
        stock,view,groups,scheme=marks()
        k=stock['holes'][0]['key']
        other=stock['holes'][1]['key']
        good=target(stock,k)
        self.assertEqual(actual_edge(stock,good),(k,1))
        wrong=deepcopy(good)
        wrong[2][1]=target(stock,other)[2][1]
        partial=deepcopy(good)
        partial[1][4]=pi
        for item in (wrong,partial,target(stock,k,True)):
            with self.assertRaises(ValueError):
                actual_edge(stock,item)
        for param,value in [('font',False),('connections',2),('extensions',False),('size',2.)]:
            broken=deepcopy(groups)
            broken[0]['native_center'][param]=value
            with self.assertRaises(ValueError):
                shared_centers(stock,view,broken,scheme)
        groups[0]['native_center']['positions'][0][2]-=1.
        with self.assertRaises(ValueError):
            shared_centers(stock,view,groups,scheme)

    def test_choose_the_nearest_of_two_real_rows(self):
        t,v,_,scheme=marks()
        ends = next(s for s in scheme['controls'] if s['role']=='locate' and s['ends']==[36.,29.])
        centers = ends['candidates'][1]
        for at,y in ((130.,32.),(-50.,24.)):
            for refs in (centers,centers[::-1]):
                rim=_nearest(t,refs,v,0,at)
                self.assertEqual(t['front'][rim]['center'][:2],[29.,y])

    def test_registration_checks_drawn_strokes_even_beyond_the_edge(self):
        t, v, _, _ = marks()
        keys = {tuple(h['center'].values()):h['key'] for h in t['holes']}
        # At 2:1 a radius of 2 becomes 4 paper mm. Oblique, off-axis
        # witnesses and an overextended tail must be checked on the sheet.
        key = keys[29.,24.]
        _read_passage([([58.,48.],[58.,57.])],t,v,[key],0)
        _read_passage([([53.6,48.],[53.6,75.])],t,v,[key],0)
        for a,b in [([58.,48.],[58.,61.]),([54.,54.],[54.,74.]),
                    ([56.,54.],[60.,71.]),([49.,46.],[69.,46.])]:
            with self.assertRaisesRegex(ValueError,'其他孔口'):
                _read_passage([(a,b)],t,v,[key],0)

    def test_real_diameter_support_and_through_legend(self):
        t,_,_,_=marks()
        k=next(h['key'] for h in t['holes'] if h['diameter']==4.)
        record,d=length(4.)
        record['targets']=[target(t,k)]
        record['dimension']['type']=d['type']=6
        d['prefix']=record['dimension']['fields'][0]='4-<MOD-DIAM>'
        d['dd']['arrows']=[[]]
        for text in ('贯穿','通孔','深5',''):
            d['suffix']=record['dimension']['fields'][1]=text
            label(record,d,d['prefix']+'4'+text)
            with self.assertRaises(ValueError):
                read_size(record,d,diameter_groups=True)
            if text in ('贯穿','通孔'):
                actual=read_size(record,d,linear_groups=True)
                self.assertEqual((actual['quantity'],actual['suffix']),(4,text))
                label(record,d,d['prefix']+'4')
            with self.assertRaises(ValueError):
                read_size(record,d,linear_groups=True)

    def test_only_the_obstructed_pair_moves_and_keeps_its_common_point(self):
        for scale in (2.,2.5,3.):
            for extra in ([],[(29.,32.,4.),(29.,24.,4.)]):
                holes = [(18.,24.,4.),(18.,32.,4.),(9.,33.,3.)]+extra
                t = sheet(model(holes=holes),'+Z')
                shape = openings(t)
                scheme = dimension_scheme(t,shape,datums())
                bases = [('+X','+Y','+Z'),('+Z','+Y','-X')]
                v = _projected(t,bases,scale,240.)
                paper = dict(frame=[-420.,-420.,520.,520.],reserved=[],style=sample()['style'])
                plan = arrange(t,shape,v['M'],v['P'],scheme,paper)
                split, = plan['splits']
                self.assertEqual((split['axis'],split['station'],split['reason']),
                                 (1,32.,'avoid_opening'))
                a,b = [q for q in plan['dimensions'] if q.get('interior')]
                self.assertEqual((a['text'],b['text']),('5','1'))
                self.assertEqual((a['heads'],b['heads']),([3,1],[1,3]))
                self.assertEqual(a['tips'][0],b['tips'][1])
                width, = [q for q in plan['dimensions'] if q['role']=='width']
                self.assertTrue(width['shifted_text'])
                begin,end = width['tips']
                x = width['position_mm'][0]
                self.assertTrue(begin[0]<x<end[0])
                self.assertGreater(abs(x-(begin[0]+end[0])/2),paper['style']['advance']/2)

    def test_preserve_each_control_in_rotated_projections(self):
        sizes=[(18.,24.,4.),(18.,32.,4.),(29.,24.,4.),(29.,32.,4.),(8.,11.,3.)]
        req=dict(sample(),stock=model(holes=sizes),source=model(holes=sizes,h=5.,digest='b'),
                 registration=match(),datums=datums())
        for name in ('+Y','+X','-Y','-X'):
            req['reference']['up']=name
            data=plate_paper(req)
            self.assertTrue(data['complete'])
            plan=data['plans'][data['preference']['index']]
            self.assertEqual([v['kind'] for v in plan['views']],['main','projected'])
            self.assertEqual(plan['views'][1]['alignment'],'horizontal_center')
            self.assertEqual(plan['paper'],'A4')
            self.assertCountEqual([q['text'] for q in plan['controls'] if q['role']=='bore'],
                                  ['4-<MOD-DIAM>4贯穿','<MOD-DIAM>3贯穿'])
            self.assertEqual(len(plan['controls']),15)
