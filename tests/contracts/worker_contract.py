"""The worker can finish between a file poll and a process poll."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import desktop_tasks as tasks
from drawing_delivery import DeliveryError

from desktop.broker import Broker, atomic, finished_wait


class WorkerTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/'result.json'
        broker = self.broker = object.__new__(Broker)
        broker.root = self.folder
        broker.metrics = {'time': time()}
        broker.c = dict(poll_seconds=100, probe_timeout_seconds=20)
        self.session = dict(state='busy', process='CAD',
                            worker=dict(folder=self.folder, process='worker', started=time()))
        broker.s = dict(sessions={'ours': self.session}, desktops={})
        broker.n = SimpleNamespace()
        broker.persist = Mock()
        broker.worker_result = Mock()

    def test_worker_publishes_while_identity_check_is_in_progress(self):
        def matches(process):
            if process == 'CAD':
                return True
            atomic(self.path, dict(ok=True, startup=True))
            return False

        self.broker.n.matches = matches
        self.broker.tick()
        self.broker.worker_result.assert_called_once_with(self.session, dict(ok=True, startup=True))

    def test_initial_binding_shares_the_startup_deadline(self):
        self.broker.n.matches = lambda process: True
        self.broker.c['startup_timeout_seconds'] = 120
        self.session.update(state='starting',created=time()-60)
        self.session['worker'].update(operation='initialize',started=time()-40)
        self.broker.tick()
        self.assertEqual(self.session['state'],'starting')
        self.session['created'] = time()-125
        self.broker.tick()
        self.assertEqual(self.session['state'],'quarantined')
        self.assertTrue(self.session['worker']['timed_out'])

    def test_slow_shutdown_can_finish_within_the_original_wait(self):
        pending = dict(state='quarantined', error='WORKER_TIMEOUT_PROCESS_PRESERVED')
        self.assertFalse(finished_wait('shutdown',pending))
        self.assertTrue(finished_wait('job',pending))
        self.assertTrue(finished_wait('shutdown',dict(pending,lease_state='released')))
        self.assertTrue(finished_wait('shutdown',dict(pending,error='UNLEASED_SESSION_HAS_DOCUMENTS')))
        self.assertTrue(finished_wait('shutdown',dict(state='closed')))

    def test_no_file_is_a_failure_only_after_exit(self):
        self.broker.n.matches = lambda process: process == 'CAD'
        self.broker.tick()
        self.assertFalse(self.broker.worker_result.call_args.args[1]['ok'])

    def test_published_result_does_not_allow_overlap(self):
        atomic(self.path, dict(ok=True, startup=True))
        self.broker.n.matches = lambda process: True
        self.broker.tick()
        self.broker.worker_result.assert_not_called()


class ReceiptTests(TestCase):
    def test_contention_after_launch_never_replays_run(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lease = root/'lease.json'
            atomic(lease, dict(owner='me'))
            replies = [dict(id='a', state='running'), DeliveryError('[Errno 13] Permission denied'),
                       DeliveryError('Broker response timeout'), dict(id='a', state='running'),
                       dict(id='a', state='succeeded')]
            with patch.multiple(tasks, LEASE=lease, POOL=root, ROOT=root), \
                    patch.object(tasks, 'invoke', side_effect=replies) as invoke, \
                    patch.object(tasks, 'sleep'), patch.object(tasks, 'uuid4', return_value=Mock(hex='test')):
                atomic(root/'reports/audit-test.json', dict(action='audit'))
                (root/'task-out.txt').write_text('DONE test\n', encoding='utf8')
                path, info = tasks.run_task('audit', owner='me', part='sample')
                self.assertEqual(info['action'], 'audit')
                self.assertTrue(path.is_file())
                calls = [x.args for x in invoke.call_args_list]
                self.assertEqual([x[0] for x in calls], ['run', 'job', 'job', 'job', 'job'])
                self.assertNotIn('--wait', calls[0])
                self.assertTrue(all(x[x.index('--job-id')+1] == 'a' for x in calls[1:]))
                self.assertFalse(list((root/'scripts').glob('*.json')))

    def test_lost_job_or_lease_must_stop_queries(self):
        with patch.object(tasks, '_read', return_value={'owner':'me'}) as lease, \
                patch.object(tasks, 'invoke', return_value=dict(id='b', state='succeeded')) as invoke:
            current = dict(id='a', state='running')
            with self.assertRaisesRegex(DeliveryError, '另一作业'):
                tasks._await_job(current, 'me')
            lease.return_value = dict(owner='other')
            with self.assertRaisesRegex(DeliveryError, '租约'):
                tasks._await_job(current, 'me')
            invoke.assert_called_once()

    def test_retries_are_bounded_and_only_for_transient_errors(self):
        current = dict(id='a', state='running')
        for reason, calls in [('WinError 32', 4), ('Job does not belong to lease', 1)]:
            with patch.object(tasks, '_read', return_value={'owner':'me'}), \
                    patch.object(tasks, 'sleep'), \
                    patch.object(tasks, 'invoke', side_effect=DeliveryError(reason)) as invoke:
                with self.assertRaises(DeliveryError):
                    tasks._await_job(current, 'me')
                self.assertEqual(invoke.call_count, calls)

    def test_completed_job_returns_without_polling(self):
        with patch.object(tasks, 'invoke') as invoke:
            for state in ('failed', 'timed_out', 'succeeded'):
                data = dict(id='a', state=state)
                self.assertIs(tasks._await_job(data, 'me'), data)
            invoke.assert_not_called()

    def test_busy_close_retains_the_original_diagnostic(self):
        lease = dict(owner='me', lease_id='ours')
        with patch.object(tasks, '_acquire', return_value=('me', lease)), \
                patch.object(tasks, '_read', return_value=lease), \
                patch.object(tasks, '_close', side_effect=DeliveryError('busy')):
            with self.assertRaisesRegex(DeliveryError, 'poll interrupted.*busy'):
                with tasks.owned_session():
                    raise DeliveryError('poll interrupted')
