"""A transient heartbeat lock cannot trigger a duplicate SW job."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from drawing_delivery import DeliveryError
import turret_cli as cli
from desktop import broker


class Reconnect(TestCase):
    def test_one_acquisition_after_heartbeat_lock(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            file=root/'lease.json'
            owner='local'
            timing={}
            calls=[]
            def client(op,*args):
                calls.append(op)
                if op=='acquire':
                    file.write_text(json.dumps(dict(owner=owner,lease_id='one',workroot=str(root))))
                    raise DeliveryError('permission denied: heartbeat.json')
                if len(calls)==2:raise PermissionError('heartbeat.json')
                return dict(lease_id='one',state='ready')
            with patch.multiple(cli,POOL=root,LEASE=file,invoke=client),patch.object(cli.time,'sleep'):
                self.assertEqual(cli._request_lease('local',timing)['state'],'ready')
                self.assertTrue(timing['reconnected'])
                self.assertEqual(calls,['acquire','lease','lease'])
                with self.assertRaises(DeliveryError):cli._request_lease('other',{})
                self.assertEqual(calls[-1],'acquire')

    def test_broker_retry_only_the_file_read(self):
        with patch.object(broker.Path,'read_text',side_effect=[PermissionError(),'{"time": 2}']) as read:
            with patch.object(broker.time,'sleep'):
                self.assertEqual(broker.read('heartbeat.json'),{'time':2})
                self.assertEqual(read.call_count,2)
        with patch.object(broker.Path,'read_text',return_value='{') as read:
            with self.assertRaises(ValueError):broker.read('heartbeat.json')
            self.assertEqual(read.call_count,1)
