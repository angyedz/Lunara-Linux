"""Contract tests for the blocked native Calamares candidate, not an installer run."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch


FIXTURE = Path(__file__).resolve().parents[1] / "installer/calamares-write"
JOB = FIXTURE / "jobs/lunara-fixture-prewrite/main.py"
ACCEPTED = {
    "schema": 1,
    "result": "admission-ok",
    "target": "/dev/vda",
    "size_bytes": 16 * 1024**3,
    "writes_performed": False,
    "kernel_version": "7.0.0-1-generic",
    "payload_sha256": "a" * 64,
}


def config(path):
    return json.loads((FIXTURE / path).read_text())


def load_job(globals_):
    module = types.SimpleNamespace(globalstorage=types.SimpleNamespace(value=globals_.get))
    spec = importlib.util.spec_from_file_location("prewrite_fixture", JOB)
    job = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"libcalamares": module}):
        spec.loader.exec_module(job)
    return job


def gate_output(changes=None):
    return "LUNARA_INSTALL_TEST_ADMISSION_OK " + json.dumps(ACCEPTED | (changes or {})) + "\n"


class CalamaresWriteCandidateTests(unittest.TestCase):
    def test_candidate_has_authentic_views_and_no_write_or_mount_jobs(self):
        settings = config("config/settings.conf")
        self.assertEqual(settings["sequence"], [
            {"show": ["welcome", "partition", "users", "summary"]},
            {"exec": ["lunara-fixture-prewrite"]},
        ])
        self.assertIs(settings["prompt-install"], True)
        self.assertIs(settings["dont-chroot"], False)
        self.assertIs(settings["oem-setup"], False)
        self.assertEqual(config("jobs/lunara-fixture-prewrite/module.desc"),
                         {"type": "job", "name": "lunara-fixture-prewrite",
                          "interface": "python", "script": "main.py"})

    def test_partition_and_account_do_not_preselect_erase_or_autologin(self):
        part = config("config/modules/partition.conf")
        self.assertEqual(part["initialPartitioningChoice"], "none")
        self.assertIs(part["allowManualPartitioning"], False)
        self.assertEqual(part["defaultPartitionTableType"], "gpt")
        self.assertEqual(part["availableFileSystemTypes"], ["ext4"])
        self.assertEqual(part["userSwapChoices"], ["none"])
        self.assertEqual(part["efiSystemPartition"], "/boot/efi")
        users = config("config/modules/users.conf")
        self.assertIs(users["setRootPassword"], False)
        self.assertIs(users["doAutologin"], False)
        self.assertNotIn("internet", config("config/modules/welcome.conf")["requirements"]["check"])
        self.assertEqual(config("config/modules/unpackfs.conf")["unpack"][0]["source"],
                         "/cdrom/lunara-installer/filesystem.squashfs")

    def test_refuses_wrong_user_and_autologin_before_invoking_gate(self):
        for globals_ in ({"username": "root"}, {"username": "lunara-install",
                                                "autoLoginUser": "lunara-install"}):
            with self.subTest(globals_=globals_):
                job = load_job(globals_)
                with patch.object(job.subprocess, "run") as process:
                    self.assertIn("refused", job.run()[0])
                    process.assert_not_called()

    def test_exact_fresh_admission_is_required_but_does_not_authorize_writes(self):
        job = load_job({"username": "lunara-install"})
        with patch.object(job.subprocess, "run", return_value=types.SimpleNamespace(stdout=gate_output())) as process:
            self.assertEqual(job.recheck_admission(), ACCEPTED)
            title, detail = job.run()
            self.assertIn("not enabled", title)
            self.assertIn("No installation was run", detail)
            self.assertEqual(process.call_count, 2)
            self.assertEqual(process.call_args.args[0], [
                "/usr/bin/python3", "/usr/lib/lunara/lunara-installer-write-gate.py",
                "--disposable-install-test", "--check-only",
            ])
            self.assertIs(process.call_args.kwargs["check"], True)

    def test_refuses_stale_or_unexpected_gate_response(self):
        job = load_job({"username": "lunara-install"})
        values = [gate_output({"size_bytes": 12 * 1024**3}), gate_output({"target": "/dev/sda"}),
                  gate_output({"writes_performed": 0}), gate_output({"schema": True}),
                  gate_output({"payload_sha256": "invalid"}), gate_output({"extra": 1}),
                  gate_output() + gate_output(), "disk appears ready\n"]
        for value in values:
            with self.subTest(value=value), patch.object(
                    job.subprocess, "run", return_value=types.SimpleNamespace(stdout=value)):
                self.assertIn("refused", job.run()[0])
        with patch.object(job.subprocess, "run", side_effect=subprocess.TimeoutExpired("gate", 150)):
            self.assertIn("refused", job.run()[0])
