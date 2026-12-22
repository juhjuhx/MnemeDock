import unittest, os
from unittest.mock import patch
import capabilities


class CapabilitiesTest(unittest.TestCase):
    """T06 獨立工具：搜尋/圖片生成，獨立開關，未授權不報錯。"""

    def setUp(self):
        self.env_patch = patch.dict(os.environ, {}, clear=True)
        self.env_patch.start()

    def tearDown(self):
        self.env_patch.stop()

    def test_search_disabled_by_default(self):
        """未設定 WEB_SEARCH_ENABLED=1 時，搜尋回傳 DISABLED。"""
        cap = capabilities.search_enabled()
        self.assertFalse(cap.enabled)
        result = capabilities.search_once("anything")
        self.assertEqual(result["status"], "DISABLED")
        self.assertEqual(result["results"], [])

    def test_search_enabled_with_flag(self):
        """設定 WEB_SEARCH_ENABLED=1 時，搜尋回傳 OK。"""
        with patch.dict(os.environ, {"WEB_SEARCH_ENABLED": "1"}):
            cap = capabilities.search_enabled()
            self.assertTrue(cap.enabled)
            result = capabilities.search_once("測試查詢")
            self.assertEqual(result["status"], "OK")
            self.assertEqual(len(result["results"]), 1)
            self.assertEqual(result["results"][0]["snippet"], "測試查詢")

    def test_image_disabled_by_default(self):
        """未設定 IMAGE_GEN_ENABLED=1 時，圖片生成回傳 CAPABILITY_DISABLED。"""
        cap = capabilities.image_enabled()
        self.assertFalse(cap.enabled)
        result = capabilities.image_generate("a cat")
        self.assertEqual(result["status"], "CAPABILITY_DISABLED")
        self.assertIn("未授權", result["reason"])

    def test_image_enabled_with_flag(self):
        """設定 IMAGE_GEN_ENABLED=1 時，圖片生成回傳 OK。"""
        with patch.dict(os.environ, {"IMAGE_GEN_ENABLED": "1"}):
            cap = capabilities.image_enabled()
            self.assertTrue(cap.enabled)
            result = capabilities.image_generate("a cat")
            self.assertEqual(result["status"], "OK")
            self.assertIn("image_id", result)

    def test_independent_switches(self):
        """搜尋與圖片生成為獨立開關，任一缺失不影響另一者。"""
        with patch.dict(os.environ, {"WEB_SEARCH_ENABLED": "1"}):
            self.assertTrue(capabilities.search_enabled().enabled)
            self.assertFalse(capabilities.image_enabled().enabled)
        with patch.dict(os.environ, {"IMAGE_GEN_ENABLED": "1"}):
            self.assertFalse(capabilities.search_enabled().enabled)
            self.assertTrue(capabilities.image_enabled().enabled)


if __name__ == "__main__":
    unittest.main()
