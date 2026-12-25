"""Invented flat faces, perpendicular sections and dimensional stacks."""
from types import SimpleNamespace as Obj
from copy import deepcopy
from unittest import TestCase,main
from association_guard import AssociationError
from control_space import allowance,rect,frame_mm
from plane_controls import candidates,receipt,verify,PlaneMark
from shop_actions import prepare,preflight
from shop_rules import face_key
from test_bore_actions import model,CANVAS


def setup():
    scan,h,data,op=model()
    scan.face_at=lambda j:Obj(GetClosestPointOn=lambda *v:v)
    h['section_diameter']=True
    top,bottom=scan.faces[:2]
    data.G['a'][45]=[45,'l',280,154,280,180,0,0,[0,4,0],[0,30,0]]
    data.A['a'][45]=[-2,-2]
    datum=dict(kind='datum',label='A',face=face_key(bottom))
    flat=dict(kind='gtol',feature='plane',face=face_key(top),frames=[['PARA','0.04','A']])
    axis=dict(kind='gtol',dimension='pilot',feature='axis',frames=[['PERP','D0.03','A']])
    bore=dict(op,id='pilot',spec=dict(fit='H7',limits=[0,.015]))
    return scan,h,data,[bore,datum,flat,axis]


def plan(scan,h,d,actions):
    items=prepare(d,scan,actions,limits=CANVAS,profiles=[h])
    preflight(d,scan,items)
    return items


class PlaneTests(TestCase):
    def test_from_confirmed_plane_to_real_section(self):
        s,h,d,ac=setup()
        dim,datum,face,axis=plan(s,h,d,ac)
        self.assertEqual((dim['axis'],dim['spec']['fit']),('v','H7'))
        self.assertIsInstance(face,PlaneMark)
        self.assertEqual((face['owner'],face['index'],face['view']),(0,17,'a'))
        self.assertEqual((datum['owner'],datum['index'],datum['view']),(1,45,'a'))
        self.assertLess(face['xy'][0],face['pick'][0])
        self.assertGreater(datum['xy'][0],datum['pick'][0])
        self.assertEqual(axis['view'],dim['view'])
        self.assertFalse(any('xy' in x or 'view' in x for x in ac))
        self.assertEqual(plan(s,h,d,ac),[dim,datum,face,axis])

    def test_cut_must_lie_on_actual_plane(self):
        for kind in ('hole','wrong_surface','depth','shift','non_section','parallel','missing','short','touch'):
            s,h,d,ac=setup()
            g=d.G['a'][17]
            if kind=='hole':s.face_at=lambda j:Obj(GetClosestPointOn=lambda x,y,z:(x+.001,y,z) if .015<y<.02 else (x,y,z))
            if kind=='wrong_surface':d.A['a'][17]=[1,-2]
            if kind=='depth':g[6]=1.
            if kind=='shift':g[8][-1]-=.5
            if kind=='non_section':d.views['a']['type']=7
            if kind=='parallel':s.faces[0]['props']=[1,0,0]
            if kind=='missing':del s.face_at
            if kind=='short':g[5]=155;g[9][1]=5
            if kind=='touch':s.faces.append(dict(s.faces[0],j=3))
            self.assertEqual(list(candidates(d,s,0)),[],kind)
        s,h,d,ac=setup()
        s.faces[0]['shop_stock']=True
        with self.assertRaises(AssociationError):plan(s,h,d,ac)

    def test_direct_neighbour_and_locked_view(self):
        s,h,d,ac=setup()
        del s.face_at
        d.A['a'][17]=[0,2]
        k,i,g,n,cut=next(candidates(d,s,0,'a'))
        self.assertEqual((k,i,n,cut),('a',17,(-1,0),False))
        self.assertEqual(list(candidates(d,s,0,'F')),[])

    def test_no_control_jump_to_wrong_alias_or_view(self):
        for bad in (dict(view='F'),dict(dimension='absent'),dict(edge={'faces':['key']}),
                    dict(feature='plane'),dict(frames=[['FLAT','0.02','']])):
            s,h,d,ac=setup()
            ac[-1].update(bad)
            with self.assertRaises(AssociationError):plan(s,h,d,ac)
        s,h,d,ac=setup()
        ac[2]['index']=17
        with self.assertRaises(AssociationError):plan(s,h,d,ac)

    def test_native_receipt_is_not_just_display_text(self):
        s,h,d,ac=setup()
        dim,datum,face,axis=plan(s,h,d,ac)
        p=receipt(face,'cut','p',g=d.G['a'][17])
        t=receipt(axis,'cut','t','size')
        a=receipt(datum,'cut','a',g=d.G['a'][45])
        def on_edge(r):
            return dict(kind=r['kind'],frames=r.get('frames'),tips=[r['tip']],
                        text=[['A',3.5]],targets=[['edge',r['shape']]])
        rows={('cut','p'):on_edge(p),('cut','a'):on_edge(a),('cut','size'):dict(kind=4),
              ('cut','t'):dict(kind=5,frames=t['frames'],targets=[['dimension','size']])}
        verify(rows,[a,p,t])
        for mutation in ('lost','drift','alias','frame','tip','label'):
            bad=deepcopy(rows)
            if mutation=='lost':bad.pop(('cut','size'))
            if mutation=='drift':bad['cut','p']['targets'][0][1][1][1]+=.1
            if mutation=='alias':bad['cut','t']['targets'][0][1]='some size'
            if mutation=='frame':bad['cut','t']['frames'][0]['diameter'][0]=False
            if mutation=='tip':bad['cut','p']['tips'][0][1]+=1
            if mutation=='label':bad['cut','a']['text'][0][0]='B'
            with self.assertRaises(AssociationError):verify(bad,[a,p,t])

    def test_in_batch_index_reads_native_list_once_and_compares_owner(self):
        from plane_controls import ControlIndex
        edge=object()
        datum=Obj(GetType=2,GetAttachedEntities3=(edge,),GetSpecificAnnotation=Obj(GetLabel='A'),
                  IsDangling=False)
        class View:
            GetName2='cut'
            reads=0
            @property
            def GetAnnotations(self):
                self.reads+=1
                return [datum]
        view=View()
        index=ControlIndex(lambda v:v)
        item=dict(kind='datum',label='A')
        for i in range(12):
            self.assertIs(index.match(view,edge,item)[0],datum)
            self.assertIsNone(index.match(view,object(),item)[0])
        self.assertEqual(view.reads,1)
        new=Obj(GetType=2,GetAttachedEntities3=(edge,),GetSpecificAnnotation=Obj(GetLabel='B'),
                IsDangling=False)
        item['label']='B'
        hit,entry=index.match(view,edge,item)
        self.assertIsNone(hit)
        index.add(entry,new)
        self.assertIs(index.match(view,edge,item)[0],new)
        index.add(entry,new)
        with self.assertRaises(AssociationError):index.match(view,edge,item)

    def test_existing_modifier_on_same_feature_cannot_be_silently_doubled(self):
        from types import SimpleNamespace as Obj
        from plane_controls import ControlIndex
        from geometric_frames import write,normalize
        from test_geometric_frames import NativeFrame,call
        gt=NativeFrame()
        write(gt,normalize(['POSI','D0.15 M','ABC'],'axis'),call)
        attachment=object()
        old=Obj(GetType=5,GetSpecificAnnotation=gt,GetAttachedEntities3=(attachment,),IsDangling=False)
        view=Obj(GetName2='a',GetAnnotations=[old])
        req=dict(kind='gtol',frames=['POSI','D0.15','ABC'])
        reg=ControlIndex(call)
        self.assertIsNone(reg.match(view,object(),req)[0])
        with self.assertRaises(AssociationError):reg.match(view,attachment,req)
        self.assertIs(old,reg.match(view,attachment,dict(req,frames=['POSI','D0.15 M','ABC']))[0])

    def test_finish_follows_confirmed_section_mark(self):
        from turret_native import _finish_rows
        from turret_surfaces import analyze_surfaces
        s,h,d,ac=setup()
        edge=object()
        raw={'a':[dict(n='support',t=2,text=[['A',280,165,0,3.5,0]],p=[282.,165.,0])]}
        objects={'a':{'support':Obj(IsDangling=False,GetAttachedEntities3=[edge])}}
        def plan(edge_map):
            rows=_finish_rows(raw,{'a':edge_map},objects,None)
            return analyze_surfaces(d.G,d.A,s.faces,d.views,rows,{},requirements={1:'6.3'},limits=CANVAS)
        a=plan({45:edge})
        self.assertEqual(a['datums'][0]['face'],1)
        self.assertEqual(a['coverage']['planned'],[1])
        self.assertTrue(a['additions'][0]['section_trace'])
        self.assertFalse(plan({45:object()})['additions'])
        self.assertFalse(plan({45:edge,46:edge})['additions'])

    def test_budget_includes_fit_deviations_and_stacked_frames(self):
        s,h,d,ac=setup()
        footprint=allowance(20,ac[0]['spec'],'<MOD-DIAM>',[ac[-1]])
        half,above,below=footprint
        self.assertGreater(half,15.)
        self.assertGreater(above,8.)
        self.assertGreater(below,7.)
        self.assertEqual(rect(1,30,15,footprint),(15-above,30-half,15+below,30+half))
        w,h=frame_mm([['PARA','0.02','A1-A2'],['FLAT','0.01',[]]])
        self.assertEqual(h,14.)
        self.assertGreater(w,31.)


if __name__=='__main__':main()
