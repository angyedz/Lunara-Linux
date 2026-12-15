from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/release-readiness.py"
COMMIT = "a" * 40
OFFLINE = {"virtual_nic_count": 0, "required_network_steps": False,
           "iso_detached_before_reboot": True, "ordinary_desktop_login": True}
FAILURES = {key: {"exit_code": 1, "success_reported": False, "diagnostic": "test fixture error"}
            for key in ("missing_or_corrupt_payload", "required_network_unavailable",
                        "insufficient_disk_space", "installed_target_unbootable")}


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
            if name in starter["claim_evidence"]:
                continue
            scope = row["scope"]
            hardware = scope.startswith("physical-")
            checks[name] = {"status": "pass", "scope": scope,
                            "source": "manual-test-report" if hardware else "github-actions",
                            "ref": "hardware:sample" if hardware else "gh:run/123/job/456",
                            "commit": COMMIT, "detail": "synthetic input for the checker"}
        checks["installer_qemu_offline_install"]["facts"] = OFFLINE
        checks["installer_qemu_failure_paths"]["facts"] = FAILURES
        result = self.invoke(checks)
        self.assertEqual(result.returncode, 0, result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc["readiness"], "manual_review_required")
        self.assertFalse(doc["release_authorized"])
        checks["lmr_update_rollback"]["status"] = "fail"
        self.assertEqual(self.invoke(checks).returncode, 2)

    def test_offline_claim_needs_no_nic_and_disk_only_login(self):
        row = self.fixture_row(OFFLINE)
        result = self.invoke({"installer_qemu_offline_install": row})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("installer_qemu_offline_install", json.loads(result.stdout)["blockers"])
        for bad in (dict(OFFLINE, virtual_nic_count=1), dict(OFFLINE, ordinary_desktop_login=False)):
            self.assertEqual(self.invoke({"installer_qemu_offline_install": dict(row, facts=bad)}).returncode, 1)

    def test_silent_failure_is_not_proof(self):
        scenario = "missing_or_corrupt_payload"
        for bad in ({"exit_code": 0}, {"success_reported": True}, {"diagnostic": " "}):
            facts = dict(FAILURES, **{scenario: dict(FAILURES[scenario], **bad)})
            self.assertEqual(self.invoke({"installer_qemu_failure_paths": self.fixture_row(facts)}).returncode, 1)

    def test_low_memory_and_nvidia_claims_require_separate_evidence(self):
        facts = dict(OFFLINE, memory_mib=2048, peak_ram_mib=1900, peak_swap_mib=32, swap_policy="zram")
        observed = self.invoke({"installer_qemu_2g_claim": self.fixture_row(facts)})
        self.assertEqual(json.loads(observed.stdout)["claim_evidence"]["installer_qemu_2g_claim"], "recorded_pass")
        facts["memory_mib"] = 3072
        self.assertEqual(self.invoke({"installer_qemu_2g_claim": self.fixture_row(facts)}).returncode, 1)
        gpu = {"gpu_vendor": "NVIDIA", "boot_mode": "installed", "gpu_model": "fixture",
               "normal_desktop_visible": True, "safe_graphics_desktop_visible": True,
               "driver_version": "fixture", "session_type": "x11"}
        self.assertEqual(self.invoke({"installed_nvidia_claim": self.fixture_row(gpu)}).returncode, 1)
        physical = dict(self.fixture_row(gpu), scope="physical-hardware", source="manual-test-report",
                        ref="hardware:fixture")
        result = self.invoke({"installed_nvidia_claim": physical})
        self.assertEqual(json.loads(result.stdout)["claim_evidence"]["installed_nvidia_claim"], "recorded_pass")
        gpu["safe_graphics_desktop_visible"] = False
        self.assertEqual(self.invoke({"installed_nvidia_claim": physical}).returncode, 1)

    @staticmethod
    def fixture_row(facts):
        return {"status": "pass", "scope": "qemu-installer-fixture", "source": "github-actions",
                "ref": "gh:run/123/job/456", "commit": COMMIT, "detail": "synthetic input", "facts": facts}

    def test_rejects_duplicate_or_oversized_input(self):
        self.assertIn("duplicate", self.invoke(raw='{"checks": {}, "checks": {}}').stderr)
        self.assertIn("exceeds", self.invoke(raw=" " * 65537).stderr)
