"""Provider-free regression checks for strict health and inventory evidence."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from readiness_guard import CORE_SIGNALS, findings

SCRIPT = Path(__file__).with_name("readiness_guard.py")


class StrictEvidenceTests(unittest.TestCase):
    def invoke(self, raw, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "response.json"
            path.write_text(raw, encoding="utf-8")
            return subprocess.run([sys.executable, str(SCRIPT), *args, str(path)],
                                  capture_output=True, text=True).returncode

    def test_inventory_single_object(self):
        self.assertEqual(self.invoke('{"providers":{}}', "--strict-object"), 0)

    def test_inventory_ambiguous_or_invalid(self):
        for raw in ('{}\n{}', '{"providers":{},"providers":{}}',
                    '{"providers":{"zoho":{"configured":false,"configured":true}}}',
                    '{"value":NaN}', '[]', '<html>', '{'):
            with self.subTest(raw=raw):
                self.assertNotEqual(self.invoke(raw, "--strict-object"), 0)

    def test_public_health_explicit_evidence(self):
        for marker, valid, invalid in (
                ("status", '{"status":"ok"}', ('{"status":"error"}', '{}', '{}\n{"status":"ok"}')),
                ("ok", '{"ok":true}', ('{"ok":1}', '{"ok":"true"}', '{"ok":false,"ok":true}'))):
            self.assertEqual(self.invoke(valid, "--public-health", marker), 0)
            for raw in invalid:
                with self.subTest(marker=marker, raw=raw):
                    self.assertNotEqual(self.invoke(raw, "--public-health", marker), 0)

    def test_recovery_requires_complete_positive_roster(self):
        data = {"signals": [{"name": n, "state": "OK"} for n in sorted(CORE_SIGNALS)]}
        self.assertEqual(findings(data, recovery=True), [])
        for state in ("UNKNOWN", "DEGRADED", "ACTION REQUIRED"):
            data["signals"][0]["state"] = state
            self.assertTrue(findings(data, recovery=True))
        self.assertTrue(findings({"signals": data["signals"][1:]}, recovery=True))

    def test_readiness_ambiguous_json(self):
        for raw in ('{"signals":[],"signals":[{"name":"Backup","state":"OK"}]}',
                    '{"signals":[{"name":"Backup","state":"ACTION REQUIRED","state":"OK"}]}',
                    '{"signals":[{"name":"Backup","state":"OK","age":NaN}]}'):
            self.assertNotEqual(self.invoke(raw), 0)


if __name__ == "__main__":
    unittest.main()
