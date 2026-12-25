"""只用生成的面、邻接和向导参数检查沉孔阵列，单位为 mm。"""
from math import cos, pi, sin
import unittest

import turret_coverage as coverage
import turret_mount_holes as mh
from turret_physical_bores import build_holes


def flange(count=3, phase=.125, mixed=True, skew=0., radius=43.5):
    ff, bores, features = {}, {}, [['C', 'HoleWzd'], ['P', 'CirPattern']]
    def face(j, ft, code, area, box, props, rev=True):
        ff[j] = dict(j=j, ft=ft, code=[code, area, box], props=props, rev=rev)
    def cylinder(j, ft, x, y, r, lo, hi, ends):
        face(j, ft, 4002, 2*pi*r*(hi-lo), [x-r, y-r, lo, x+r, y+r, hi],
             [x, y, 15., 0., 0., 1000., r])
        bores[j] = [[j, ends[0]], [ends[1], j]]
    for key, z, sign in [(1, 15., 1.), (2, -4., -1.)]:
        face(key, 'plate', 4001, 85000., [-160., -170., z, 170., 155., z], [0., 0., sign], False)
    cylinder(3, 'center', 14., -21., 9., -4., 15., (1, 2))
    members, interleaved = [], []
    for i in range(count):
        a = phase + 2*pi*i/count + (skew if i == 1 else 0.)
        x, y = 14.+radius*cos(a), -21.+radius*sin(a)
        j, ft = 10+7*i, 'P' if i else 'C'
        cylinder(j+1, ft, x, y, 6., 10., 15., (1, j+2))
        cylinder(j, ft, x, y, 3.5, -4., 10., (j+2, 2))
        face(j+2, ft, 4001, pi*(36.-12.25), [x-6., y-6., 10., x+6., y+6., 10.],
             [0., 0., 1.], False)
        if i:
            members.extend([j+2, j, j+1])
        if mixed:
            b = a+pi/count
            cylinder(j+3, 'F', 14.+radius*cos(b), -21.+radius*sin(b), 2.1, -4., 15., (1, 2))
            interleaved.append(j+3)
    seed = dict(feature='C', type='HoleWzd', codes=[10, 11, 12], Type=14, EndCondition=1,
                CounterBoreDiameter=12., CounterBoreDepth=5., ThruHoleDiameter=7.,
                counterbore_patterns=[dict(name='P', count=count, codes=members)])
    wizards = [seed]
    if mixed:
        features.append(['F', 'HoleWzd'])
        wizards.append(dict(feature='F', type='HoleWzd', codes=interleaved, Type=25,
                            HoleDiameter=4.2, EndCondition=1))
    return dict(faces=list(ff.values()), wizards=wizards, features=features, bores=bores)


def renumber(sample):
    """重建可能改变面号及参数顺序，不得改变入口、层次和数量。"""
    from copy import deepcopy
    data = deepcopy(sample)
    swap = {f['j']: 917-5*f['j'] for f in data['faces']}
    data['faces'].reverse()
    for f in data['faces']:
        f['j'] = swap[f['j']]
    data['bores'] = {str(swap[j]): [[swap[i] for i in edge[::-1]] for edge in ends[::-1]]
                     for j, ends in data['bores'].items()}
    data['wizards'].reverse()
    for w in data['wizards']:
        for p in [w]+w.get('counterbore_patterns', []):
            p['codes'] = [swap[i] for i in p['codes'][::-1]]
    return data


class CounterborePatternTests(unittest.TestCase):
    def test_shared_circle_keeps_two_independent_families(self):
        from turret_production import feature_work
        raw = flange()
        for src in (raw, renumber(raw)):
            physical, inventory, issues = feature_work(src)
            self.assertFalse(issues)
            self.assertFalse(physical['review'])
            self.assertEqual(inventory['summary']['stations'], 6)
            self.assertEqual(sorted(len(h['codes']) for h in inventory['holes']), [1,1,1,2,2,2])
            ring, = inventory['rings']
            self.assertEqual(ring['diameter'], 87.)
            self.assertEqual({g['feature'] for g in ring['groups']}, {'C', 'F'})
            for g in ring['groups']:
                self.assertTrue(g['even'])
                self.assertEqual(g['gaps'], [120.]*3)
            fitted, = physical['patterns']
            self.assertEqual((fitted['count'], fitted['center']), (6, [14., -21., 15.]))
            self.assertEqual(sorted((g['kind'], g['count'], g['even']) for g in fitted['families']),
                             [('counterbore', 3, True), ('plain', 3, True)])
            self.assertEqual(len(physical['holes']), 6)
            mouths = [h for h in physical['holes'] if h['kind']=='counterbore']
            self.assertEqual(len(mouths), 3)
            for h in mouths:
                self.assertEqual((h['mouth_diameter'], h['diameter'], h['wall']), (12., 7., 19.))
                self.assertEqual(h['counterbore']['depth'], 5.)
                self.assertEqual((h['entry'][2], h['axis']), (15., [0., 0., -1.]))
                self.assertEqual(sorted((s['diameter'], s['start'], s['end']) for s in h['segments']),
                                 [(7., 5., 19.), (12., 0., 5.)])
                self.assertEqual(len(h['wizard_indices']), 1)

    def test_pure_pattern_needs_no_thread_seed(self):
        for count in (3, 4, 7, 12):
            with self.subTest(count=count):
                sample = flange(count, phase=-.35, mixed=False)
                model = mh.analyze(sample)
                self.assertFalse(model['review'])
                family, = model['families']
                self.assertEqual((family['target'], family['count']), (10, count))
                self.assertEqual(family['counterbore'], {'diameter': 12., 'depth': 5.})
                self.assertEqual(sum(h.get('seed_face') == 10 for h in model['holes']), count-1)
                self.assertTrue(family['even'])

    def assert_refused(self, sample):
        data = coverage.analyze(sample)
        self.assertTrue(data['unresolved'])
        self.assertFalse([r for r in data['holes'] if r.get('pattern') == 'P'])
        ph = build_holes(sample)
        self.assertTrue(ph['review'])
        self.assertFalse([r for r in ph['holes'] if 'seed_face' in r])

    def test_reject_ambiguous_or_stale_claims(self):
        for change in [
            lambda w, p: w.pop('counterbore_patterns'),
            lambda w, p: w['counterbore_patterns'].append(p),
            lambda w, p: p.update(codes=p['codes'][:-1]+p['codes'][:1]),
            lambda w, p: p.update(count=4),
            lambda w, p: w.update(CounterBoreDiameter=12.1),
            lambda w, p: w.update(CounterBoreDepth=4.9),
            lambda w, p: w.update(ThruHoleDiameter=7.2),
            lambda w, p: w.update(Type=10),
            lambda w, p: w.update(EndCondition=0),
            lambda w, p: w.update(ThreadDepth=5.),
            lambda w, p: w.update(codes=[10, 11]),
        ]:
            with self.subTest(line=change.__code__.co_firstlineno):
                sample = flange()
                w = sample['wizards'][0]
                change(w, w['counterbore_patterns'][0])
                self.assert_refused(sample)

    def test_missing_or_conflicting_geometry_prevents_partial_match(self):
        self.assert_refused(flange(skew=.004))
        self.assert_refused(flange(radius=5.))
        for change in [
            lambda s, f: s['faces'].remove(f[3]),
            lambda s, f: s['faces'].remove(f[17]),
            lambda s, f: s['faces'].remove(f[19]),
            lambda s, f: s['bores'][17][0].__setitem__(1, 26),
            lambda s, f: f[19]['code'].__setitem__(1, 1.),
            lambda s, f: f[18]['code'].__setitem__(1, 1.),
            lambda s, f: f[17].update(rev=False),
            lambda s, f: f[17].update(ft='F'),
            lambda s, f: f[18]['props'].__setitem__(5, -1000.),
            lambda s, f: f[2].update(props=[0.,0.,1.]),
        ]:
            with self.subTest(line=change.__code__.co_firstlineno):
                sample = flange()
                change(sample, {f['j']: f for f in sample['faces']})
                self.assert_refused(sample)


    def test_native_scan_requires_unique_feature_and_all_faces(self):
        from types import SimpleNamespace as Obj
        from turret_scan import _wizards
        seed = Obj(Name='C', GetTypeName2='HoleWzd', GetFaces=(10, 11, 12),
                   GetDefinition=Obj(Type=14, EndCondition=1, ThruHoleDiameter=.007,
                                     CounterBoreDiameter=.012, CounterBoreDepth=.005))
        definition = dict(BodyPattern=False, Direction2=False, EqualSpacing=True, VarySketch=False,
                          GetSkippedItemCount=0, GetPatternFeatureCount=1, TotalInstances=3,
                          PatternFeatureArray=[seed])
        array = Obj(Name='P', GetTypeName2='CirPattern', GetNextFeature=None,
                    GetParents=[seed], GetFaces=(17, 18, 19, 24, 25, 26))
        seed.GetNextFeature = array
        def read(**kwargs):
            array.GetDefinition = Obj(**{**definition, **kwargs})
            rows, _ = _wizards(Obj(FirstFeature=seed), Obj(matchf=int), lambda v: v)
            return rows[0]
        row = read()
        self.assertEqual(row['CounterBoreDepth'], 5.)
        self.assertEqual(row['counterbore_patterns'], [
            dict(name='P', count=3, codes=[17, 18, 19, 24, 25, 26])])
        sample = flange(mixed=False)
        sample['wizards'] = [row]
        self.assertEqual(len(mh.analyze(sample)['holes']), 3)
        for k, v in dict(BodyPattern=True, Direction2=True, EqualSpacing=False, VarySketch=True,
                         TotalInstances=4, PatternFeatureArray=None, GetPatternFeatureCount=2,
                         GetSkippedItemCount=1).items():
            with self.subTest(property=k):
                self.assertNotIn('counterbore_patterns', read(**{k: v}))
        array.GetParents = [seed, seed]
        self.assertNotIn('counterbore_patterns', read())
        array.GetParents = [seed]
        array.GetFaces = (17, 18, 19, 24, 25, 25)
        self.assertNotIn('counterbore_patterns', read())


    def test_reopen_uses_local_bindings_and_stable_shape(self):
        from process_compare import opening_signature
        sample = flange(count=8)
        def seal(raw):
            return opening_signature(raw['wizards'], build_holes(raw)['holes'])
        same = renumber(sample)
        self.assertEqual(seal(sample), seal(same))
        changed = renumber(sample)
        changed['wizards'][-1]['ThruHoleDepth'] = 19.25
        self.assertNotEqual(seal(sample), seal(changed))
        holes = build_holes(sample)['holes']
        step = next(h for h in holes if 'seed_face' in h)
        step['counterbore']['face'] = step['face']
        with self.assertRaisesRegex(ValueError, '沉孔'):
            opening_signature(sample['wizards'], holes)

    def test_two_processes_do_not_inherit_combined_pitch(self):
        # 三个沉孔和三个攻丝孔只在同一节圆上，工序归属和角向间隔须分别复核。
        sample = flange()
        sample['wizards'][1].pop('HoleDiameter')
        sample['wizards'][1].update(Type=33, FastenerSize='M5', TapDrillDiameter=4.2,
                                     ThreadDepth=19., TapDrillDepth=19.)
        data = mh.analyze(sample)
        ring, = data['patterns']
        self.assertEqual({g['kind'] for g in ring['families']}, {'thread', 'counterbore'})
        self.assertEqual([g['count'] for g in ring['families']], [3, 3])
        for g in ring['families']:
            self.assertAlmostEqual(g['angles'][1]-g['angles'][0], 120.)
        self.assertAlmostEqual(abs(ring['families'][0]['angles'][0]
                                   -ring['families'][1]['angles'][0]), 60.)

    def test_displaced_bounding_boxes_override_matching_areas(self):
        for j in (10, 11, 12, 17, 18, 19):
            with self.subTest(face=j):
                sample = flange()
                box = next(f for f in sample['faces'] if f['j'] == j)['code'][2]
                box[0] += .5
                box[3] += .5
                self.assert_refused(sample)
