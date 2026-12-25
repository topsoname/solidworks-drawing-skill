from copy import deepcopy
from itertools import permutations
from math import pi
from types import SimpleNamespace as NS
import unittest

from test_slot_features import piece,face_target
from association_guard import AssociationError
from shop_rules import face_key
import shop_actions
import slot_features as sf
import slot_sizes as slots
import bore_actions


def fixture(**opts):
    data,ff,b=piece(**opts)
    data.views['F']['outline']=[50.,138.,310.,330.]
    scan=NS(faces=list(ff.values()),bores=b)
    return data,scan,ff


def pair(offset=(61.,0.,0.)):
    data,scan,ff=fixture()
    # A second, independent hole on the same supporting land.
    for i in (1,2):ff[i]['code'][2][3]+=offset[0]
    def shifted(p):return [x+y for x,y in zip(p,offset)]
    def plane(p):return [x+.5*y for x,y in zip(p,offset)]
    def tag(i):return i if i in (1,2) else i+100
    for j in (4,5,7,8):
        f=deepcopy(ff[j])
        f['j']=tag(j)
        b=f['code'][2]
        f['code'][2]=shifted(b[:3])+shifted(b[3:])
        if len(f['props'])==7:f['props'][:3]=shifted(f['props'][:3])
        ff[f['j']]=f
        scan.faces.append(f)
    for key in ('5','7'):
        scan.bores[str(tag(int(key)))]=[[tag(i) for i in e] for e in scan.bores[key]]
    for j,g in list(data.G['F'].items()):
        if g[1]=='l':
            a,b=shifted(g[8]),shifted(g[9])
            aa,bb=plane(g[2:4]+[g[6]]),plane(g[4:6]+[g[7]])
            r=[tag(j),'l',*aa[:2],*bb[:2],aa[2],bb[2],a,b]
        else:
            c=plane(g[2:4]+[g[6]])
            r=[tag(j),'c',*c[:2],g[4],g[5],c[2],plane(g[7]),plane(g[8]),shifted(g[9])]
        data.G['F'][tag(j)]=r
        data.A['F'][tag(j)]=[tag(i) for i in data.A['F'][j]]
    return data,scan,ff


def chain(ff,mode,**kw):
    return dict(kind='slot',measure=mode,ends=[face_key(ff[i]) for i in (7,5)],**kw)


def records(data,ff,r):
    t=r['proof']
    def edge(i):
        g=data.G['F'][i]
        source=[face_target(ff[f]) for f in data.A['F'][i]]
        if g[1]=='l':return ['edge',['line',*g[8:10]],source]
        m,=[m for m in t['refs'] if m['xyz']==g[9]]
        return ['edge',['circle',g[9],[0,0,1],4.5,pi,*m['tangents']],source]
    targets=[edge(i) for i in r['ids'][::-1]]
    arc={'overall':[3,3],'arc_pitch':[1,1],'end_pitch':[1,1]}.get(t['measure'],[0,0])
    if t['measure']=='pitch':
        targets=[['sketch_point',[(x+y)*.5 for x,y in zip(*p[1][1:3])],p] for p in targets]
    text=str(t['count'])+'-' if t['count']>1 else ''
    return dict(kind=4,targets=targets,dimension=dict(type=2,axis=r['axis'],value=r['value']*.001,
                fields=[text,'','',''],arc=arc,hole=False))



def independent(offset=(61.,0.,0.),opposed=False):
    data,scan,ff=pair(offset)
    for j in (5 if opposed else 7,107):
        scan.bores.pop(str(j))
        scan.faces.remove(ff.pop(j))
        data.G['F'].pop(j)
        data.A['F'].pop(j)
    ends=[face_key(ff[j])for j in (7 if opposed else 5,105)]
    actions=[dict(kind='slot',measure='width',ends=ends[:1],same_operation=[ends[1:]]),
             dict(kind='slot',measure='end_pitch',ends=ends)]
    return data,scan,ff,actions


class SeparateRoundedEnds(unittest.TestCase):
    def test_spacing_and_combined_width_with_independent_mouths(self):
        for opposed,spacing in [(False,61.),(True,34.)]:
            data,scan,ff,actions=independent(opposed=opposed)
            prepared=shop_actions.prepare(data,scan,actions)
            self.assertEqual([(r['axis'],r['value'],r['proof']['count'])for r in prepared],
                             [('v',9.,2),('h',spacing,1)])
            shop_actions.preflight(data,scan,prepared)
            for r in prepared:
                proof=r['proof']
                rec=records(data,ff,r)
                slots.readback(rec,proof)
                if proof['measure']=='end_pitch':
                    rec['dimension']['arc']=[3,3]
                    with self.assertRaises(AssociationError):slots.readback(rec,proof)
            self.assertEqual(len(slots.preferred(data,scan,actions)),2)

    def test_no_false_obround_or_hidden_end(self):
        data,scan,ff,actions=independent()
        for mode in ('width','overall','arc_pitch','pitch'):
            with self.assertRaises(AssociationError):
                slots.plan(data,scan,[dict(actions[1],measure=mode)])
        with self.assertRaises(AssociationError):slots.plan(data,scan,[actions[1]]*2)
        data.G['F'].pop(105)
        with self.assertRaises(AssociationError):slots.plan(data,scan,actions)

    def test_offset_and_mixed_slots(self):
        data,scan,ff,actions=independent((61.,3.,0.))
        with self.assertRaises(AssociationError):slots.plan(data,scan,actions)
        data,scan,ff=pair()
        with self.assertRaises(AssociationError):
            slots.plan(data,scan,[dict(kind='slot',measure='end_pitch',
                                       ends=[face_key(ff[k]) for k in (5,105)])])


class NativeSlotDimensions(unittest.TestCase):
    def test_rotated_and_reordered_geometry(self):
        for n,axes in enumerate(permutations((0,1,2))):
            data,scan,ff=fixture(scale=.5+n/4,axes=axes,rot=.14*n,through=bool(n%2))
            acts=[chain(ff,q) for q in ('overall','width')]
            actions=shop_actions.prepare(data,scan,acts)
            self.assertEqual([r['value'] for r in actions],[36.,9.])
            self.assertEqual([r['axis'] for r in actions],['h','v'])
            shop_actions.preflight(data,scan,actions)
            for i,r in enumerate(actions):
                proof=dict(r['proof'],binding=['F',str(i)])
                rec=records(data,ff,r)
                bore_actions.readback({('F',str(i)):rec},[proof],[])
                changed=deepcopy(rec)
                changed['targets'][0][2][0][3][1]+=.1
                with self.assertRaises(AssociationError):slots.readback(changed,proof)
            self.assertEqual(slots.preferred(data,scan,acts),{(5,7):('F',2)})

    def test_arc_conditions_and_overdefinition(self):
        data,scan,ff=fixture()
        acts=[chain(ff,q) for q in ('width','overall','arc_pitch')]
        with self.assertRaises(AssociationError):slots.plan(data,scan,acts)
        acts[-1]['spec']=dict(reference=True)
        p=slots.plan(data,scan,acts)
        self.assertEqual(p[-1]['value'],27.)
        for r in p[1:]:
            rec=records(data,ff,r)
            rec['dimension']['arc'][1]=2
            with self.assertRaises(AssociationError):slots.readback(rec,r['proof'])
        with self.assertRaises(AssociationError):slots.plan(data,scan,[dict(acts[1],value=27.)])
        with self.assertRaises(AssociationError):slots.plan(data,scan,[dict(acts[1],view='s')])

    def test_multiple_slots_with_actual_midpoint_sources(self):
        data,scan,ff=pair()
        other=[face_key(ff[i]) for i in (105,107)]
        acts=[chain(ff,z,same_operation=[other]) for z in ('width','overall')]
        acts.append(chain(ff,'pitch',other=other))
        p=shop_actions.prepare(data,scan,acts)
        shop_actions.preflight(data,scan,p)
        self.assertEqual([q['value'] for q in p],[9.,36.,61.])
        self.assertEqual([q['proof']['count'] for q in p],[2,2,1])
        for q in p:slots.readback(records(data,ff,q),q['proof'])
        check=p[-1]['proof']
        rec=records(data,ff,p[-1])
        missing=deepcopy(rec)
        missing['targets'][0].pop()
        with self.assertRaises(AssociationError):slots.readback(missing,check)
        rec['targets'][0][2]=rec['targets'][1][2]
        with self.assertRaises(AssociationError):slots.readback(rec,check)
        rec=records(data,ff,p[0])
        rec['dimension']['fields'][0]=''
        with self.assertRaises(AssociationError):slots.readback(rec,p[0]['proof'])

    def test_fail_closed_on_mixed_features_or_projected_pitch(self):
        for offset in [(47.,3.,0.),(64.,0.,3.)]:
            data,scan,ff=pair(offset)
            op=chain(ff,'pitch',other=[face_key(ff[i]) for i in (105,107)])
            with self.assertRaises(AssociationError):slots.plan(data,scan,[op])
        data,scan,ff=pair()
        for op in [dict(chain(ff,'overall'),ends=[face_key(ff[i]) for i in (5,107)]),
                   chain(ff,'width',same_operation=[[face_key(ff[i]) for i in (5,7)]]),
                   chain(ff,'pitch',other=[5,7]),chain(ff,'overall',prefix='2-'),
                   chain(ff,'width',xy=[100,200])]:
            with self.assertRaises(AssociationError):slots.plan(data,scan,[op])
        ff[4]['shop_stock']=True
        with self.assertRaises(AssociationError):slots.plan(data,scan,[chain(ff,'width')])

    def test_width_fit_only_and_duplicate_span(self):
        data,scan,ff=fixture()
        tol=dict(standard='GB/T 1800.2-2020',fit='H7')
        actions=[chain(ff,'width',spec=tol)]
        row,=slots.plan(data,scan,actions)
        self.assertEqual(row['spec']['fit'],'H7')
        with self.assertRaises(ValueError):slots.plan(data,scan,[chain(ff,'overall',spec=tol)])
        actions.append(dict(kind='span',mode='gap',faces=[face_key(ff[i]) for i in (4,8)]))
        items=shop_actions.prepare(data,scan,actions)
        with self.assertRaises(AssociationError):shop_actions.preflight(data,scan,items)

    def test_move_outer_only_if_automatically_placed(self):
        data,scan,ff=pair()
        other=[face_key(ff[i])for i in (105,107)]
        acts=[chain(ff,z,same_operation=[other]) for z in ('width','overall')]
        acts.append(chain(ff,'pitch',other=other))
        # Deliberately large native outline and one existing outer line.
        from turret_chains import _projection,_extent
        box=_projection(data.views['F'],_extent(ff))['box']
        lane=box[1]-10
        overall=dict(view='F',role='overall',axis='h',xy=[168.,lane])
        work=dict(chains=[overall])
        rows,preferred=slots.prepare_native(data,scan,acts,work,[0,0,500,500],[])
        self.assertEqual(len(preferred),2)
        self.assertEqual(overall['xy'][1],lane-9.)
        self.assertEqual(rows[1]['xy'][1],lane)
        self.assertLess(rows[0]['xy'][0],box[0])
        self.assertEqual(rows[0]['xy'][0],box[0]-10)
        self.assertNotEqual(rows[0]['proof']['ends'][0],rows[1]['proof']['ends'][0])
        self.assertEqual(rows[2]['xy'][1],box[3]+10)
        # The dimension cannot be moved onto another view or markup.
        overall['xy'][1]=lane
        s,refs=slots.prepare_native(data,scan,acts,work,[0,0,500,500],[(160,lane-12,164,lane-6)])
        self.assertEqual(overall['xy'][1],lane)
        self.assertEqual(preferred,refs)
        self.assertTrue(all(abs(r['xy'][1]-lane)>6 for r in s if r['axis']=='h'))
