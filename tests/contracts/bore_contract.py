"""Generate an eccentric five-position fixture in memory and reconcile actual features."""
from copy import deepcopy
from math import cos, sin, tau
import unittest

import turret_bore_policy as bp
from turret_mount_holes import analyze


def drilling(thread_depth=7., blind=False, count=5):
    origin=(7.,-3.)
    radius=28.
    thickness=12.
    faces={}
    def face(i, feature, kind, box, props, area):
        faces[i]=dict(j=i,ft=feature,rev=kind!=4001,code=[kind,area,box],props=props)
    for i,z in enumerate((thickness,0.)):
        face(i,'seat',4001,[-45.,-45.,z,45.,45.,z],[0.,0.,1.-2*i],7000.)
    face(2,'center',4002,[-2.,-12.,0.,16.,6.,12.],[*origin,12.,0.,0.,1000.,9.],tau*9*12)
    neighbors,geo,adj,ids={},{},{},[]
    for j in range(count):
        angle=.127+tau*j/count
        x=origin[0]+radius*cos(angle)
        y=origin[1]+radius*sin(angle)
        z=thickness
        bottom=2. if blind else 0.
        key=10+j
        face(key,'group',4002,[x-2.1,y-2.1,bottom,x+2.1,y+2.1,z],
             [x,y,z,0.,0.,1000.,2.1],tau*2.1*(z-bottom))
        ids.append(key)
        exit_face=1
        if blind:
            exit_face=100+j
            face(exit_face,'group',4003,[x-2.1,y-2.1,.7,x+2.1,y+2.1,bottom],
                 [x,y,bottom,0.,0.,-1000.,2.1,1010.],16.)
            ids.append(exit_face)
        neighbors[key]=[[key,0],[exit_face,key]]
        rim=[x+2.1,y,z]
        geo[j]=[j,'c',x,y,4.2,360.,z,rim,rim,[x,y,z]]
        adj[j]=[0,key]
    wizard=dict(feature='group',codes=ids,Type=46,FastenerSize='M5',ThreadDepth=thread_depth,
                TapDrillDiameter=4.2,TapDrillDepth=10. if blind else 15.,ThreadDiameter=5.,
                EndCondition=0,ThreadEndCondition=0)
    scan=dict(faces=faces,bores=neighbors,wizards=[wizard],config='active')
    mat=[1,0,0,0,1,0,0,0,1,0,0,0,1]
    meta=dict(mat=mat,type=7,cfg='active',pos=[0.,0.])
    page=dict(geo={'V':geo},adj={'V':adj},views={'V':deepcopy(meta)})
    native={'A':dict(views={'V':meta},ann={'V':[]})}
    policy=dict(items={'V':dict(ann={})})
    return scan,native,policy,page


def add_label(case,label='5×M5↧7 均布',name='tap',edge=0):
    model,native,policy,page=case
    curve=page['geo']['V'][edge]
    wall=model['faces'][page['adj']['V'][edge][1]]
    target=['edge',['circle',curve[9],[0,0,1],curve[4]/2],
            [['face',*wall['code'],[v/1000 for v in wall['props']]]]]
    native['A']['ann']['V'].append(dict(n=name,t=4,hole=True,text=[[label]],tol=0))
    policy['items']['V']['ann'][name]=dict(kind=4,dimension=dict(hole=True,type=6),
                                           targets=[target],text=[[label]])


def add_pitch(case,r=28.,center=(7.,-3.,0.),text='<MOD-DIAM>56'):
    target=['sketch',1,True,None,None,list(center),r]
    case[2]['items']['V']['ann']['pitch']=dict(kind=4,dimension=dict(type=6),targets=[target],text=[[text]])


class BorePolicyTests(unittest.TestCase):
    def test_missing_and_existing_callouts_have_consistent_depths(self):
        for depth in (7.,14.):
            with self.subTest(depth=depth):
                case=drilling(thread_depth=depth)
                row,=[r for r in bp.compare(*case)['missing']if r['role']=='hole']
                add_label(case,label='5×M5↧7 均布')
                expected,=bp.compare(*case)['callouts']
                self.assertEqual(row['proposed'],expected['proposed'])
                self.assertIn('均布',row['proposed'])
                self.assertEqual('<HOLE-DEPTH>' in row['proposed'],depth<12)

    def test_missing_whole_group_and_independent_pitch_dimension(self):
        case=drilling()
        out=bp.compare(*case)
        self.assertEqual(out['summary']['native'],0)
        groups={row['role']:row for row in out['missing']}
        self.assertEqual(set(groups),{'hole','pitch'})
        self.assertCountEqual(groups['hole']['members'],range(10,15))
        self.assertEqual(groups['hole']['status'],'add')
        self.assertEqual(groups['pitch']['proposed'],'<MOD-DIAM>56')
        add_label(case)
        self.assertEqual([r['role']for r in bp.compare(*case)['missing']],['pitch'])
        add_pitch(case)
        result=bp.compare(*case)
        self.assertEqual(result['missing'],[])
        self.assertEqual(result['summary']['statuses'],{'keep':1})

    def test_physical_exit_on_blind_wizard_preserves_partial_thread(self):
        case=drilling()
        add_label(case,label='6×M5↧7\nΦ4.2↧15 均布')
        row,=bp.compare(*case)['callouts']
        self.assertEqual(row['calculated_thread_depth'],7.)
        self.assertIsNone(row['calculated_depth'])
        self.assertTrue({'through_depth','count'}<={v['code'] for v in row['issues']})
        self.assertEqual(row['proposed'],'5×M5<HOLE-DEPTH>7 均布')

    def test_thread_also_through_has_no_depth(self):
        case=drilling(thread_depth=14.)
        add_label(case,label='5×M5↧14\nΦ4.2↧15 均布')
        row,=bp.compare(*case)['callouts']
        self.assertIsNone(row['calculated_thread_depth'])
        self.assertIsNone(row['calculated_depth'])
        self.assertEqual(row['proposed'],'5×M5 均布')

    def test_true_blind_hole_keeps_both_depths(self):
        case=drilling(blind=True)
        add_label(case,label='5×M5 均布')
        row,=bp.compare(*case)['callouts']
        self.assertEqual((row['calculated_thread_depth'],row['calculated_depth']),(7.,10.))
        self.assertEqual(row['proposed'],'5×M5<HOLE-DEPTH>7\n<MOD-DIAM>4.2<HOLE-DEPTH>10 均布')

    def test_duplicate_or_conflicting_calls_not_confused(self):
        for second,expected in [('5×M5↧7 均布','same_holes'),('5×M5↧8 均布','conflict')]:
            case=drilling()
            add_label(case)
            add_label(case,label=second,name='other',edge=3)
            row,=bp.compare(*case)['duplicates']
            self.assertEqual(row['role'],expected)
            self.assertEqual(bool(row['remove']),expected=='same_holes')

    def test_pitch_findings_reach_audit_once(self):
        from drawing_review import audit_drawing
        for mode, status, count in (("missing", "add", 1), ("diameter", "keep", 0),
                                    ("radius", "radius_to_diameter", 1),
                                    ("duplicate", "duplicate", 1), ("other", "keep", 0)):
            with self.subTest(mode=mode):
                case = drilling()
                add_label(case)
                part, native, policy, page = case
                marks = policy["items"]["V"]["ann"]
                rows = native["A"]["ann"]["V"]

                def dimension(name, radius=False, center=(7., -3., 0.)):
                    label, kind = ("R28", 5) if radius else ("<MOD-DIAM>56", 6)
                    add_pitch(case, text=label, center=center)
                    marks[name] = marks.pop("pitch")
                    marks[name]["dimension"].update(type=kind, value=28 if radius else 56)
                    rows.append(dict(n=name, t=4, type=kind, hole=False, text=[[label]], tol=0, over=False))

                if mode != "missing":
                    dimension("D1", radius=mode == "radius")
                if mode == "duplicate":
                    dimension("D2")
                if mode == "other":
                    dimension("other_circle", center=(2., -3., 0.))
                    dimension("other_radius", radius=True, center=(14., -3., 0.))
                for name, mark in marks.items():
                    mark.update(view="V", name=name, visible=1)
                report = audit_drawing(dict(part=part, reference=native, policy=policy, geometry=[page]))
                self.assertFalse(report['scope']['whole_drawing'])
                self.assertIn('孔注与分布圆', report['scope']['checked'])
                self.assertEqual(report['sizes'], [])
                self.assertEqual(report["bores"]["pitch_circles"][0]["status"], status)
                self.assertEqual(len(report["issues"]), count)
                if count:
                    issue, = report["issues"]
                    self.assertEqual(issue["kind"], "missing" if mode == "missing" else "pitch")
                    self.assertEqual(issue["detail"]["status"], status)
                    self.assertEqual(issue["detail"]["proposed"], "<MOD-DIAM>56")
                    if mode == "duplicate":
                        self.assertCountEqual([m["name"] for m in issue["detail"]["source"]], ["D1", "D2"])

    def test_hidden_annotations_cannot_cover_or_duplicate_visible_work(self):
        from drawing_review import audit_drawing
        for hidden, missing in [('pitch', 'pitch'), ('tap', 'hole'), ('copy', None)]:
            with self.subTest(hidden=hidden):
                case = drilling()
                add_label(case, name='tap')
                add_pitch(case)
                part, native, policy, page = case
                marks = policy['items']['V']['ann']
                if hidden == 'copy':
                    marks['copy'] = dict(marks['pitch'])
                for name, mark in marks.items():
                    mark.update(name=name, view='V', visible=int(name != hidden))
                    if name != 'tap':
                        native['A']['ann']['V'].append(dict(n=name, t=4, hole=False, type=6,
                                                            text=mark['text']))
                report = audit_drawing(dict(part=part, reference=native, policy=policy, geometry=[page]))
                self.assertEqual([(i['kind'],i['detail']['role']) for i in report['issues']],
                                 [('missing', missing)] if missing else [])

    def test_projected_rim_metadata_is_not_the_model_center(self):
        case = drilling(count=7)
        page = case[3]
        side = deepcopy(page['views']['V'])
        side['mat'] = [0,0,1, 0,1,0, -1,0,0, 0,0,0,1]
        page['views']['side'] = side
        page['adj']['side'] = deepcopy(page['adj']['V'])
        page['geo']['side'] = deepcopy(page['geo']['V'])
        for edge in page['geo']['side'].values():
            x,y,z = edge[9]
            edge[2],edge[3],edge[6] = -z,y,x
            edge.extend(['projected', [[0,1], [0,0], tau]])
        report = bp.compare(*case)
        pitch, = report['pitch_circles']
        self.assertEqual(pitch['view'], 'V')
        self.assertEqual(len(pitch['entry_edges']), 7)

    def test_one_vacancy_needs_a_real_axis_and_does_not_make_an_extra_hole(self):
        from types import SimpleNamespace
        from turret_coverage import _rings
        from turret_hole_intent import ring_intent, uniform_on_ring

        def sample(slots, missing, axis=True, offset=0.):
            centers = {}
            holes = []
            normal = [0.,0.,1.]
            for i in range(slots):
                if i in missing:
                    continue
                a = .31 + tau*i/slots + (offset if i == 0 else 0.)
                p = [3.+37*cos(a),-2.+37*sin(a),16.]
                centers[i] = dict(entry=p)
                holes.append(dict(id=f'h{i}', axis=normal, center=p, plane=2, diameter=5.,
                                  wizard=i, feature=str(i), end_condition=1))
            land = dict(j=1, ft='land', props=[3.,-2.,0.,0.,0.,1.,14.],
                        code=[4002,0.,[-11.,-16.,0.,17.,12.,16.]])
            model = SimpleNamespace(holes=holes, faces={1:land} if axis else {}, wizard_faces=set(),
                                    features={h['feature']:'SketchHole' for h in holes})
            return list(ring_intent(dict(rings=_rings(model)))), centers

        for missing in (set(), {0}, {4}):
            rings, holes = sample(8, missing)
            ring, = rings
            self.assertEqual(set(ring['members']), set(holes))
            self.assertEqual(ring['diameter'], 74.)
            self.assertEqual('vacant_angle' in ring, bool(missing))
            self.assertEqual(uniform_on_ring(ring['members'], holes, rings), not missing)
        self.assertFalse(sample(8, {3}, axis=False)[0])
        self.assertFalse(sample(8, {3}, offset=.01)[0])
        self.assertFalse(sample(8, {3,5})[0])
        self.assertFalse(sample(4, set())[0])

    def test_actual_pitch_reference_required(self):
        for kwargs in [dict(r=29.),dict(center=(6.5,-3.,0.))]:
            case=drilling()
            add_pitch(case,**kwargs)
            row,=bp.compare(*case)['pitch_circles']
            self.assertEqual(row['status'],'add')
        case=drilling()
        add_pitch(case,text='R28')
        self.assertEqual(bp.compare(*case)['pitch_circles'][0]['status'],'radius_to_diameter')

    def test_section_or_stale_projection_not_a_surface_entry(self):
        for mode in ('section','depth','target'):
            case=drilling()
            if mode=='section':
                case[3]['views']['V']['type']=2
            elif mode=='depth':
                case[3]['geo']['V'][3][6]+=.2
            else:
                case[3]['adj']['V'][1][0]=1
            row,=[r for r in bp.compare(*case)['missing'] if r['role']=='hole']
            self.assertIsNone(row['proposed'])
            self.assertEqual(row['status'],'review')

    def test_renaming_and_reordering_features_keeps_measured_pattern(self):
        base=drilling()[0]
        other=deepcopy(base)
        other['faces']=dict(reversed(list(other['faces'].items())))
        for f in other['faces'].values():
            f['ft']='Z'+f['ft']
        other['wizards'][0]['feature']='Zgroup'
        other['wizards'][0]['codes'].reverse()
        self.assertEqual(analyze(base)['patterns'],analyze(other)['patterns'])

    def test_duplicate_view_or_conflicting_configuration_stops(self):
        case=drilling()
        with self.assertRaises(ValueError):
            bp.compare(*case,case[3])
        case[1]['A']['views']['V']['cfg']='other'
        with self.assertRaises(ValueError):
            bp.compare(*case)
