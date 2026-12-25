from copy import deepcopy
from math import hypot
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from association_guard import AssociationError
from solid_series import center_sets, rim_mark
from shop_actions import prepare
from turret_sw_centers import verify_cross
from test_bore_actions import model,CANVAS


class SingleBoreTests(TestCase):
    def run_case(self,kind='through',change=None):
        scan,h,data,action=model(kind)
        if change:change(data)
        rows=prepare(data,scan,[action],limits=CANVAS,profiles=[h])
        return data,rows

    def test_centers_for_plain_entrances_not_section_cuts_or_curve_approximations(self):
        for typ in ('through','blind','stepped'):
            data,rows=self.run_case(typ)
            plan,=[r['native_group'] for r in rows if r.get('native_group')]
            self.assertEqual((plan['k'],plan['kind'],plan['ix']),('F',2,[11]))
            self.assertEqual(plan['members'][0]['xyz'],[0,0,22])
            self.assertEqual(plan['members'][0]['d'],16 if typ=='stepped' else 8)
        for change in (lambda d:d.G['F'][11].append('section_only'),
                       lambda d:d.G['F'][11].__setitem__(5,178.),
                       lambda d:d.G['F'].clear()):
            data,rows=self.run_case('blind',change)
            self.assertFalse(any('native_group' in r for r in rows))

    def test_prevent_two_isolated_crosses_bridging_a_gap(self):
        def put(d):
            d.G['F'][14]=[14,'c',161,150,8.,360.,22.,[165,150,22],[165,150,22],[11,0,22]]
        data,rows=self.run_case(change=put)
        first=rows[0]['native_group']
        second=rim_mark(data,dict(view='F',edges=[14],value=8.,scale=1.))
        self.assertLess(first['cross']['reach']+second['cross']['reach'],11.)
        self.assertGreater(first['cross']['reach'],4.)
        def tight(d):d.G['F'][19]=[19,'c',158.3,150,8.,360.,22.,[162.3,150,22],[162.3,150,22],[8.3,0,22]]
        c=self.run_case(change=tight)[1][0]['native_group']['cross']
        self.assertFalse(c['extend'])
        self.assertLess(c['reach'],4.)

    def test_repeat_preserves_existing_axis_and_rejects_coincident_rear_rim(self):
        data,rows=self.run_case()
        b=NS(b=NS(),verify_edge=lambda k,i:None)
        prior=[dict(kind=15,k='F')]
        def create(b,k,p):p['name']='native'
        with patch('turret_sw_centers.create_group',side_effect=create) as make:
            center_sets(b,rows,prior)
            center_sets(b,deepcopy(rows),prior)
            self.assertEqual(make.call_count,1)
            self.assertEqual(len(prior),2)
            invalid=deepcopy(prior)
            invalid[-1]['members'][0]['xyz'][2]-=.04
            with self.assertRaises(AssociationError):
                center_sets(b,rows,invalid)

    def test_native_pitch_base_has_priority_only_on_verified_axis(self):
        _,rows=self.run_case()
        b=NS(b=NS())
        ring=dict(kind=4,k='F',center=(150,150),connect=10,diameter=24.,ix=[1,2,3,4],
                  members=[dict(xyz=[x,y,4],p=[150+x,150+y])
                           for x,y in [(12,0),(0,12),(-12,0),(0,-12)]])
        plans=[ring]
        center_sets(b,rows,plans)
        self.assertEqual(len(plans),1)
        ring['members'][0]['xyz'][0]+=.2
        with self.assertRaises(AssociationError):center_sets(b,rows,plans)

    def test_visual_endpoints_required_for_large_rims(self):
        _,rows=self.run_case()
        mark=rows[0]['native_group']
        data=dict(size=2.,font=True,extensions=True,strokes=[
            [150,150,150+dx,150+dy] for dx,dy in ((0,6),(-6,0),(0,-6),(6,0))])
        verify_cross(data,mark)
        data['strokes'].pop()
        with self.assertRaises(ValueError):verify_cross(data,mark)
