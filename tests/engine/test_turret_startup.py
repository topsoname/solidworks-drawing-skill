"""独立桌面启动和退出保护的无副作用回归用例。"""
import contextlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch
import turret_boot as boot
import turret_cli as cli
from turret_monitor import observe


class Keys:
    KEY_QUERY_VALUE=1
    KEY_SET_VALUE=2
    HKEY_LOCAL_MACHINE='machine'
    HKEY_CURRENT_USER='user'
    REG_DWORD=4
    def __init__(self,value=1,title=boot.TITLE):
        self.state=value,4
        self.title=title
        self.writes=[]
    def OpenKey(self,where,key,*args):
        if key not in (boot.INSTALLED,boot.CURRENT):raise AssertionError('范围外的键')
        return contextlib.nullcontext((where,key))
    def QueryValueEx(self,k,field):
        if k==('machine',boot.INSTALLED) and field=='Title':return self.title,1
        if k==('user',boot.CURRENT) and field=='':return self.state
        raise AssertionError('意外的值')
    def SetValueEx(self,k,field,_,kind,value):
        if k!=('user',boot.CURRENT) or field!='':raise AssertionError('越界')
        self.writes.append(value)
        self.state=value,kind


class Boot(TestCase):
    def setUp(self):
        guard=patch.object(cli,'_release_closed',return_value=False)
        guard.start()
        self.addCleanup(guard.stop)

    def test_previous_state_preserved_after_error(self):
        k=Keys()
        with self.assertRaises(ValueError):
            with boot._temporary(k) as changed:
                self.assertTrue(changed)
                self.assertEqual(k.state,(0,4))
                raise ValueError('启动异常')
        self.assertEqual(k.state,(1,4))
        self.assertEqual(k.writes,[0,1])

    def test_do_not_touch_disabled_or_foreign_addin(self):
        for k in (Keys(0),Keys(title='another')):
            with boot._temporary(k) as changed:self.assertFalse(changed)
            self.assertFalse(k.writes)

    def test_no_overwrite_new_setting(self):
        k=Keys()
        with boot._temporary(k):k.state=(3,4)
        self.assertEqual(k.state,(3,4))

    def test_missing_identity_keeps_monitor(self):
        with TemporaryDirectory() as folder:
            self.assertIsNone(observe(Path(folder)/'unknown.json',{},Path(folder)/'unknown.exe'))

    def test_recheck_before_another_start(self):
        lease=dict(owner='turret_A',workroot=str(cli.POOL),lease_id='1')
        responses=[dict(state=x,lease_id='1')for x in ('startup_failed','ready')]
        with patch.object(cli,'_read',return_value=lease),patch.object(cli,'uuid4')as uid,\
             patch.object(cli,'startup',return_value=contextlib.nullcontext(False)),\
             patch.object(cli,'invoke',side_effect=responses)as calls:
            uid.return_value.hex='A'
            self.assertEqual(cli._acquire({}),('turret_A',lease))
            self.assertEqual([a.args[0]for a in calls.call_args_list],['acquire','recheck'])

    def test_other_session_never_touched(self):
        other=dict(owner='another',workroot=str(cli.POOL),lease_id='2')
        with patch.object(cli,'_read',return_value=other),\
             patch.object(cli,'startup',return_value=contextlib.nullcontext(False)),\
             patch.object(cli,'invoke',return_value={'state':'ready','lease_id':'1'})as calls:
            with self.assertRaises(RuntimeError):cli._acquire({})
            self.assertEqual(calls.call_count,1)

if __name__=='__main__':main()
