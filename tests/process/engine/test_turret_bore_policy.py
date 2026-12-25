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
