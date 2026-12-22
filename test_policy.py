import unittest, time
from unittest.mock import patch
import policy


class PolicyGrantTest(unittest.TestCase):
    def setUp(self):
        self.p = policy.Policy()

    def test_issue_valid_grant(self):
        g = self.p.issue(
            "g1", policy.DATA_PRIVATE, "localhost:8435",
            frozenset({"chat"}), 100, 300)
        self.assertEqual(g.grant_id, "g1")
        self.assertTrue(g.valid())
        self.assertTrue(g.allows("chat", policy.DATA_PRIVATE, "localhost:8435"))

    def test_grant_cannot_escalate(self):
        g = self.p.issue(
            "g1", policy.DATA_PRIVATE, "localhost:8435",
            frozenset({"chat"}), 100, 300)
        # 私有資料不可當成公共資料送給其他目的地
        self.assertFalse(g.allows("chat", policy.DATA_PRIVATE, "other.host"))
        # 不在白名單的工具不被允許
        self.assertFalse(g.allows("shell", policy.DATA_PRIVATE, "localhost:8435"))

    def test_revocation(self):
        self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 100, 300)
        self.p.revoke("g1")
        with self.assertRaises(policy.PolicyError):
            self.p.check("g1", "chat", policy.DATA_PUBLIC, "d")

    def test_expiry(self):
        self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 100, 1)
        with patch("time.time", return_value=time.time() + 2):
            with self.assertRaises(policy.PolicyError):
                self.p.check("g1", "chat", policy.DATA_PUBLIC, "d")

    def test_budget_range(self):
        # budget 必須大於 0
        with self.assertRaises(policy.PolicyError):
            self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 0, 300)
        # budget 可正常使用
        g = self.p.issue("g2", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 50, 300)
        self.assertTrue(g.valid())

    def test_unknown_grant(self):
        with self.assertRaises(policy.PolicyError):
            self.p.check("nope", "chat", policy.DATA_PUBLIC, "d")

    def test_invalid_destination_url(self):
        with self.assertRaises(policy.PolicyError):
            self.p.issue("g1", policy.DATA_PUBLIC, "https://evil.example",
                         frozenset({"chat"}), 100, 300)

    def test_invalid_tool(self):
        with self.assertRaises(policy.PolicyError):
            self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"shell"}), 100, 300)

    def test_invalid_data_level(self):
        with self.assertRaises(policy.PolicyError):
            self.p.issue("g1", "top-secret", "d", frozenset({"chat"}), 100, 300)

    def test_redact_secrets(self):
        out = self.p.redact("key=sk-123 and token=ghp_abc")
        self.assertNotIn("sk-", out)
        self.assertNotIn("ghp_", out)
        self.assertIn("[REDACTED]", out)

    def test_redact_rejects_url(self):
        with self.assertRaises(policy.PolicyError):
            self.p.redact("see https://evil.example")

    def test_data_level_downgrade_ok(self):
        # 公共資料授權可以處理公共資料
        g = self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 100, 300)
        self.assertTrue(g.allows("chat", policy.DATA_PUBLIC, "d"))
        # 公共授權不能處理私有資料
        self.assertFalse(g.allows("chat", policy.DATA_PRIVATE, "d"))

    def test_grant_id_reuse(self):
        self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"chat"}), 100, 300)
        # 重複 issue 同一 grant_id 會覆蓋（可逆的設計）
        self.p.issue("g1", policy.DATA_PUBLIC, "d", frozenset({"review"}), 100, 300)
        with self.assertRaises(policy.PolicyError):
            self.p.check("g1", "chat", policy.DATA_PUBLIC, "d")


if __name__ == "__main__":
    unittest.main()
