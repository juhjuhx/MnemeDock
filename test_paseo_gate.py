import os, tempfile, types, unittest
from unittest.mock import patch

import hub
import operator_paseo


class PaseoGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, DOCK_HOME=self.tmp.name, DOCK_READ_ONLY='no')
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def _task(self):
        with hub.ledger() as db:
            cid = hub.continuity.create(db, 'QA', 'a' * 32)
            row = hub._insert_draft(db, dict(conversation=cid, operation='b' * 32, worker='paseo',
                goal='offline ACP diagnostic',
                diagnostic=dict(workspace='wks_' + '0' * 16, server='srv_' + 'a' * 12,
                                provider='qa', model='qa-1')))
        return operator_paseo.Task(row['id'], 'b' * 32, 'wks_' + '0' * 16)

    def _idle(self, task, expected='DRAFT'):
        with hub.ledger() as db:
            info = hub.dispatch.inspect(db, task.job)
            self.assertEqual(info['job']['state'], expected)
            self.assertIsNone(info['job']['receipt'])
            self.assertIsNone(info.get('ticket'))

    def test_wrong_server(self):
        task = self._task()
        bridge = types.SimpleNamespace(server_id='srv_' + 'b' * 12)
        with self.assertRaises(ValueError):
            hub.request_work(task.job)
        self.assertFalse(operator_paseo.request_diagnostic(hub.ledger, bridge, task))
        self._idle(task)

    def test_read_only(self):
        task = self._task()
        bridge = types.SimpleNamespace(server_id='srv_' + 'a' * 12)
        with patch.dict(os.environ, DOCK_READ_ONLY='yes', clear=False):
            self.assertFalse(operator_paseo.request_diagnostic(hub.ledger, bridge, task))
        self._idle(task)

    def test_duplicate(self):
        task = self._task()
        bridge = types.SimpleNamespace(server_id='srv_' + 'a' * 12)
        self.assertTrue(operator_paseo.request_diagnostic(hub.ledger, bridge, task))
        self.assertFalse(operator_paseo.request_diagnostic(hub.ledger, bridge, task))

    def test_good_path(self):
        task = self._task()
        bridge = types.SimpleNamespace(server_id='srv_' + 'a' * 12)
        with self.assertRaises(ValueError):
            hub.request_work(task.job)
        self.assertTrue(operator_paseo.request_diagnostic(hub.ledger, bridge, task))
        self._idle(task, 'REQUESTED')

    def test_disable_before_claim(self):
        task = self._task()
        calls = []
        def send(candidate, claim):
            if claim(candidate):
                calls.append(candidate)
            return {'status': 'BLOCKED'}
        bridge = types.SimpleNamespace(server_id='srv_' + 'a' * 12, dispatch=send)
        self.assertTrue(operator_paseo.request_diagnostic(hub.ledger, bridge, task))
        with hub.ledger() as db:
            ticket, code = hub.dispatch.gate(db, task.job, operator_paseo.envelope(bridge, task))
        with hub.ledger() as db:
            self.assertEqual(hub.dispatch.decide(db, task.job, ticket, code), 'APPROVED')
            db.execute("INSERT INTO executor_preferences(id, disabled) VALUES('paseo', 1)")
        operator_paseo.execute(hub.ledger, bridge, task, ticket)
        self.assertEqual(calls, [])
        with hub.ledger() as db:
            self.assertEqual(hub.dispatch.inspect(db, task.job)['job']['state'], 'REQUESTED')
