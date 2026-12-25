from unittest import TestCase
from process_chamfer_note import general_note
from process_blank_review import _chamfers
from test_process_turning_bevels import general,shaft
from process_rough_contour import trace


def sheet(line,**updates):
    rec=dict(view='',name='tech',visible=1,kind=6,text='技术要求：\r\n1. 去毛刺；\r\n'+line)
    rec.update(updates)
    return dict(auxiliary=[rec])


class ChamferNote(TestCase):
    def test_same_requirement_on_plate_and_turned_blank(self):
        for line in ('2.未注倒角C2；','2、未注倒角 C2.0。','未注倒角c 2;', '1．未注倒角 C2'):
            proof=sheet(line)
            body=dict(chamfers={'a':2.,'b':2.},mouth_count=1,corner_count=1)
            self.assertEqual(_chamfers(body,proof)['leg_mm'],2.)
            self.assertTrue(general(trace(shaft()),proof['auxiliary'])['complete'])

    def test_deburring_is_not_a_specified_chamfer(self):
        for line in ('', '锐角倒钝、去毛刺；','未注尺寸公差按本图要求。'):
            self.assertIsNone(general_note(sheet(line)))
        for line in ('倒角C1除外，未注倒角C2。','未注倒角C1 5','未注倒角C1×30°；',
                     '未注倒角C2或C3','未注倒角C0','未注倒角C2\n未注倒角C2'):
            with self.subTest(line=line),self.assertRaises(ValueError):
                general_note(sheet(line))

    def test_only_on_this_sheet(self):
        for kw in ({'view':'back'},{'visible':0},{'text':'工艺卡\n未注倒角 C2'}):
            with self.assertRaises(ValueError):
                general_note(sheet('未注倒角 C2。',**kw))
