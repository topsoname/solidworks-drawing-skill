"""通孔口径、盲深和攻丝深度在不同层独立联动。"""
import unittest
from association_guard import AssociationError
from drawing_rules import through_text
from turret_hole_intent import hole_text
from turret_production import verify_text, _rows
from turret_drill_text import plain, thread


def input_layers(kind, bore, tap=None):
    return dict(kind=kind, spec='M8' if kind=='thread' else '',diameter=6.8,
                bore_through=bore,tap_through=tap,bore_end=int(bore),
                thread_end=int(bool(tap)),bore_depth=None if bore else 18.,
                nominal_bore_depth=18.,nominal_thread_depth=14.,stages=[])


class VisibleDepth(unittest.TestCase):
    def check_native(self,h):
        fields=hole_text([h])
        self.assertIn('<hw-', ''.join(fields))
        result=''.join(_rows(fields,h))
        verify_text(result,h,1)
        if h['bore_through']:
            self.assertIn('通孔',result)
            with self.assertRaises((ValueError,AssociationError)):
                verify_text(result.replace('通孔',''),h,1)
        else:
            self.assertIn('<HOLE-DEPTH>18',result)
        return result

    def test_bore(self):
        for bore in [False,True]:
            for kind in ['plain','clearance']:
                h=input_layers(kind,bore)
                self.check_native(h)
                self.assertEqual(hole_text([h]),plain(1,bore))

    def test_spot_and_reverse(self):
        h=input_layers('counterbore',True)
        h['counterbore']=dict(diameter=13.,depth=8.)
        text=self.check_native(h)
        self.assertIn('<HOLE-DEPTH>8',text)
        verify_text('Φ6.8 通孔',h,1,'reverse')
        verify_text(''.join(_rows(hole_text([h],detail='reverse'),h)),h,1,'spot')
        h['bore_through']=False
        h['bore_depth']=18.
        self.check_native(h)

    def test_pilot_only_is_not_tap_through(self):
        for bore,tap in [(True,False),(True,True),(False,False)]:
            h=input_layers('thread',bore,tap)
            text=self.check_native(h)
            self.assertEqual(hole_text([h]),thread([h]))
            self.assertEqual('攻通' in text,tap)
            self.assertEqual('<HOLE-DEPTH>14' in text,not tap)

    def test_legacy_text_preserves_other_layers_and_is_idempotent(self):
        s='4-M8<HOLE-DEPTH>14\r\n底孔Φ6.8<HOLE-DEPTH>18\r\n沉孔Φ13<HOLE-DEPTH>8'
        got=through_text(s,True,False)
        self.assertEqual(got,s.replace('<HOLE-DEPTH>18',' 通孔'))
        self.assertEqual(through_text(got,True,False),got)
        self.assertEqual(through_text('Φ8',True,False),'Φ8 通孔')
        self.assertEqual(through_text('M8×1.0',True,True),'M8×1.0')
        self.assertEqual(through_text('Φ8H7',True,False),'Φ8H7')
