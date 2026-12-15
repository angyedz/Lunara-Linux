"""Exercise the same read-only planner entry point the GUI and TTY use."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "installer/plan/plan.py"
ARGS = ("--profile", "ready-to-use", "--locale", "en_US.UTF-8",
        "--keyboard", "us", "--target", "defer")


def call(*args, data=""):
    return subprocess.run([sys.executable, "-I", "-B", str(PLAN), *args],
                          input=data, text=True, capture_output=True, timeout=10)


class InstallerPlan(unittest.TestCase):
    def test_round_trip_no_target_does_not_authorize_writes(self):
        plan = call("--dry-run", *ARGS)
        self.assertEqual(plan.returncode, 0, plan.stderr)
        parsed = json.loads(plan.stdout)
        self.assertIs(parsed["writes_authorized"], False)
        self.assertEqual(parsed["target"], {"id": "defer", "path_hint": None,
                                             "expected_serial": None, "observed": False})
        checked = call("--validate-plan", data=plan.stdout)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(checked.stdout, plan.stdout)

    def test_rejects_bad_target_and_non_tty_input(self):
        self.assertEqual(call("--dry-run", *ARGS[:-1], "/dev/sda").returncode, 2)
        self.assertEqual(call("--dry-run", data="1\n1\n1\n1\n").returncode, 2)

    def test_fixture_plan_cannot_be_promoted_or_swapped(self):
        plan = json.loads(call("--dry-run", *ARGS[:-1], "fixture-vda").stdout)
        self.assertEqual(plan["target"]["expected_serial"], "lunara-install-ci")
        for patch in ({"writes_authorized": True}, {"writes_authorized": 0},
                      {"target": dict(plan["target"], observed=True)},
                      {"target": dict(plan["target"], path_hint="/dev/sda")},
                      {"command": ["anything"]}):
            with self.subTest(patch=patch):
                result = call("--validate-plan", data=json.dumps(dict(plan, **patch)))
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_rejects_duplicate_and_oversized_input(self):
        self.assertEqual(call("--validate-plan", data='{"schema":1,"schema":1}').returncode, 2)
        self.assertEqual(call("--validate-plan", data=" " * 16385).returncode, 2)

    @unittest.skipUnless(shutil.which("script"), "needs util-linux script for actual TTY")
    def test_real_tty_can_retry_and_cancel_before_any_plan(self):
        command = shlex.join([sys.executable, "-I", "-B", str(PLAN), "--dry-run"])
        args = ["script", "-qec", command, "/dev/null"]
        result = subprocess.run(args, input="99\n2\n2\n2\n1\n", text=True,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Not a listed choice", result.stdout)
        output = next(line for line in result.stdout.splitlines() if line.startswith("{"))
        plan = json.loads(output)
        self.assertEqual((plan["profile"], plan["locale"], plan["keyboard"]),
                         ("build-my-system", "ru_RU.UTF-8", "ru"))
        self.assertIs(plan["writes_authorized"], False)
        aborted = subprocess.run(args, input="0\n", text=True, capture_output=True, timeout=10)
        self.assertEqual(aborted.returncode, 130)
        self.assertNotIn('"schema"', aborted.stdout)
