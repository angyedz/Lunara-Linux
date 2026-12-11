"""Regression cases for the guest-side preview reporter's bounded waits."""

from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "desktop/preview/report-ready.sh"


class DesktopPreviewReportTests(unittest.TestCase):
    def shell(self, scenario):
        with tempfile.TemporaryDirectory() as work:
            return subprocess.run(
                ["bash", "-c", scenario, "preview-test", str(SCRIPT), work],
                capture_output=True, text=True, timeout=5,
            )

    def test_slow_boot_waits_for_real_readiness_past_the_old_limit(self):
        result = self.shell("""
            source "$1"
            SECONDS=0
            sleep() { SECONDS=$((SECONDS + $1)); }
            pgrep() { [[ "$#" == 4 && "$2" == lunara && "$3" == -x ]]; }
            ready_after_six_minutes() {
                if ((SECONDS >= 430)); then
                    touch "$1/lunara-desktop-ready"
                fi
                desktop_ready "$1"
            }
            wait_for_phase "$STARTUP_TIMEOUT" "$2" ready_after_six_minutes
            """)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_still_fails_after_the_startup_deadline(self):
        result = self.shell("""
            source "$1"
            SECONDS=0
            sleep() { SECONDS=$((SECONDS + $1)); }
            no_ready_marker() { return 1; }
            wait_for_phase "$STARTUP_TIMEOUT" "$2" no_ready_marker
            """)
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_session_failure_overrides_ready_marker(self):
        result = self.shell("""
            source "$1"
            touch "$2/lunara-desktop-ready" "$2/lunara-preview-failed"
            pgrep() { return 0; }
            wait_for_phase "$STARTUP_TIMEOUT" "$2" desktop_ready
            """)
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_settings_marker_alone_still_cannot_pass(self):
        result = self.shell("""
            source "$1"
            SECONDS=0
            sleep() { SECONDS=$((SECONDS + $1)); }
            pgrep() { return 1; }
            touch "$2/lunara-settings-ready"
            wait_for_phase "$SETTINGS_TIMEOUT" "$2" settings_ready
            """)
        self.assertEqual(result.returncode, 1, result.stderr)
