from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVERS = ROOT / "installer/drivers/plan.py"
KERNELS = ROOT / "installer/plan/kernels.py"


def call(script, values):
    return subprocess.run([sys.executable, "-B", str(script)], input=json.dumps(values),
                          capture_output=True, text=True, timeout=10)


class Plans(unittest.TestCase):
    def driver(self):
        return {"schema": 1, "target_kernel": "7.0.0-42-generic", "secure_boot": "enabled",
                "gpus": [{"slot": "0000:01:00.0", "pci_id": "10de:1234", "attachment": "internal"}],
                "candidate": {"provider": "ubuntu-archive", "pci_id": "10de:1234",
                              "kernel_abi": "7.0.0-42-generic", "driver_package": "nvidia-driver-580-open",
                              "module_package": "linux-modules-nvidia-580-open-7.0.0-42-generic",
                              "module_signature": "trusted"}}

    def kernel(self):
        return {"schema": 1, "suite": "resolute", "previous": None,
                "ga": {"meta": "linux-image-generic", "abi": "7.0.0-42-generic",
                       "pocket": "resolute-security", "available_offline": True},
                "hwe": {"meta": "linux-image-generic-hwe-26.04", "abi": "7.0.0-42-generic",
                        "pocket": "resolute-updates", "available_offline": True}}

    def planned(self, script, fixture):
        result = call(script, fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertFalse(plan["apply_allowed"])
        return plan

    def transition(self):
        facts = self.driver()
        data = self.kernel()
        data["ga"]["abi"] = "6.17.0-42-generic"  # illustrative older GA fixture
        plan = self.planned(KERNELS, data)
        self.assertEqual(plan["default"]["abi"], facts["target_kernel"])
        fallback = plan["fallback"]["abi"]
        release = "580.123.45"
        return dict(facts, schema=2, fallback_kernel=fallback, userspace_release=release, modules=[
            {"abi": abi, "package": "linux-modules-nvidia-580-open-" + abi, "release": release,
             "provider": "ubuntu-archive", "signature": "trusted"}
            for abi in (facts["target_kernel"], fallback)
        ])

    def test_both_exact_kernels_match_the_full_resolved_driver_release(self):
        facts = self.transition()
        plan = self.planned(DRIVERS, facts)
        self.assertEqual(plan["status"], "candidate-only")
        self.assertEqual(plan["checked_module_abis"], [facts["target_kernel"], facts["fallback_kernel"]])
        self.assertEqual(len(plan["proposed_packages"]), 3)
        self.assertFalse(plan["graphics_boot_verified"])

    def test_missing_old_or_untrusted_fallback_defers_the_whole_transaction(self):
        for action, expected in (
                ("missing", "fallback-nvidia-module-missing"),
                ("point-release", "fallback-nvidia-module-userspace-release-mismatch"),
                ("signing", "fallback-nvidia-module-package-or-trust-mismatch")):
            with self.subTest(action=action):
                facts = self.transition()
                if action == "missing":
                    facts["modules"].pop()
                elif action == "point-release":
                    facts["modules"][1]["release"] = "580.123.44"
                else:
                    facts["modules"][1]["signature"] = "unverified"
                plan = self.planned(DRIVERS, facts)
                self.assertEqual(plan["reason"], expected)
                self.assertEqual(plan["proposed_packages"], [])

    def test_same_abi_alias_or_missing_fallback_does_not_count_as_recovery(self):
        for same in (True, False):
            facts = self.transition()
            facts["modules"].pop()
            facts["fallback_kernel"] = facts["target_kernel"] if same else None
            plan = self.planned(DRIVERS, facts)
            self.assertIsNone(plan["fallback_kernel"])
            self.assertEqual(plan["reason"], "no-distinct-recovery-kernel")
            self.assertEqual(plan["proposed_packages"], [])

    def test_no_guessing_from_series_or_ambiguous_evidence(self):
        facts = self.transition()
        facts["userspace_release"] = "580"
        self.assertEqual(call(DRIVERS, facts).returncode, 2)
        facts = self.transition()
        facts["modules"][1] = facts["modules"][0].copy()
        self.assertEqual(call(DRIVERS, facts).returncode, 2)
        facts = self.transition()
        facts["modules"][0]["release"] = "580.122.45"
        plan = self.planned(DRIVERS, facts)
        self.assertEqual(plan["reason"], "default-nvidia-module-userspace-release-mismatch")
        self.assertEqual(plan["proposed_packages"], [])

    def test_driver_only_matches_exact_signed_archive_pair(self):
        facts = self.driver()
        self.assertEqual(self.planned(DRIVERS, facts)["status"], "candidate-only")
        for key, wrong in (("module_package", "linux-modules-nvidia-580-7.0.0-42-generic"),
                           ("kernel_abi", "7.0.0-41-generic"), ("provider", "other"),
                           ("pci_id", "10de:0000"), ("module_signature", "unverified")):
            fixture = deepcopy(facts)
            fixture["candidate"][key] = wrong
            self.assertEqual(self.planned(DRIVERS, fixture)["proposed_packages"], [])

    def test_driver_defers_hybrid_external_and_unknown_secure_boot(self):
        variants = [self.driver() for _ in range(3)]
        variants[0]["gpus"].append({"slot": "0000:00:02.0", "pci_id": "8086:5678", "attachment": "internal"})
        variants[1]["gpus"][0]["attachment"] = "external"
        variants[2]["secure_boot"] = "unknown"
        for fixture in variants:
            self.assertEqual(self.planned(DRIVERS, fixture)["status"], "review-required")

    def test_identical_hwe_is_not_a_second_kernel(self):
        data = self.kernel()
        plan = self.planned(KERNELS, data)
        self.assertEqual(plan["default"]["track"], "ga")
        self.assertIsNone(plan["fallback"])
        data["previous"] = {"abi": "7.0.0-41-generic", "boot_observed": True, "archive_supported": True}
        self.assertEqual(self.planned(KERNELS, data)["fallback"]["track"], "previous-tested")
        data["previous"]["boot_observed"] = False
        self.assertIsNone(self.planned(KERNELS, data)["fallback"])

    def test_distinct_hwe_requires_offline_packages_and_published_pocket(self):
        data = self.kernel()
        data["hwe"]["abi"] = "7.1.0-12-generic"  # hypothetical fixture, not an archive claim
        plan = self.planned(KERNELS, data)
        self.assertEqual(plan["default"]["track"], "hwe")
        self.assertEqual(plan["fallback"]["track"], "ga")
        self.assertFalse(plan["boot_verified"])
        data["hwe"]["available_offline"] = False
        self.assertEqual(self.planned(KERNELS, data)["default"]["track"], "ga")
        data["hwe"]["pocket"] = "resolute-proposed"
        self.assertEqual(call(KERNELS, data).returncode, 2)
