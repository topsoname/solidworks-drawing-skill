"""Select one member of an approved pair on each part, before CAD writes."""
from decimal import Decimal
import unittest
from types import SimpleNamespace as NS

from association_guard import AssociationError
from shop_actions import prepare,preflight
from shop_rules import face_key
from size_limits import fit_interval, member_spec
from test_bore_actions import model
from test_feature_views import slot, pocket


def pair(size):
    return dict(nominal=size,hole=dict(fit='H7',limits=[0,.015]),
                shaft=dict(fit='h6',limits=[-.009,0]))


def circular(inside=True):
    s,h,d,t=model()
    wall=s.faces[h['entry']['face']]
    wall['rev']=inside
    selector=dict(faces=[face_key(wall)],diameter=8.,center=[0,0,22])
    req=dict(kind='size',axis='d',view='F',edges=[selector],value=8.,xy=[165.,170.],
             spec=dict(precision=0,pair=pair(8.)))
    return d,s,req


class TestPair(unittest.TestCase):
    def test_split_approved_bands_and_interval(self):
        p=dict(nominal=30,hole=dict(fit='H8',limits=[0,.033]),shaft=dict(fit='k7',limits=[.002,.023]))
        for key in ('shaft','hole'):
            out=member_spec(dict(pair=p,precision=0),30,key)
            self.assertEqual(out,dict(p[key],precision=0))
        self.assertEqual(fit_interval(p['hole']['limits'],p['shaft']['limits']),
                         (Decimal('-.023'),Decimal('.031')))

    def test_end_view_member_inferred_from_face(self):
        for inside,code in ((True,'H7'),(False,'h6')):
            d,s,t=circular(inside)
            job,=prepare(d,s,[t])
            self.assertEqual(job['spec']['fit'],code)
            self.assertEqual(preflight(d,s,[job]),{0:[11]})
            self.assertIn('pair',t['spec'])
            job['spec']=pair(8)['shaft' if inside else 'hole']
            with self.assertRaises(ValueError):preflight(d,s,[job])

    def test_ambiguous_data_does_not_guess_or_cross_depths(self):
        for fail in ('offset','wrong_plane','cropped_value','unknown','ambiguous'):
            d,s,t=circular()
            if fail=='offset':d.G['F'][11][6]-=.1
            if fail=='wrong_plane':d.G['F'][11][8][2]-=.1
            if fail=='cropped_value':t['value']=7.8
            if fail=='unknown':del s.faces[-1]['rev']
            if fail=='ambiguous':
                s.faces.append(dict(s.faces[-1],j=12))
                d.A['F'][11].append(12)
            with self.assertRaises(AssociationError,msg=fail):
                prepare(d,s,[t])

    def test_parallel_walls_and_shoulder(self):
        fields=pair(25.375)
        fields['hole']['limits']=[0,.021]
        fields['shaft']['limits']=[-.013,0]
        for mode,code in (('outside','h6'),('gap','H7')):
            d,ff=slot(.5)
            if mode=='outside':
                ff[0]['props'],ff[1]['props']=ff[1]['props'],ff[0]['props']
            s=NS(faces=list(ff.values()))
            t=dict(kind='span',faces=[face_key(ff[j])for j in (1,0)],mode=mode,spec=dict(pair=fields))
            hit,=prepare(d,s,[t])
            self.assertEqual(hit['spec']['fit'],code)
            self.assertEqual(preflight(d,s,[hit]),{0:[17,32]})
        d,s,t=pocket()
        with self.assertRaises(ValueError):
            prepare(d,s,[dict(t,spec=dict(pair=pair(25)))])

    def test_ordinary_and_recessed_bores(self):
        s,h,d,t=model('blind')
        a,b=prepare(d,s,[dict(t,spec=dict(pair=pair(8)))],profiles=[h])
        self.assertEqual(a['spec']['fit'],'H7')
        self.assertNotIn('fit',b['spec'])
        s,h,d,t=model('stepped')
        with self.assertRaises(AssociationError):
            prepare(d,s,[dict(t,mode='counterbore',spec=dict(pair=pair(16)))],profiles=[h])

    def test_bad_opposite_member_rejected_too(self):
        p=pair(8)
        for sp in (dict(pair=dict(p,shaft=p['hole'])),dict(pair=dict(p,hole=p['shaft'])),
                   dict(pair=dict(p,nominal=9)),dict(pair=p,reference=True),dict(pair=p,limits=[0,.1]),
                   dict(pair=p,fit='H7'),dict(pair=p,tol=8),dict(pair=dict(p,shaft=dict(fit='h6'))),
                   dict(pair=dict(p,shaft=dict(fit='h6',limits=[-.009,.002])))):
            with self.assertRaises(ValueError):member_spec(sp,8,'hole')


if __name__=='__main__':
    unittest.main()
