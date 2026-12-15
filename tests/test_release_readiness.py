from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/release-readiness.py"
COMMIT = "a" * 40


class ReleaseReadinessTest(unittest.TestCase):
    def invoke(self, checks=None, *, raw=None, strict=True):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "evidence.json"
            if raw is None:
                raw = json.dumps({"schema": 1, "candidate": COMMIT, "checks": checks or {},
                                  "known_limits": ["Development fixture only."]})
            path.write_text(raw, encoding="utf-8")
            cmd = [sys.executable, str(SCRIPT), str(path), "--commit", COMMIT]
            return subprocess.run(cmd + (["--require-complete"] if strict else []),
                                  text=True, capture_output=True, check=False)

    def test_partial_live_evidence_cannot_cover_install_or_secure_boot(self):
        row = {"status": "pass", "scope": "qemu-live", "source": "github-actions",
               "ref": "gh:run/123/job/456", "commit": COMMIT, "detail": "UEFI live boot"}
        result = self.invoke({"live_qemu_uefi": row})
        self.assertEqual(result.returncode, 2, result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc["checks"]["live_qemu_uefi"]["status"], "recorded_pass")
        self.assertIn("installer_qemu_write_reboot", doc["blockers"])
        self.assertIn("secure_boot_hardware", doc["blockers"])
        self.assertFalse(doc["release_authorized"])
        self.assertEqual(self.invoke({"secure_boot_hardware": row}).returncode, 1)
        self.assertEqual(self.invoke({"live_qemu_uefi": dict(row, commit="b"*40)}).returncode, 1)

    def test_complete_records_mean_only_manual_review(self):
        starter = json.loads(self.invoke(strict=False).stdout)
        checks = {}
        for name, row in starter["checks"].items():
            scope = row["scope"]
            hardware = scope.startswith("physical-")
            checks[name] = {"status": "pass", "scope": scope,
                            "source": "manual-test-report" if hardware else "github-actions",
                            "ref": "hardware:sample" if hardware else "gh:run/123/job/456",
                            "commit": COMMIT, "detail": "synthetic input for the checker"}
        result = self.invoke(checks)
        self.assertEqual(result.returncode, 0, result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc["readiness"], "manual_review_required")
        self.assertFalse(doc["release_authorized"])
        checks["lmr_update_rollback"]["status"] = "fail"
        self.assertEqual(self.invoke(checks).returncode, 2)

    def test_rejects_duplicate_or_oversized_input(self):
        self.assertIn("duplicate", self.invoke(raw='{"checks": {}, "checks": {}}').stderr)
        self.assertIn("exceeds", self.invoke(raw=" " * 65537).stderr)
