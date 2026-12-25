from unittest import TestCase
from process_operation_revision import version,identify


class Revision(TestCase):
    def _make(self,d=2,rev=None,grade='alpha',number='00157',cfg='step'):
        return version(number,geometry=[(0,0),(0,d),(12,d),(12,0)],material=grade,
                       configuration=cfg,prior=rev)

    def test_new_drawing_has_independent_two_digit_number(self):
        r=self._make()
        self.assertTrue(identify({'number':'00157','revision':'00'},r))
        for code,n in [('00157','0'),('00157','01'),('0015700','00'),('157','00')]:
            with self.assertRaises(ValueError):
                identify({'number':code,'revision':n},r)

    def test_rechecking_a_model_does_not_create_a_revision(self):
        a=self._make()
        b=self._make(3,a)
        self.assertEqual(self._make(2.,a),a)
        self.assertEqual(self._make(3.,a),b)
        self.assertEqual(self._make(3,b),b)
        self.assertEqual(a['revision'],'00')
        self.assertNotEqual(b['signature'],a['signature'])
        self.assertEqual(b['revision'],'00')
        self.assertEqual(self._make(2,b)['revision'],'00')
        self.assertEqual(self._make(2,dict(b,revision='09'))['revision'],'09')

    def test_material_and_configuration_are_part_of_manufacturing_state(self):
        a=self._make()
        for r in [self._make(rev=a,grade='beta'),self._make(rev=a,cfg='blank')]:
            self.assertNotEqual(r['signature'],a['signature'])
            self.assertEqual(r['revision'],'00')

    def test_number_suffixes_and_unverified_states(self):
        a=self._make()
        with self.assertRaises(ValueError):
            self._make(rev=a,number='00158')
        for bad in ({},dict(a,revision='1'),dict(a,signature='file'),dict(a,revision='-1')):
            with self.assertRaises(ValueError):
                self._make(rev=bad)
        for bad in (float('inf'),float('nan')):
            with self.assertRaises(ValueError):
                self._make(bad)
