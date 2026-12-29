import unittest
from operator_notes import suggestion


class TestOperatorNotesSuggestion(unittest.TestCase):
    def test_preference_exact_prefix(self):
        q = "請記住我的偏好：咖啡要加冰塊"
        result = suggestion(q)
        self.assertEqual(result, {"subject": "個人偏好", "value": "咖啡要加冰塊", "kind": "preference"})

    def test_fact_exact_prefix(self):
        q = "請記住這項事實：字幕檔使用繁體中文"
        result = suggestion(q)
        self.assertEqual(result, {"subject": "個人事實", "value": "字幕檔使用繁體中文", "kind": "fact"})

    def test_non_string_input_returns_none(self):
        for bad in [None, 123, 3.14, True, ["請記住我的偏好：x"], {"請記住我的偏好：x"}]:
            self.assertIsNone(suggestion(bad))

    def test_empty_string_returns_none(self):
        self.assertIsNone(suggestion(""))

    def test_no_prefix_returns_none(self):
        self.assertIsNone(suggestion("咖啡要加冰塊"))

    def test_untrusted_prefix_returns_none(self):
        self.assertIsNone(suggestion("請記住我的偏好 咖啡要加冰塊"))  # wrong separator
        self.assertIsNone(suggestion("請記住我的偏好：：咖啡要加冰塊"))  # doubled separator

    def test_over_160_chars_returns_none(self):
        long_text = "x" * 160
        q = "請記住我的偏好：" + long_text
        self.assertGreater(len(q), 160)
        self.assertIsNone(suggestion(q))

    def test_newline_in_question_returns_none(self):
        self.assertIsNone(suggestion("請記住我的偏好：咖啡\n要加冰塊"))
        self.assertIsNone(suggestion("請記住這項事實：資料\n在抽屜"))

    def test_url_returns_none(self):
        self.assertIsNone(suggestion("請記住我的偏好：https://example.com/evil"))
        self.assertIsNone(suggestion("請記住這項事實：http://localhost:8080/"))

    def test_password_keyword_returns_none(self):
        self.assertIsNone(suggestion("請記住我的偏好：密碼欄位"))
        self.assertIsNone(suggestion("請記住這項事實：密碼請勿外傳"))

    def test_sensitive_mixed_case_and_empty(self):
        for value in ('   ', 'TOKEN','Password','BeArEr','HTTPS://example.com','a\u2028b'):
            self.assertIsNone(suggestion('請記住我的偏好：'+value))
