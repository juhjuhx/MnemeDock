import unittest
from unittest.mock import patch
import hub


class ReviewTest(unittest.TestCase):
    """T05 PR 審查：review() 與 assess() 的驗收測試。"""

    def setUp(self):
        self.env = patch.dict('os.environ', {
            'DOCK_ALLOW_REVIEW': 'yes',
            'DOCK_REPO': 'juhjuhx/MnemeDock',
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_review_stale_on_base_head_drift(self):
        """base/head 漂移 → STALE，不呼叫模型。"""
        evidence = dict(status='EVIDENCE_ONLY', base='a'*40, head='b'*40,
                        checks=[], total=1,
                        files=[dict(path='x.md', patch='+1')],
                        snapshot='old')
        with patch('hub.review', return_value=evidence), patch('hub.chat') as model:
            # head 不一致 → STALE
            result = hub.assess('juhjuhx/MnemeDock', 1, 'c'*40,
                                hub.snapshot(evidence))
            self.assertEqual(result, {'status': 'STALE'})
            model.assert_not_called()

    def test_review_evidence_only_calls_model(self):
        """正常 EVIDENCE_ONLI → 呼叫 chat 做模型審查（不批准合併）。"""
        evidence = dict(status='EVIDENCE_ONLY', base='a'*40, head='b'*40,
                        checks=[('CI', 'success', 'http://ci/1')], total=3,
                        files=[dict(path='a.py', patch='+1\n-1')],
                        snapshot='x')
        with patch('hub.review', return_value=evidence), patch('hub.chat',
                                                              return_value=dict(
                                                                  answer='looks fine',
                                                                  model='demo')) as model:
            result = hub.assess('juhjuhx/MnemeDock', 1, 'b'*40,
                                hub.snapshot(evidence))
            self.assertEqual(result['answer'], 'looks fine')
            self.assertEqual(result['model'], 'demo')
            model.assert_called_once()

    def test_review_disabled_without_opt_in(self):
        """DOCK_ALLOW_REVIEW 不設定 → DISABLED。"""
        with patch.dict('os.environ', {'DOCK_ALLOW_REVIEW': ''}), patch('hub.chat') as model:
            self.assertEqual(hub.assess('juhjuhx/MnemeDock', 1, 'b'*40, 'x'),
                             {'status': 'DISABLED'})
            model.assert_not_called()

    def test_review_no_patch(self):
        """所有檔案都是 UNAVAILABLE → NO_PATCH。"""
        evidence = dict(status='EVIDENCE_ONLY', base='a'*40, head='b'*40,
                        checks=[], total=1,
                        files=[dict(path='x.md', patch='UNAVAILABLE')],
                        snapshot='x')
        with patch('hub.review', return_value=evidence), patch('hub.chat') as model:
            result = hub.assess('juhjuhx/MnemeDock', 1, 'b'*40,
                                hub.snapshot(evidence))
            self.assertEqual(result['status'], 'NO_PATCH')
            model.assert_not_called()

    def test_validate_invalid_repo(self):
        """無效 repo 格式 → ValueError。"""
        for repo in ['x;y/z', 'a/b/c/d', '']:
            with self.assertRaises(ValueError):
                hub.review(repo, 1)

    def test_validate_invalid_number(self):
        """非正整數 PR 編號 → ValueError。"""
        for n in [0, -1, '1', 1.5]:
            with self.assertRaises(ValueError):
                hub.review('a/b', n)


if __name__ == '__main__':
    unittest.main()
