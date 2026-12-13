import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "installer/installed-test"

with patch.object(sys, "path", [str(ROOT), *sys.path]):
    spec = importlib.util.spec_from_file_location("greeter_ready", ROOT / "greeter-ready.py")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)


class InstalledGreeterTests(unittest.TestCase):
    def event(self, *, exe="/usr/bin/sddm-greeter-qt6", uid="108", msg=None):
        return json.dumps({"_EXE": exe, "_UID": uid, "MESSAGE": msg or probe.EVENT})

    def test_only_exact_focused_event_from_real_greeter_is_accepted(self):
        negatives = [
            self.event(uid="1000"),
            self.event(exe="/usr/bin/logger"),
            self.event(msg="mention " + probe.EVENT),
            json.dumps([probe.EVENT]),
            "malformed",
        ]
        self.assertFalse(probe.reports_ready("\n".join(negatives), 108))
        self.assertTrue(probe.reports_ready(self.event(msg="qml: " + probe.EVENT), 108))

    def test_serial_relay_checks_vm_and_storage_first(self):
        with patch.object(probe.check, "check_vm", side_effect=probe.check.Refused("bad DMI")), \
                patch.object(probe, "greeter_events") as read:
            with self.assertRaisesRegex(probe.check.Refused, "bad DMI"):
                probe.relay()
            read.assert_not_called()

    def test_fixture_unit_is_gated_and_emits_readiness_before_acceptance(self):
        text = (ROOT / "probe.service").read_text()
        self.assertIn("ConditionKernelCommandLine=lunara.installer=installed-test", text)
        self.assertLess(text.index("/greeter-ready.py"), text.index("/check.py"))
        self.assertLess(text.index("/check.py"), text.index("poweroff"))
        conf = (ROOT / "sddm-fixture.conf").read_text()
        self.assertNotIn("[Autologin]", conf)
