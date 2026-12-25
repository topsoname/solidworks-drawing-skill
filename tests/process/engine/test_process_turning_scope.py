"""No production solids. Build exact double-sided circular edges on an invented shaft."""
from copy import deepcopy
from itertools import product
from random import Random
from unittest import TestCase

from process_rough_contour import trace
from process_rough_limits import rough_limits
from process_surface_gap import face_stamp
from process_turning_scope import inspect,validate
from rough_profile_cases import solid
from test_process_rough_limits import control


def stock(*,notch=False):
    pts=[(0,0),(0,22)]
    if notch:
        pts.extend([(30,22),(30,19),(42,19),(42,22)])
    return trace(solid(pts+[(76,22),(76,0)]))


def observe(points,arcs=None,*,axis=0,flip=False):
    """Product data on a translated axis, optionally pointing in reverse."""
    location=[5.,12.,19.]
    t=[0.]*9+[v/1000 for v in location]
    sign=1-2*int(flip)
    t[axis]=t[3+(axis+1)%3]=sign
    t[6+(axis+2)%3]=1.
    vertices=[(x*sign,r) for x,r in points]
    if flip:
        vertices.reverse()
    q={len(points)-2-j if flip else j:(x*sign,r) for j,(x,r) in (arcs or {}).items()}
    report=solid(vertices,q,axis=axis,offset=location)
    rows=report['faces']
    for i,f in enumerate(rows):
        rims=[]
        for h in (i,i+1):
            x,r=vertices[h]
            if not r:
                continue
            p=location[:]
            p[axis]+=x
            rims.append(dict(faces=sorted(((h-1)%len(rows),h%len(rows))),center=p,normal=[int(j==axis) for j in range(3)],
                             radius=r,sweep=360.))
        f['rims']=rims
        if f['code'][0]==4001:
            f['plane']=f['props']+rims[0]['center']
        else:
            f['exact']=f['props'][:]
        if f['code'][0] in (4002,4003):
            pts=[]
            for ring in rims:
                a=ring['center'][:]
                a[(axis+1)%3]+=ring['radius']
                pts.append(dict(point=a,residual=0.))
            f['extrema']=pts if f['props'][axis+3]>0 else pts[::-1]
    Random(119).shuffle(rows)
    return dict(minimum_mm=2.,observed=dict(transform=t,finished=rows))


def rounded(**kw):
    return observe([(2,0),(2,20),(23,20),(24,19),(24,15),(26,13),
                    (46,13),(48,15),(48,19),(49,20),(74,20),(74,0)],
                    {2:(23,19),4:(26,15),6:(46,15),8:(49,19)},**kw)


def route(**kw):
    return dict(dict(outer_mm=[44],inner_mm=[],through=False,length_mm=76,
                     outer_grooves='deferred'),**kw)


class Route(TestCase):
    def test_complete_mouth_with_upper_and_lower_radii(self):
        for axis,flip in product(range(3),(False,True)):
            with self.subTest(axis=axis,flip=flip):
                evidence=rounded(axis=axis,flip=flip)
                copy=deepcopy(evidence)
                test=inspect(stock(),route(),evidence)
                self.assertTrue(test['complete'],test['checkpoints'])
                self.assertEqual(evidence,copy)
                rec,=test['recesses']
                self.assertEqual(rec['role'],'annular_groove')
                self.assertEqual(rec['floor_mm'],[26,46])
                self.assertEqual(rec['shoulders_mm'],[24,48])
                self.assertEqual(rec['width_mm'],24)
                self.assertEqual(rec['lip_mm'],[23,49])
                self.assertEqual(rec['restore_diameter_mm'],40)
                self.assertEqual(rec['restored_stock_mm'],2)

    def test_unwanted_early_cut_even_with_material_above_floor(self):
        evidence=rounded()
        result=inspect(stock(notch=True),route(),evidence)
        self.assertFalse(result['complete'])
        a,b=result['checkpoints']
        self.assertEqual(a['kind'],'stage_diameters')
        self.assertEqual(b['kind'],'premature_outer_cut')
        self.assertEqual(b['actual_diameter_mm'],38)
        self.assertEqual(b['minimum_diameter_mm'],44)
        self.assertEqual(b['short_by_mm'],3)
        self.assertEqual(b['interval_mm'],[23,49])
        # The order instead schedules a pre-grooved blank and names its diameters.
        ordered=dict(outer_mm=[44,38,44])
        result=inspect(stock(notch=True),ordered,evidence)
        self.assertTrue(result['complete'])
        self.assertNotIn('recesses',result)

    def test_required_neck_is_retained_even_when_shorter_than_other_recesses(self):
        actual=trace(solid([(0,0),(0,28),(33,28),(33,17),(38,17),(38,24),(76,24),(76,0)]))
        ordered=route(outer_mm=[56,34,48])
        report=observe([(2,0),(2,26),(31,26),(31,15),(40,15),(40,22),(74,22),(74,0)])
        result=inspect(actual,ordered,report)
        self.assertTrue(result['complete'],result)
        one,=result['recesses']
        self.assertEqual(one['role'],'controlled_neck')
        self.assertEqual(one['stage_mm'],[33,38])
        self.assertEqual(one['stage_diameter_mm'],34)
        self.assertFalse(inspect(actual,route(outer_mm=[56,48]),report)['complete'])

    def test_confirmed_neck_between_equal_collars_requires_each_shoulder(self):
        p=trace(solid([(0,0),(0,28),(33,28),(33,17),(48,17),(48,28),(76,28),(76,0)]))
        order=route(outer_mm=[56,34,56])
        def design(right):
            return observe([(2,0),(2,26),(31,26),(31,15),(right,15),(right,26),(74,26),(74,0)])
        sample=inspect(p,order,design(50))
        self.assertTrue(sample['complete'])
        self.assertEqual(sample['recesses'][0]['role'],'controlled_neck')
        self.assertFalse(inspect(p,order,design(55))['complete'])

    def test_restore_to_the_smaller_radius_not_across_next_taper(self):
        report=observe([(2,0),(2,20),(12,20),(15,17),(25,17),(38,30),(74,30),(74,0)])
        p=trace(solid([(0,0),(0,22),(22,22),(22,32),(76,32),(76,0)]))
        case=inspect(p,route(outer_mm=[44,64]),report)
        rec,=case['recesses']
        self.assertEqual(rec['lip_mm'],[12,28])
        self.assertEqual(rec['restore_diameter_mm'],40)

    def test_an_unrelated_hole_and_an_interrupted_outer_ring(self):
        evidence=rounded()
        rows=evidence['observed']['finished']
        hole=deepcopy(next(s for s in rows if s['j']==5))
        hole['j']=41
        hole['rev']=True
        hole['exact'][1]+=.9
        rows.append(hole)
        for f in rows:
            if f['j']==41:
                continue
            for rim in list(f['rims']):
                if rim['faces']==[4,5]:
                    rim['sweep']=90.
                    f['rims'].append(dict(rim,sweep=222.))
        rec,=inspect(stock(),route(),evidence)['recesses']
        self.assertEqual(rec['product_face'],5)
        self.assertEqual(rec['width_mm'],24)
        ring=next(q for f in rows if f['j']==5 for q in f['rims'] if q['faces']==[4,5])
        ring['faces']=[3,5]
        with self.assertRaisesRegex(ValueError,'相互印证'):
            inspect(stock(),route(),evidence)

    def test_relief_between_a_chamfer_and_a_larger_shoulder(self):
        evidence=observe([(2,0),(2,20),(18,20),(19,19),(24,19),
                          (24,30),(74,30),(74,0)])
        actual=trace(solid([(0,0),(0,22),(22,22),(22,32),(76,32),(76,0)]))
        result=inspect(actual,route(outer_mm=[44,64]),evidence)
        self.assertTrue(result['complete'],result)
        rec,=result['recesses']
        self.assertEqual(rec['role'],'stepped_recess')
        self.assertEqual(rec['lip_mm'],[18,24])
        self.assertEqual(rec['restore_diameter_mm'],40)
        self.assertNotIn('width_mm',rec)

    def test_each_end_is_checked_from_its_own_face(self):
        shape=trace(solid([(-8,0),(-8,8),(0,8),(0,21),(50,21),(50,13),
                           (31,13),(31,0)]))
        # Inner recess opens at the high end. A solid web remains.
        self.assertFalse(shape['through'])
        order=dict(outer_mm=[16,42],inner_mm=[26],length_mm=58,through=False)
        x=dict(end='stop',diameter_mm=26,depth_mm=19)
        q=inspect(shape,dict(order,end_recesses=[x]),{})
        self.assertTrue(q['complete'],q)
        for replacement in (dict(x,end='start'),dict(x,depth_mm=18),dict(x,diameter_mm=13)):
            result=inspect(shape,dict(order,end_recesses=[replacement]),{})
            self.assertEqual(result['checkpoints'][0]['kind'],'stage_recess')
        for incorrect in (dict(length_mm=56),dict(through=True),dict(inner_mm=[]),
                          dict(outer_mm=[42,16])):
            self.assertFalse(inspect(shape,dict(order,**incorrect),{})['complete'])

    def test_bad_specifications(self):
        validate(route())
        for values in (dict(outer_mm=[]),dict(outer_mm=[True]),dict(inner_mm=['14']),
                       dict(length_mm=0),dict(through=1),dict(outer_grooves=True),
                       dict(end_recesses=1),dict(typo=1),dict(outer_mm=[float('nan')])):
            with self.assertRaises(ValueError):validate(route(**values))
        with self.assertRaisesRegex(ValueError,'重新采集'):
            raw=rounded()
            for f in raw['observed']['finished']:f.pop('rims')
            inspect(stock(),route(),raw)

    def test_postcheck_accepts_only_the_planned_diameter(self):
        task=control()
        f=task['gap']['observed']['finished']
        for r in f:
            for e in r['rims']:
                i=int(e['center'][0]>10)
                e['faces']=[i,i+1]
        task['gap']['coverage']['finished_stamp']=face_stamp(f)
        task['route']=dict(outer_mm=[24],outer_grooves='deferred',inner_mm=[],length_mm=30)
        result=rough_limits(task)
        self.assertTrue(result['complete'],result['checkpoints'])
        self.assertEqual(result['route']['recesses'],[])
        task['route']['outer_mm']=[25]
        result=rough_limits(task)
        self.assertFalse(result['complete'])
        self.assertEqual(result['checkpoints'][0]['check'],'route')
