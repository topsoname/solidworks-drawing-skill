"""Synthetic native-field and annotation checks. All lengths are invented."""
from types import SimpleNamespace as Obj
from unittest.mock import Mock
import unittest

from association_guard import AssociationError
import smart_dimensions as sd


def hole(text='3-M5<HOLE-DEPTH>7\n<MOD-DIAM>4.2<HOLE-DEPTH>12', arc=360.):
    row = dict(n='group', t=6, p=[24., 55., 0.], s=text, targets=[1])
    edges = {1: [1, 'c', 30., 70., 4.2, arc, 0.],
             2: [2, 'c', 31., 70., 4.2, 360., 0.],
             3: [3, 'c', 30., 70., 8., 360., 0.]}
    adj = {1:[0,2], 2:[0,3], 3:[0,4]}
    features = {'op': dict(feature='op', codes=[2], FastenerSize='M5', ThreadDepth=7.,
                           HoleDiameter=4.2, HoleDepth=12.)}
    return 'view', row, edges, adj, features


def displayed_count(n):
    strings = {1: f'{n}-M5', 5: '<NUM_INST>-'}
    return Obj(GetText=lambda i:strings.get(i, ''))


class SmartDimensions(unittest.TestCase):
    def test_scope(self):
        args = hole()
        item = sd.blueprint(*args)
        self.assertEqual((item['kind'], item['value'], item['edge']), ('hole', 4.2, 1))
        self.assertEqual(item['xy'], [24.,55.])
        for change in (dict(t=4), dict(targets=[]), dict(s='some text')):
            self.assertFalse(sd.is_hole(dict(args[1], **change)))
        args[1]['targets'].append(2)
        with self.assertRaises(AssociationError):
            sd.blueprint(*args)

    def test_split_mouth_and_related_diameters(self):
        args = hole('<MOD-DIAM>4.2', arc=64.)
        item = sd.blueprint(*args)
        self.assertEqual((item['kind'],item['precision']), ('diameter',1))
        with self.assertRaises(AssociationError):
            sd.blueprint(*args, settings={'edge':2})
        args[1]['s'] = '<MOD-DIAM>8'
        self.assertEqual(sd.blueprint(*args,settings={'edge':3})['value'], 8.)
        args[4].clear()
        with self.assertRaises(AssociationError):
            sd.blueprint(*args, settings={'edge':3})

    def test_refuse_wrong_depth_and_aperture(self):
        for text in ('<MOD-DIAM>4.3', '<MOD-DIAM>4.2<HOLE-DEPTH>9', 'M5<HOLE-DEPTH>8'):
            with self.subTest(text=text), self.assertRaises(AssociationError):
                sd.blueprint(*hole(text))

    def test_native_callout_probes(self):
        item = sd.blueprint(*hole())
        for count, prefix in ((3, '<NUM_INST>-'), (30, '3-'), (1, '3-')):
            top, bottom = sd.make_hole_text(item, displayed_count(count))
            self.assertEqual(top, prefix + '<hw-threaddesc><HOLE-DEPTH><hw-threaddepth>')
            self.assertEqual(bottom, '<MOD-DIAM><hw-tapdrldia><HOLE-DEPTH><hw-tapdrldepth>')
        drill = sd.blueprint(*hole('3-<MOD-DIAM>4.2<HOLE-DEPTH>12'))
        top, bottom = sd.make_hole_text(drill, displayed_count(3))
        self.assertEqual((top,bottom), ('','<NUM_INST>-<MOD-DIAM><hw-diam><HOLE-DEPTH><hw-depth>'))

    def test_local_count_and_tap_exception(self):
        item = sd.blueprint(*hole('此孔牙深7，其余攻通'))
        self.assertEqual(sd.make_hole_text(item, None), ('','此孔牙深<hw-threaddepth>，其余攻通'))
        with self.assertRaises(AssociationError):
            sd.blueprint(*hole('此孔牙深6，其余攻通'))
        through = sd.blueprint(*hole('3-M5底孔贯穿'))
        self.assertEqual(sd.make_hole_text(through, displayed_count(9)),
                         ('3-<hw-threaddesc>','底孔<MOD-DIAM><hw-tapdrldia>贯穿'))

    def test_native_text_clearance(self):
        row = hole('M5')[1]
        row['text'] = [['M5', 40., 22., 0., 3., 0.], [' ',10.,64.,0.,3.,0.]]
        x, y = sd.callout_position(row)
        self.assertGreater(x,40.)
        self.assertAlmostEqual(y,23.55)
        row['s'] = 'M5\n<MOD-DIAM>4.2'
        self.assertEqual(sd.callout_position(row), (x,22.))

    def test_same_dimensions_preferred_and_no_false_matches(self):
        data = {'a':[dict(t=4,n='ok'),dict(t=4,n='note',ref=True),
                     dict(t=4,n='fake',over=True),dict(t=6,n='label')]}
        supports = {'a':{'ok':[1,True,'2'], 'note':[2], 'fake':[3], 'label':[4]}}
        dimensions = sd.dimension_targets(data,supports)
        self.assertEqual(dimensions,{('a',1):{'ok'}})
        current = ('b',1)
        good = dict(view='a',edge=1,face='plane',length=7.,dimension='ok')
        bad = [dict(good,**change) for change in
               [dict(corner=True),dict(clear=False),dict(face='other'),dict(dimension='wrong'),
                dict(view='b'), dict(edge=2)]]
        self.assertIsNone(sd.finish_choice(current,{'plane'},bad,dimensions))
        direct = dict(good,direct=True)
        candidates = bad + [dict(direct,outside=False,length=0),good,direct]
        self.assertIs(sd.finish_choice(current,{'plane'},candidates,dimensions),direct)

    def test_font_and_fit_checks(self):
        pref = {157: False}
        ext = Obj(GetUserPreferenceToggle=lambda i,j:pref[i],
                  SetUserPreferenceToggle=lambda i,j,v:pref.update({i:v}))
        tol = Obj(Type=2, GetMinValue=-.001, GetMaxValue=.001, GetFontUseDimension=False)
        tol.SetFont = Mock(side_effect=lambda enabled,*a:setattr(tol,'GetFontUseDimension',enabled))
        dm = Obj(Tolerance=tol,SystemValue=.02)
        di = Obj(GetDimension2=lambda i:dm, GetPrimaryPrecision2=2)
        obj = Obj(GetType=4,GetSpecificAnnotation=di)
        def rendered(*args):
            height = 3. if tol.GetFontUseDimension else 2.
            return {'text':[['20',0,0,0,3.], ['±1',0,0,0,height]]}
        batch = Obj(m=Obj(Extension=ext),b=None,ob={'a':{'size':obj}},record=Mock(),
                    api={'anno4':rendered,'ddtext':lambda obj:['20','±1']})
        sd.tolerance_default(batch)
        sd.tolerance_default(batch)
        self.assertTrue(pref[157])
        tol.SetFont.assert_not_called()
        self.assertEqual(batch.record.call_count,1)
        sd.tolerance_fonts(batch)
        sd.tolerance_fonts(batch)
        self.assertTrue(pref[157])
        tol.SetFont.assert_called_once_with(True,True,1.)
        self.assertEqual(batch.record.call_count,2)
        def change_value(*a):
            tol.GetFontUseDimension=True
            dm.SystemValue=.021
        tol.GetFontUseDimension=False
        tol.SetFont.side_effect=change_value
        with self.assertRaises(AssociationError):
            sd.tolerance_fonts(batch)


if __name__ == '__main__':
    unittest.main()
