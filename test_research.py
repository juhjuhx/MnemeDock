import unittest
from unittest.mock import patch
import research


class ResearchTest(unittest.TestCase):
    @patch('research._get')
    def test_reject_non_public_targets(self,get):
        for value in ('http://localhost','https://github.com/org/repo/pull/1?x=1',
                      'https://github.com/../repo/pull/2','https://evil.net/test/a/pull/5'):
            with self.assertRaises(ValueError):
                research.report('review',value)
        for value in ('', 'a'*181, 'secret\nquery','ghp_'+'x'*40):
            with self.assertRaises(ValueError):
                research.report('research',value)
        get.assert_not_called()

    def test_coverage(self):
        item=dict(filename='a.py',additions=1,deletions=0,patch='@@ -0 +1 @@\n+import sys')
        stats=dict(changed_files=1,additions=1,deletions=0)
        raw='diff --git a/a.py b/a.py\n--- /dev/null\n+++ b/a.py\n'+item['patch']
        self.assertTrue(research._complete(stats,[item],raw))
        self.assertFalse(research._complete(stats,[item],raw.split('@@')[0]))
        self.assertFalse(research._complete(stats,[dict(item,patch=None)],raw))
        self.assertFalse(research._complete(stats,[],raw))

    @patch('research._get',return_value={'private':True})
    def test_private_rejected(self,get):
        with self.assertRaises(ValueError):
            research.report('review','https://github.com/user/repo/pull/5')
        self.assertEqual(get.call_count,1)

    @patch('research._get')
    def test_readme_dates_and_conflict(self,get):
        row=dict(full_name='team/tools',private=False,archived=True,pushed_at='2025-05-08',
                 license={'spdx_id':'MIT'},description='A tool')
        get.side_effect=[dict(items=[row]),'## Tool\nRead local documents without sending files.',
                         [dict(tag_name='v2',published_at='2025-02-15',draft=False,prerelease=False)]]
        report=research.report('research','tools')
        for expected in ('Read local documents','2025-02-15','v2','封存','https://github.com/team/tools'):
            self.assertIn(expected,report)
