"""A radial arrangement and a process group need independent evidence."""
from copy import deepcopy
from math import cos, sin, pi, dist, tau, radians
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from bore_pitch import suggestions,validate,verify_anchor
from shop_rules import face_key
from shop_actions import prepare,preflight
from test_solid_series import series


def modeled(n=4,phase=0.):
    pts=[(30*cos(phase+tau*i/n),30*sin(phase+tau*i/n)) for i in range(n)]
    h,f,d,a=series(pts=pts)
    for row in h:
        x,y,z=row['entry']['center']
        f[row['entry']['face']]['code'][2]=[x-4,y-4,0,x+4,y+4,z]
    k=2
    w=f[k]
    w['props']=[0.,0.,0.,0.,0.,-1000.,12.]
    w['code'][1:]=[tau*12*22,[-12,-12,0,12,12,22]]
    d.G['F'][0]=[0,'c',150,150,24,360.,22.,[162,150,22],[162,150,22],[0,0,22]]
    d.A['F'][0]=[0,k]
    keys={j:face_key(t) for j,t in f.items()}
    op=dict(a,faces=[keys[i] for i in a['faces']],pitch_circle=dict(axis=keys[k]))
    return h,f,d,op


def cases(n=4,phase=0):
    h,f,d,a=modeled(n,phase)
    return prepare(d,NS(faces=list(f.values())),[a],profiles=h,limits=(15,10,345,310))[0]


class BoltCircles(unittest.TestCase):
    def test_general_clocking_and_native_group(self):
        for count in (3,4,5,6,7,8,12):
            for phase in (0.,radians(17)):
                item=cases(count,phase)
                self.assertEqual((item['axis'],item['value']),('d',8.))
                mark=item['native_group']
                self.assertEqual(mark['kind'],4)
                self.assertEqual(len(mark['ix']),count)
                self.assertEqual(mark['diameter'],60.)
                self.assertEqual(mark['center'],[150.,150.])
                self.assertEqual(len(mark['clocking']),int(phase!=0.))
                self.assertTrue(item['proof']['uniform_tag'])
                self.assertGreater(dist(mark['pattern']['xy'],item['xy']),5.)
                self.assertEqual(set(mark['ix']),set(range(1,count+1)))

    def test_same_diameter_different_pcd_and_other_operations(self):
        h,f,d,a=modeled()
        more,_,_,_=modeled(6,radians(11))
        for item in more:
            for end in (item['entry'],item['other']):
                end['face']+=100
                end['center'][0]*=1.5
                end['center'][1]*=1.5
        keys={i:str(i) for i in list(f)+[row['entry']['face'] for row in more]}
        rings=suggestions(h+more,f,keys)
        self.assertEqual(sorted((r['count'],r['pitch_diameter']) for r in rings),[(4,60.),(6,90.)])
        self.assertTrue(all(r['axis_faces']==['2'] for r in rings))
        # A different operation can occupy a gap in this same circle.
        extra=deepcopy(h[0])
        extra['entry'].update(diameter=3.,center=[21.2132034,21.2132034,22.],face=999)
        extra['stages'][0]['diameter']=3.
        self.assertEqual(validate(h,h+[extra])['diameter'],60.)

    def test_ambiguous_or_incomplete_sets(self):
        for flag in ('spacing','one_out','missing','subset','layer','mouth','wrong_radius','axis','support','hidden'):
            h,f,d,a=modeled(6)
            if flag=='spacing':h[0]['entry']['center']=[30*cos(.005),30*sin(.005),22.]
            if flag=='one_out':h[2]['entry']['center'][0]+=.1
            if flag=='missing':a['faces'].pop()
            if flag=='subset':a['faces']=a['faces'][::2]
            if flag=='layer':h[2]['stages'][0]['end']='flat'
            if flag=='mouth':h[0]['entry']['center'][2]-=.05
            if flag=='wrong_radius':a['pitch_circle']['diameter']=30.
            if flag=='axis':a['pitch_circle']['axis']=a['faces'][0]
            if flag=='support':d.G['F'].pop(0)
            if flag=='hidden':d.G['F'].pop(4)
            with self.assertRaises(AssociationError,msg=flag):
                prepare(d,NS(faces=list(f.values())),[a],profiles=h)

    def test_visible_circle_is_not_a_datum_by_itself(self):
        h,f,d,a=modeled()
        measured=validate(h,h)
        f[2]['props'][0]=.2
        with self.assertRaises(AssociationError):verify_anchor(measured,f[2])
        self.assertFalse(suggestions(h,f,{i:str(i) for i in f}))

    def test_interleaved_processes_or_concentric_rows(self):
        for radius in (30.,45.):
            h,f,d,a=modeled()
            other=dict(a,faces=[])
            for j in range(4):
                i=j+5
                angle=(j+.5)*pi*.5
                x,y=radius*cos(angle),radius*sin(angle)
                w=deepcopy(f[h[0]['entry']['face']])
                w.update(j=10*i+2,props=[x,y,22.,0.,0.,-1000.,2.])
                w['code'][1:]=[tau*2*22,[x-2,y-2,0,x+2,y+2,22]]
                key=w['j']
                f[key]=w
                row=deepcopy(h[0])
                for e in (row['entry'],row['other']):
                    e.update(face=key,diameter=4.)
                    e['center'][:2]=x,y
                row['stages'][0].update(face=key,diameter=4.)
                row['faces']=[key]
                h.append(row)
                tip=[152+x,150+y,22]
                d.G['F'][i]=[i,'c',150+x,150+y,4,360.,22.,tip,tip,[x,y,22.]]
                d.A['F'][i]=[0,key]
                other['faces'].append(face_key(w))
            for order in ([other,a],[a,other]):
                jobs=prepare(d,NS(faces=list(f.values())),order,profiles=h,limits=(10,10,355,320))
                marks=[j['native_group'] for j in jobs if j.get('native_group')]
                self.assertEqual(sorted(len(j['proof']['series']) for j in jobs),[4,4])
                self.assertEqual(sorted(j['value'] for j in jobs),[4.,8.])
                self.assertEqual(sorted(m['connect'] for m in marks),[10] if radius==30. else [2,10])
                self.assertEqual(sum(len(m['clocking']) for m in marks),1)
                self.assertEqual(sum(len(m['members']) for m in marks),8)
                self.assertAlmostEqual(next(s for m in marks for s in m['clocking'])['span'],pi/4)

    def test_tip_on_pitch_line_in_clear_gap(self):
        from pitch_native import verify_tip
        mark=cases()['native_group']
        def check(x,y):
            verify_tip(mark,dict(lines=[[[205.,191.],[191.,191.]],[[x,y],[191.,191.]]]),1.)
        check(150+30/2**.5,150+30/2**.5)
        for p in ((180.,150.),(154.,150.),(155.,155.)):
            with self.assertRaises(AssociationError):check(*p)

    def test_projected_precision_without_snapping_to_nominals(self):
        for d_expected in (60.,60.0012,60.5):
            pts=[(d_expected*.5*cos(.19+tau*i/7),d_expected*.5*sin(.19+tau*i/7)) for i in range(7)]
            h,f,d,a=modeled(7,.19)
            for i,(x,y) in enumerate(pts,1):
                g=d.G['F'][i]
                g[2:4]=[round(150+x,6),round(150+y,6)]
                g[7][:2]=[round(154+x,6),round(150+y,6)]
                g[9][:2]=[round(x,4),round(y,4)]
                w=f[h[i-1]['entry']['face']]
                w['props'][:2]=g[9][:2]
                w['code'][2]=[x-4,y-4,0,x+4,y+4,22]
                h[i-1]['other']['center'][:2]=g[9][:2]
            a['faces']=[face_key(f[r['entry']['face']]) for r in h]
            job,=prepare(d,NS(faces=list(f.values())),[a],profiles=h,limits=(15,10,345,310))
            self.assertEqual(job['native_group']['diameter'],d_expected)

    def test_native_quantity_and_uniform_spacing(self):
        from solid_series import check
        h,f,d,a=modeled(4)
        obj=NS(faces=list(f.values()))
        t,=prepare(d,obj,[a],profiles=h,limits=(15,10,345,310))
        self.assertEqual(preflight(d,obj,[t])[0],t['ids'])
        by={p['entry']['face']:p for p in h}
        proof=t['proof']
        check(dict(text=[['4-Ø8',3.5],[' 均布',3.5]]),proof,by)
        for text in ('4-Ø8','3-Ø8 均布','4-Ø8 均布均布'):
            with self.assertRaises(AssociationError):check(dict(text=[[text,3.5]]),proof,by)
