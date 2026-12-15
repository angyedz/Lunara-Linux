from contextlib import contextmanager, redirect_stdout
import importlib.util
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lpkg_install_ui_fixture", ROOT / "lpkg/lpkg.py")
lpkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lpkg)


class Output(StringIO):
    def isatty(self):
        return True


@contextmanager
def lock():
    yield


class InstallUITest(unittest.TestCase):
    def transaction(self, *, tty=True, env=None, local=False, yes=False, abort=False):
        rendered = Output() if tty else StringIO()
        runtime = types.SimpleNamespace(Store=lambda: types.SimpleNamespace(lock=lock, entries=list), Error=ValueError)
        guard = types.SimpleNamespace(check_plan=unittest.mock.Mock())

        def prepare(args, entries, archive):
            self.assertEqual(archive, Path("/stage/input.deb"))
            return [args[0], "-o", "DPkg::Pre-Install-Pkgs::=test-hook", *args[1:]]

        args = [lpkg.APT] + (["-y"] if yes else []) + ["--no-remove", "install", "--", "hello"]
        with patch.dict(sys.modules, {"runtime": runtime, "apt_guard": guard,
                                      "local_deb": types.SimpleNamespace(prepare=prepare)}), \
                patch.dict(os.environ, env or {"TERM": "xterm"}, clear=True), \
                patch.object(sys, "stdin", Output()), redirect_stdout(rendered), \
                patch.object(lpkg, "run", side_effect=subprocess.CalledProcessError(100, lpkg.APT)
                             if abort else None) as apt:
            if abort:
                with self.assertRaises(subprocess.CalledProcessError):
                    lpkg.apt_apply(args)
            else:
                lpkg.apt_apply(args, Path("/stage/input.deb") if local else None)
        apt.assert_called_once()
        if not local:
            guard.check_plan.assert_called_once_with(args, [])
        return rendered.getvalue(), apt.call_args.args[0]

    def test_terminal_uses_short_phases_and_real_apt_options(self):
        out, argv = self.transaction()
        self.assertIn("\x1b[1;36m::\x1b[0m Preparing package transaction", out)
        self.assertIn("Package changes", out)
        self.assertIn("Transaction complete", out)
        self.assertIn("Dpkg::Progress-Fancy=1", argv)
        self.assertNotIn("-y", argv)
        self.assertEqual(argv[-4:], ["--no-remove", "install", "--", "hello"])

    def test_plain_terminal_respects_no_color_and_dumb_term(self):
        for env in ({"TERM": "xterm", "NO_COLOR": ""}, {"TERM": "dumb"}):
            out, argv = self.transaction(env=env)
            self.assertNotIn("\x1b", out)
            self.assertIn(":: Preparing package transaction", out)
            self.assertIn("Dpkg::Progress-Fancy=0", argv)

    def test_piped_install_preserves_apt_arguments_and_output(self):
        out, argv = self.transaction(tty=False, yes=True)
        self.assertEqual(out, "")
        self.assertEqual(argv, [lpkg.APT, "-y", "--no-remove", "install", "--", "hello"])

    def test_local_install_preserves_unpack_hook_and_explicit_yes(self):
        _, argv = self.transaction(local=True, yes=True)
        self.assertIn("DPkg::Pre-Install-Pkgs::=test-hook", argv)
        self.assertEqual(argv.count("-y"), 1)

    def test_declined_or_failed_transaction_has_no_success_line(self):
        out, _ = self.transaction(abort=True)
        self.assertNotIn("Transaction complete", out)
