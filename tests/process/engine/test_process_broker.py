"""The worker can finish between a file poll and a process poll."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from desktop.broker import Broker, atomic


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

    def test_no_file_is_a_failure_only_after_exit(self):
        self.broker.n.matches = lambda process: process == 'CAD'
        self.broker.tick()
        self.assertFalse(self.broker.worker_result.call_args.args[1]['ok'])

    def test_published_result_does_not_allow_overlap(self):
        atomic(self.path, dict(ok=True, startup=True))
        self.broker.n.matches = lambda process: True
        self.broker.tick()
        self.broker.worker_result.assert_not_called()
