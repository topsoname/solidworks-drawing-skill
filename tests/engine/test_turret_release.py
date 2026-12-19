from unittest import TestCase, main
from unittest.mock import patch
from turret_monitor import retire


class MonitorScope(TestCase):
    def test_monitor_scope(self):
        ticket={'lease_id':'this','parent':21,'child':79}
        with patch('turret_monitor._run',return_value='retired')as end:
            self.assertEqual('running',retire(ticket,{'lease_id':'this'},{'state':'busy'}))
            self.assertEqual('unregistered',retire(ticket,{'lease_id':'other'},{'state':'closed'}))
            self.assertEqual('unregistered',retire(None,{'lease_id':'other'},{'state':'closed'}))
            end.assert_not_called()
            self.assertEqual('retired',retire(ticket,{'lease_id':'this'},{'lease_state':'released'}))
            self.assertEqual(end.call_args.args[0]['child'],79)

if __name__=='__main__':main()
