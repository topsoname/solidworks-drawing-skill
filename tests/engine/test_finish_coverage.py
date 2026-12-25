"""Count actual faces, never infer completion from symbol count or plans."""
from copy import deepcopy
from types import SimpleNamespace as NS
import unittest

from test_turret_surfaces import variant
from turret_native import _finish_rows
from turret_surfaces import analyze_surfaces


def pair():
    args=variant(88,1,[255]*3,(320,118))
    for f in args[2]:
        f.update(shop_uses=['finish'],shop_machined=True,shop_stock=False,shop_important=True)
    return args


def stepped():
    geo,adj,faces,views,rows,refs=pair()
    for key,face,y in [(95,31,30.),(96,32,58.)]:
        f=deepcopy(faces[1])
        f['j']=face
        f['code'][2][1]=y
        f['code'][2][4]=y+15
        faces.append(f)
        geo['section'][key]=[key,'l',320.,118+y,320.,133+y,30.,30.,[0.,y,30.],[0.,y+15,30.]]
        adj['section'][key]=[face]
    return geo,adj,faces,views,rows,refs


class Finishes(unittest.TestCase):
    def test_partial_readback_keeps_priority_and_adds_only_missing(self):
        data=pair()
        pre=analyze_surfaces(*data,requirements={823:'0.80',117:1.6})
        self.assertEqual(pre['important'],[117,823])
        self.assertEqual(pre['coverage']['verified'],[823])
        self.assertEqual(pre['coverage']['outstanding'],[117])
        self.assertEqual(pre['coverage']['planned'],[117])
        item,=pre['additions']
        mark=deepcopy(data[4]['left'][0])
        mark.update(n='side',targets=[item['edge']],p=[*item['xy'],0])
        mark['text'][0][0]='1.6'
        data[4][item['view']].append(mark)
        post=analyze_surfaces(*data,requirements={823:.8,117:1.6})
        self.assertEqual(post['coverage']['outstanding'],[])
        self.assertFalse(post['additions'])

    def test_no_automatic_finish_on_stock(self):
        data=pair()
        data[2][0].update(shop_stock=True,shop_machined=False,shop_important=False)
        out=analyze_surfaces(*data,requirements={117:1.6})
        self.assertEqual(out['coverage']['unplanned'],[117])
        self.assertFalse(out['additions'])
        self.assertIn('stock_finish_conflict',{r['reason'] for r in out['review']})

    def test_different_class_or_grade_means_separate_surfaces(self):
        for change in ('shop_important','ft','grade'):
            with self.subTest(change=change):
                args=stepped()
                args[4]['left'].clear()
                req={31:.8,32:'0.80'}
                if change=='grade':req[32]=1.6
                else:args[2][-1][change]=False if change=='shop_important' else 'ground'
                result=analyze_surfaces(*args,requirements=req)
                self.assertEqual(len(result['additions']),2)
                self.assertTrue(all(len(r['faces'])==1 for r in result['additions']))

    def test_group_uses_view_showing_every_member(self):
        args=stepped()
        args[4]['left'].clear()
        req={823:.8,31:'0.80',32:.8}
        result=analyze_surfaces(*args,requirements=req)
        addition,=result['additions']
        self.assertEqual(set(addition['faces']),set(req))
        self.assertEqual(addition['view'],'section')
        self.assertFalse(result['coverage']['verified'])
        args[4]['section'].append(dict(n='shared',t=7,p=[*addition['xy'],0],kind=1,
            cnt=1,targets=[addition['edge']],text=[['0.8',335,90,0,3.5,0]]))
        result=analyze_surfaces(*args,requirements=req)
        self.assertEqual(result['coverage']['verified'],sorted(req))
        self.assertFalse(result['additions'])

    def test_common_plane_wrong_view_not_verified(self):
        args=stepped()
        args[4]['section'].clear()
        out=analyze_surfaces(*args,requirements={823:.8,31:.8})
        self.assertEqual(out['coverage']['verified'],[823])
        self.assertEqual(out['coverage']['planned'],[31])

    def test_mismatch_or_duplicate_not_verified(self):
        for key in ['grade','duplicate','dangling','complex']:
            args=pair()
            mark=args[4]['left'][0]
            if key=='grade':mark['text'][0][0]='0.4'
            if key=='duplicate':args[4]['left'].append(dict(mark,n='other'))
            if key=='dangling':mark['ref']=True
            if key=='complex':mark['text'].append(['M',50,33,0,3.5,0])
            result=analyze_surfaces(*args,requirements={823:.8})
            self.assertEqual(result['coverage']['unplanned'],[823])
            self.assertFalse(result['additions'])

    def test_native_target_is_per_view_and_read_only(self):
        edge=object()
        original={'a':[dict(n='sf',t=7)],'b':[dict(n='sf',t=7)]}
        native=NS(GetAttachedEntities3=[edge],GetSpecificAnnotation=NS(GetSymbolType=1,
                GetDirectionOfLay=0,GetSymbolAllAround=False,GetSymbolSurfaceTexture=-1,
                Grinding=False,GOSTNotation=False,GetText=lambda i:'0.8' if i==5 else ''),IsDangling=False)
        by_view={k:{'sf':native}for k in original}
        hits=_finish_rows(original,{'a':{1:edge},'b':{8:edge}},by_view,lambda e:-1)
        self.assertEqual(hits['a'][0]['targets'],[1])
        self.assertEqual(hits['b'][0]['targets'],[8])
        self.assertNotIn('targets',original['a'][0])
        stale=_finish_rows(original,{'a':{1:edge,2:edge},'b':{}},by_view,lambda e:-1)
        self.assertEqual(stale['a'][0]['targets'],[None])
        self.assertEqual(stale['b'][0]['targets'],[None])
