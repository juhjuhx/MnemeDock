import unittest, tempfile, sqlite3, os, json, threading
from unittest.mock import patch
from http.client import HTTPConnection
from pathlib import Path
import hub


class RoutesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {
            'DOCK_HOME': str(self.tmp.name),
            'MAGPIE_MODEL': 'demo',
            'MAGPIE_BUILD_MODEL': '',
            'MAGPIE_REVIEW_MODEL': '',
            'RECALL_DB': '',
            'MNEME_DB': '',
            'MAGPIE_KEY': '',
            'DOCK_REPO': '',
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def _start_server(self):
        server = hub.ThreadingHTTPServer(('127.0.0.1', 0), hub.UI)
        server.key = b'testkey'
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        return server

    def _api(self, server, obj, key=b'testkey', origin='http://127.0.0.1:8435'):
        client = HTTPConnection(*server.server_address)
        client.request('POST', '/api', json.dumps(obj), {
            'Authorization': key,
            'Origin': origin,
            'Host': '127.0.0.1:8435',
            'Content-Type': 'application/json',
        })
        r = client.getresponse()
        data = r.read()
        client.close()
        if r.status == 200:
            return json.loads(data)
        return {'status': 'HTTP_ERROR', 'code': r.status}

    def test_ask_idempotent_once(self):
        """同 ID 同文：最多呼叫一次，後續返回快取。"""
        server = self._start_server()
        try:
            with patch('hub.chat', return_value=dict(answer='hi', model='demo',
                                                      usage={'prompt_tokens': 1, 'completion_tokens': 2})) as model:
                tok = 'a' * 32
                r1 = self._api(server, dict(op='ask', topic='t', id=tok, question='q'))
                self.assertEqual(r1['answer'], 'hi')
                model.assert_called_once()
                r2 = self._api(server, dict(op='ask', topic='t', id=tok, question='q'))
                self.assertEqual(r2['answer'], 'hi')
                # 同 ID 同文：模型不應再被呼叫（快取恢復）
                self.assertEqual(model.call_count, 1)
        finally:
            server.shutdown()

    def test_ask_different_text_rejected(self):
        """異文拒絕：同 ID 但不同 question → ValueError/reject。"""
        server = self._start_server()
        try:
            tok = 'b' * 32
            # 第一次寫入
            with patch('hub.chat', return_value=dict(answer='hi', model='demo')):
                r1 = self._api(server, dict(op='ask', topic='t', id=tok, question='q1'))
                self.assertEqual(r1['answer'], 'hi')
            # 第二次同 ID 異文：應拒絕
            r2 = self._api(server, dict(op='ask', topic='t', id=tok, question='q2'))
            self.assertEqual(r2['status'], 'ERROR')
        finally:
            server.shutdown()

    def test_401_no_retry(self):
        """401 不重試：錯誤的 Authorization 直接 403，不重試上游。"""
        server = self._start_server()
        try:
            with patch('hub.chat') as model:
                client = HTTPConnection(*server.server_address)
                client.request('POST', '/api', json.dumps(dict(op='ask', topic='t', id='c' * 32, question='q')), {
                    'Authorization': b'wrong',
                    'Origin': 'http://127.0.0.1:8435',
                    'Host': '127.0.0.1:8435',
                })
                r = client.getresponse()
                data = r.read()
                client.close()
                self.assertEqual(r.status, 403)
                model.assert_not_called()
        finally:
            server.shutdown()

    def test_cost_unknown_null(self):
        """未知成本用 null：usage 缺欄位時回傳 null。"""
        server = self._start_server()
        try:
            with patch('hub.chat', return_value=dict(answer='hi', model='demo')):
                tok = 'd' * 32
                r = self._api(server, dict(op='ask', topic='t', id=tok, question='q'))
                self.assertEqual(r['answer'], 'hi')
                # usage 可能缺欄位時為 null
                self.assertIsNone(r.get('cost'))
        finally:
            server.shutdown()


if __name__ == '__main__':
    unittest.main()
