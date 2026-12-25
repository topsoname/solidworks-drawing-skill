"""同一孔内不同配对件分段支承，不用相同名义直径推断轴向接触。"""
from copy import deepcopy
from math import sqrt
import unittest
from types import SimpleNamespace as NS
import assembly_review as assembly
from turret_interfaces import cylinders
from turret_fixture import locate
from test_review_adapters import assembly_case


def seats(*offsets):
    doc, _, path = assembly_case()
    model = assembly.capture_assembly(doc, path)
    links = model['interfaces']
    member = next(iter(links['parts'].values()))
    # Each insert covers three of the eight millimetres of the seat.
    member['faces'][1]['box'][5] = 3.
    model['mates']['mates'][1]['entities'][1]['ref'][5] = 3.
    initial, = links['leaves']
    links['leaves'] = []
    for i,offset in enumerate(offsets):
        leaf = deepcopy(initial)
        if i:leaf['name']='secondary'+str(i)
        leaf['xf'][11] = offset/1000
        leaf['box'][2],leaf['box'][5] = offset,offset+3.
        links['leaves'].append(leaf)
    return model


def groups(data):
    report = assembly.analyze_assembly(data)
    only, = [q for q in report['groups'] if q['role']=='motor_register']
    return report, only


class AxialContact(unittest.TestCase):
    def test_same_bore_different_instances(self):
        data, reg = groups(seats(0.,5.))
        self.assertEqual(reg['intervals'], [[0.,8.]])
        a,b = reg['engagements']
        self.assertEqual([a['span'],b['span']], [[0.,3.],[5.,8.]])
        self.assertTrue(a['direct_mate'])
        self.assertFalse(b['direct_mate'])
        self.assertEqual(a['end_faces'],[0])
        self.assertNotIn('end_faces',b)
        self.assertEqual(reg['direct_mates'],[1])
        self.assertFalse(any('同轴配合' in r['reason'] for r in data['review']))

    def test_direction_reversal_does_not_move_contact(self):
        rec = seats(-1.,6.)
        rec['part']['faces'][1]['props'][5]*=-1
        _,reg = groups(rec)
        self.assertEqual([q['span'] for q in reg['engagements']],[[0.,2.],[6.,8.]])

    def test_touching_intervals_do_not_overlap(self):
        _,reg = groups(seats(0.,3.))
        self.assertEqual(reg['confidence'],'high')
        self.assertEqual(len(reg['engagements']),2)

    def test_shared_axial_band_needs_circumferential_evidence(self):
        data,reg = groups(seats(0.,2.))
        self.assertEqual(reg['confidence'],'review')
        self.assertTrue(any('分瓣' in q['reason'] for q in data['review']))

    def test_far_flange_is_not_a_locating_end(self):
        rec=seats(4.)
        leaf=rec['interfaces']['leaves'][0]
        leaf['box'][2]=0.
        part=rec['interfaces']['parts'][leaf['key']]
        part['faces'][0]['box'][2]=part['faces'][0]['box'][5]=-4.
        data,reg=groups(rec)
        self.assertNotIn('end_faces',reg['engagements'][0])
        self.assertFalse(any(q['role']=='motor_register_end' for q in data['groups']))
        self.assertTrue(any('配合段端部' in q['reason'] for q in data['review']))

    def test_remote_origin_does_not_hide_skew(self):
        ev=seats(0.)
        inputs=ev['part']['faces'],assembly._IDENTITY,ev['interfaces']
        insert=next(iter(inputs[2]['parts'].values()))['faces'][1]
        insert['box'][5]=60.
        inputs[0][1]['code'][2][5]=60.
        insert['p'][3:6]=[.001,0.,sqrt(1.-1.e-6)]
        self.assertFalse(cylinders(*inputs))
        # The same small slope is acceptable for very short overlap.
        insert['box'][5]=3.
        insert['p'][0]=-.1
        insert['p'][2]=-100.*sqrt(1.-1.e-6)
        hit,=cylinders(*inputs)
        self.assertAlmostEqual(hit['delta'],.003,places=5)

    def test_fixture_needs_one_member_with_both_contacts(self):
        def fixture(group):
            def pads(role,normal,features):
                return dict(role=role,confidence='high',normal=normal,faces=list(features),
                    contacts=[dict(carrier=v,faces=[k])for k,v in features.items()])
            return dict(groups=[pads('guide_seat',[0,1,0],{10:'near',12:'far'}),
                                pads('guide_stop',[0,0,1],{5:'near'}),group],
                        axes=[dict(center=[0,0,0],direction=[0,0,1],bores=[1,2],bearing_seats=[2])])
        _,valid=groups(seats(0.,4.))
        chosen=locate(fixture(valid))
        self.assertTrue(chosen['complete'])
        self.assertEqual(len(chosen['engagements']),1)
        _,different=groups(seats(4.,0.))
        self.assertFalse(locate(fixture(different))['complete'])
        # Explicit assignment still uses the actual face and preserves the source.
        self.assertTrue(locate(fixture(different),primary_face=1)['complete'])


def journals():
    doc, instances, _ = assembly_case()
    shaft, hub=instances
    shaft.GetMates=hub.GetMates
    return assembly.capture_assembly(doc, shaft.GetPathName)


class JournalContact(unittest.TestCase):
    def test_same_pair_in_reverse_is_not_an_internal_datum(self):
        result=assembly.analyze_assembly(journals())
        shaft,=result['shaft_interfaces']
        self.assertEqual(shaft['shaft_span'],[0.,8.])
        self.assertEqual(shaft['engagement'],[0.,8.])
        self.assertEqual(shaft['status'],'geometry')
        self.assertTrue(shaft['direct_mate'])
        self.assertFalse(result['axes'])
        self.assertFalse(any('同轴配合' in r['reason'] for r in result['review']))

    def test_spaced_bushes_preserve_shaft_interval_and_occurrences(self):
        import math
        data=journals()
        part=data['part']['faces'][1]
        part['code'][2][5]=40.
        part['code'][1]=math.pi*6.25*40
        # Keep the matching reference consistent with the new shaft, not a stale mate.
        for mate in data['mates']['mates']:
            for e in mate['entities']:
                if e['name']==data['instance'] and e['kind']==4002:
                    e.update(ref=part['code'][2][:],area=part['code'][1])
        members=data['interfaces']['leaves']
        members[0]['xf'][11]=.002
        b=deepcopy(members[0])
        b['name']='rear'
        b['xf'][11]=.026
        members.append(b)
        profile=assembly.analyze_assembly(data)['shaft_interfaces']
        self.assertEqual([r['engagement'] for r in profile],[[2.,10.],[26.,34.]])
        self.assertEqual([r['direct_mate'] for r in profile],[True,False])
        self.assertTrue(all(r['status']=='geometry' for r in profile))
        self.assertTrue(all(r['shaft_span']==[0.,40.] for r in profile))

    def test_interrupted_and_overlapping_must_remain_candidates(self):
        data=journals()
        members=data['interfaces']['leaves']
        b=deepcopy(members[0])
        b['name']='unresolved'
        members.append(b)
        self.assertEqual({q['status'] for q in assembly.analyze_assembly(data)['shaft_interfaces']},
                         {'review'})
        members.pop()
        data['part']['faces'][1]['code'][1]*=.94
        row,=assembly.analyze_assembly(data)['shaft_interfaces']
        self.assertEqual(row['status'],'review')

    def test_two_exteriors_are_not_a_fit(self):
        data=journals()
        part=next(iter(data['interfaces']['parts'].values()))
        part['faces'][1]['inside']=False
        self.assertFalse(assembly.analyze_assembly(data)['shaft_interfaces'])
