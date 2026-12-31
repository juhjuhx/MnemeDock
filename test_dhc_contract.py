import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class DHCContractFixtureTests(unittest.TestCase):
    def test_versioned_methods_and_reconnect_identity(self):
        contract = json.loads((ROOT / "docs/DHC-BRIDGE-V1.json").read_text())
        sequence = json.loads(
            (ROOT / "tests/fixtures/dhc-bridge-v1/sequence.json").read_text()
        )
        self.assertEqual(contract["contract"], "mnemedock.dhc.bridge")
        self.assertEqual(contract["version"], 1)
        self.assertEqual(
            set(contract["methods"]),
            {"capabilities", "draft", "dispatch", "status", "receipt", "cancel"},
        )
        draft, replay, dispatch, status, receipt = sequence[1:6]
        for entry in sequence[1:]:
            self.assertEqual(
                entry["request"]["operation_id"],
                "11111111111111111111111111111111"
                if entry["method"] != "cancel"
                else "33333333333333333333333333333333",
            )
            self.assertEqual(
                entry["request"]["correlation_id"], "22222222222222222222222222222222"
            )
        self.assertEqual(replay["request"], draft["request"])
        self.assertEqual(replay["response"], draft["response"])
        self.assertEqual(
            draft["response"]["dhc_job_id"], dispatch["request"]["dhc_job_id"]
        )
        self.assertEqual(
            dispatch["response"]["dhc_job_id"], status["request"]["dhc_job_id"]
        )
        self.assertEqual(status["response"]["state"], receipt["response"]["state"])
        self.assertEqual(contract["deployment"], "future-only")
