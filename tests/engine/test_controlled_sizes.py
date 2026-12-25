import json
from copy import deepcopy
from unittest import TestCase
from association_guard import AssociationError
from controlled_sizes import limits,register,verify,boundaries,member_for
from dimension_evidence import check
from test_turning import blank
from test_bore_actions import model
from shop_actions import prepare,preflight
from turning import turned_axis


class ApprovedControls(TestCase):
    def test_signed_fit_after_rebuild(self):
        spec=dict(fit='H7',limits=[0.,.021])
        request=limits(dict(axis='d',spec=spec,value=24.))
        entries=[]
        register(entries,request,'face','D1')
        register(entries,request,'face','D1')
        self.assertEqual(len(entries),1)
        tol=dict(type=8,fit=['H7',''],low=0.,high=.000021,follow=True)
        dim=dict(type=6,value=.024,par=False,tolerance=tol)
        def probe(d):
            verify({('face','D1'):dict(kind=4,dimension=d)},entries)
        probe(dim)
        for t in (dict(high=.000015),dict(low=-.000001),dict(type=2),
                  dict(fit=['','h7']),dict(follow=False)):
            with self.assertRaises(AssociationError):probe(dict(dim,tolerance=dict(tol,**t)))
        with self.assertRaises(AssociationError):probe(dict(dim,par=True))
        with self.assertRaises(AssociationError):register(entries,dict(request,par=True),'face','D1')
        with self.assertRaises(AssociationError):verify({},entries)
        self.assertIsNone(limits(dict(axis='h',spec=dict(middle=True))))
        self.assertIsNone(limits(dict(spec=dict(precision=2))))

    def test_reference_and_basic_are_distinct(self):
        for spec,par,code in [(dict(tol=1),False,1),(dict(reference=True),True,0)]:
            req=limits(dict(axis='h',value=70.,spec=spec))
            link=[dict(req,binding=['K','D3'])]
            row=dict(kind=4,dimension=dict(type=2,value=.070,par=par,tolerance=dict(type=code)))
            verify({('K','D3'):row},link)
            row['dimension']['par']=not par
            with self.assertRaises(AssociationError):verify({('K','D3'):row},link)
        q=limits(dict(axis='v',value=17,spec=dict(tol=4,limits=[0,.04])))
        self.assertEqual(q['low'],-.04)

    def test_from_independent_and_tagged_rows(self):
        b=dict(id='x',kind='material',member='shaft',size_range=[11.98,12.],
               uniform_diameter=11.99,zone_error=.045)
        fc=['PERP','D0.04 M',['A']]
        r=check(dict(b,frame=fc))
        self.assertEqual(r['expected']['virtual_size'],12.04)
        self.assertEqual(r['expected']['margin'],.005)
        independent=check(dict(b,frame=['STRAIGHT','D0.04',[]]))
        self.assertNotIn('virtual_size',independent['expected'])
        self.assertEqual(independent['issues'],['exceeds_diametral_allowance'])
        for kw in (dict(frame=fc,tolerance=.1),dict(frame=fc,condition='MMR'),
                   dict(frame=['STRAIGHT','.04',[]]),dict(frame=[fc,fc]),
                   dict(frame=['PERP','D.04/12',['A']]),dict(frame=['FLAT','.1',[]])):
            with self.assertRaises(ValueError):check(dict(b,**kw))

    def test_two_controls_and_explicit_section_owner(self):
        data,scan,jobs,planes=blank()
        parent=dict(jobs[0],id='j',spec=dict(tol=2,limits=[-.02,0.]))
        items=prepare(data,scan,[parent])
        frames=[['PERP','D0.04 M',['T']],['STRAIGHT','D0.015 M',[]]]
        items.append(dict(kind='gtol',feature='axis',view='L',dimension='j',frames=frames,xy=[95,182]))
        plan={}
        preflight(data,scan,items,size_plan=plan)
        a,b=json.loads(json.dumps(plan[0]['material']))
        self.assertEqual(a['expected']['virtual_size'],24.04)
        self.assertEqual(b['expected']['virtual_size'],24.015)
        self.assertEqual(b['expected']['max_allowance'],.035)
        self.assertEqual(a['size_range'],[23.98,24.])
        proof=dict(role='section_diameter',faces=[5,5])
        faces={i:f for i,f in enumerate(scan.faces)}
        self.assertEqual(member_for(proof,faces),'shaft')
        faces[5]['rev']=True
        self.assertEqual(member_for(proof,faces),'hole')
        with self.assertRaises(AssociationError):member_for(dict(proof,faces=[4,5]),faces)
        with self.assertRaises(ValueError):
            boundaries(items[0],'hole',[['PERP','D30 M',['T']]])

    def test_with_hole_fit_in_actual_plan(self):
        scan,h,data,job=model()
        job.update(id='b',spec=dict(fit='H7',limits=[0.,.015]))
        rows=prepare(data,scan,[job],profiles=[h])
        rows.append(dict(kind='gtol',view=rows[0]['view'],feature='axis',dimension='b',
                         frames=['POSI','D0.025 M','ABC'],xy=[67.,90.]))
        plan={}
        preflight(data,scan,rows,size_plan=plan)
        m,=plan[0]['material']
        self.assertEqual(m['member'],'hole')
        self.assertEqual(m['expected']['virtual_size'],7.975)

    def test_axis_is_not_a_datum_and_requires_complete_coaxial_walls(self):
        data,scan,*_=blank()
        q=turned_axis(scan.faces)
        self.assertEqual(q['axis'],2)
        self.assertEqual(q['outer'],[4,5,6])
        self.assertNotIn('datum',q)
        for key,values in [(0,dict(props=[1,0,0])),(4,dict(rev=None))]:
            faces=deepcopy(scan.faces)
            faces[key].update(values)
            self.assertIsNone(turned_axis(faces))
        moved=deepcopy(scan.faces)
        moved[4]['props'][0]=1
        for j in (0,3):moved[4]['code'][2][j]+=1
        self.assertIsNone(turned_axis(moved))
        broken=deepcopy(scan.faces)
        broken[5]['code'][1]*=.7
        self.assertIsNone(turned_axis(broken))
