"""Independent, synthetic openings and two-stage profiles."""
from copy import deepcopy
from itertools import permutations
import unittest

from association_guard import AssociationError
from bore_actions import match_profiles
from solid_series import check,openings,suggestions,validate
from test_bore_actions import model


def series(kind='through',pts=((0.,0.),(23.,0.),(0.,25.),(23.,25.))):
    s,h,d,op=model(kind)
    d.G['F'].clear()
    d.A['F'].clear()
    ff={f['j']:f for f in s.faces}
    rows=[]
    for j,(x,y) in enumerate(pts,1):
        row=deepcopy(h)
        row['faces']=[]
        for v in row['stages']:
            key=10*j+v['face']
            f=deepcopy(ff[v['face']])
            f['props']=[x,y,*f['props'][2:]]
            f.update(j=key,ft='cut')
            ff[key]=f
            row['faces'].append(key)
            v['face']=key
        for which,index in (('entry',0),('other',-1)):
            u=row[which]
            u.update(face=row['faces'][index],center=[x,y,u['center'][2]])
        e=row['entry']
        dia=e['diameter']
        tip=[150+x+dia/2,150+y,22]
        d.G['F'][j]=[j,'c',150+x,150+y,dia,360.,22.,tip,tip,e['center']]
        d.A['F'][j]=[e['plane'],e['face']]
        rows.append(row)
    cmd=dict(kind='solid_bore',mode='counterbore' if len(h['faces'])>1 else 'plain',
             faces=[r['entry']['face'] for r in rows])
    return rows,ff,d,cmd


class TestSeries(unittest.TestCase):
    def test_rectangular_and_linear_sets(self):
        rows,f,d,a=series('stepped')
        for p in permutations(a['faces']):
            _,h,_=next(match_profiles(rows,[dict(a,faces=list(p))],int))
            self.assertEqual(h['entry']['center'],[0.,0.,22.])
            opts,plan=openings(h['series'],f,d)
            self.assertEqual(plan['kind'],3)
            self.assertEqual(set(plan['ix']),{1,2,3,4})
            self.assertEqual({q['member'] for q in opts},set(a['faces']))
        for pts in (((0.,0.),(24.,0.)),((0.,0.),(0.,19.),(0.,55.))):
            rows,f,d,a=series(pts=pts)
            self.assertEqual(len(openings(rows,f,d)[1]['ix']),len(pts))

    def test_suggestions_are_separate_from_permission(self):
        rows,f,d,a=series()
        s,=suggestions(rows,f,{i:str(i) for i in f})
        self.assertTrue(s['candidate_only'])
        self.assertEqual(s['grid'],[2,2])
        solo=dict(kind='solid_bore',mode='plain',face=a['faces'][1])
        _,one,_=next(match_profiles(rows,[solo],int))
        self.assertNotIn('series',one)
        with self.assertRaises(AssociationError):
            list(match_profiles(rows,[a,solo],int))
        with self.assertRaises(AssociationError):
            list(match_profiles(rows,[dict(a,face=a['faces'][1])],int))
        f[a['faces'][-1]]['ft']='different'
        self.assertFalse(suggestions(rows,f,{i:str(i) for i in f}))

    def test_never_merge_changed_depth_exit_or_entry_geometry(self):
        for change in ('depth','diameter','face','back','lost','missing','partial','dist','reverse'):
            rows,f,d,a=series('stepped')
            r=rows[-1]
            if change=='depth':r['stages'][0]['to_mm']+=.2
            if change=='diameter':r['stages'][1]['diameter']+=.05
            if change=='face':r['entry']['plane']=25
            if change=='back':r['entry']['normal']=[0,0,-1]
            if change=='lost':rows.pop()
            if change=='missing':d.G['F'].pop(4)
            if change=='partial':d.G['F'][4][5]=190.
            if change=='dist':d.G['F'][4][6]+=2.
            if change=='reverse':d.A['F'][4][1]=rows[0]['entry']['face']
            with self.assertRaises(AssociationError,msg=change):
                openings(rows,f,d)
        rows,f,d,a=series()
        rows[-1]['stages'][0]['to_mm']-=.7
        self.assertTrue(validate(rows))
        rows[-1]['stages'][0]['end']='flat'
        with self.assertRaises(AssociationError):validate(rows)

    def test_independent_opening_between_centers(self):
        rows,f,d,a=series()
        d.G['F'][99]=[99,'c',161.,150.,4.,360.,22.,[163.,150.,22.],[163.,150.,22.],[11.,0.,22.]]
        with self.assertRaisesRegex(AssociationError,'另有孔口'):openings(rows,f,d)
        d.G['F'][99][2]=150.
        self.assertEqual(len(openings(rows,f,d)[0]),4)

    def test_read_member_count_and_symbol_after_reopen(self):
        rows,f,d,a=series()
        by={r['entry']['face']:r for r in rows}
        receipt=dict(face=a['faces'][0],series=a['faces'],role='diameter')
        def verify(s):check(dict(text=[(s,),('<MOD-DIAM>',),('8',)]),receipt,by)
        verify('4-')
        for wrong in ('','5-','4','14-'):
            with self.assertRaises(AssociationError):verify(wrong)
        by.pop(a['faces'][1])
        with self.assertRaises(AssociationError):verify('4-')
