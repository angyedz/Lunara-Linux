"""Contract checks for the dedicated unprivileged Live terminal."""
from pathlib import Path
import subprocess
import unittest


REPO = Path(__file__).resolve().parents[1]
LIVE = REPO / "installer/live"
SCRIPT = LIVE / "tty-shell.sh"


class LiveTTYTests(unittest.TestCase):
    def test_exact_casper_tty_mode_only(self):
        # Exercise the exact parser used before Bash, without changing or
        # reading the runner's boot flags or requiring a VM for unit tests.
        code, rest = SCRIPT.read_text().split("\nrefuse() {\n", 1)
        self.assertIn('allow_live_tty $cmdline || refuse', rest)
        cases = (
            (["boot=casper", "quiet", "lunara.install=tty"], 0),
            (["boot=casper", "lunara.install=graphical"], 1),
            (["lunara.install=tty"], 1),
            (["boot=casper"], 1),
            (["boot=casper", "boot=other", "lunara.install=tty"], 1),
            (["boot=casper", "boot=casper", "lunara.install=tty"], 1),
            (["boot=casper", "lunara.install=tty", "lunara.install=tty"], 1),
            (["boot=casper", "lunara.install=tty", "lunara.install=graphical"], 1),
            (["boot=casper", "lunara.install=tty-suffixed"], 1),
        )
        for tokens, expected in cases:
            with self.subTest(tokens=tokens):
                result = subprocess.run(
                    ["/bin/sh", "-c", code + '\nallow_live_tty "$@"', "--", *tokens],
                    check=False,
                )
                self.assertEqual(result.returncode, expected)

    def test_nonfixture_runner_does_not_get_a_shell_or_greeting(self):
        result = subprocess.run(["/bin/sh", str(SCRIPT)], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=5, check=False)
        self.assertEqual(result.returncode, 64)
        self.assertEqual(result.stdout, "")
        self.assertIn("Lunara Live terminal refused:", result.stderr)

    def test_unit_executes_direct_shell_without_login_program_or_capabilities(self):
        unit = (LIVE / "lunara-live-tty.service").read_text()
        settings = set(unit.splitlines())
        self.assertTrue({
            "ConditionKernelCommandLine=boot=casper", "ConditionKernelCommandLine=lunara.install=tty",
            "User=lunara", "Environment=HOME=/home/lunara", "TTYPath=/dev/tty1",
            "StandardInput=tty-force", "NoNewPrivileges=yes", "CapabilityBoundingSet=",
            "AmbientCapabilities=", "ExecStart=/usr/lib/lunara/live-tty-shell",
        } <= settings)
        self.assertNotIn("agetty", unit)
        self.assertNotIn("PAMName=", unit)
        configure = (REPO / "desktop/preview/configure.sh").read_text()
        self.assertIn('install -Dm755 "$live/tty-shell.sh" "$root/usr/lib/lunara/live-tty-shell"', configure)
        self.assertNotIn('tty-greeting.sh', configure)
