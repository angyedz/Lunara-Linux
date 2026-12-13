import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

BUILDER = Path(__file__).resolve().parents[1] / "scripts/stage-installer-payload.py"


class InstallerPayloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "rootfs"
        for path in ("boot", "etc/systemd/system/multi-user.target.wants", "run"):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        for path, data in (("boot/vmlinuz-1-test", b"kernel"), ("boot/initrd.img-1-test", b"initrd"),
                           ("run/not-persistent", b"ephemeral")):
            (self.root / path).write_bytes(data)
        (self.root / "etc/mtab").symlink_to("/proc/mounts")
        self.wants = "etc/systemd/system/multi-user.target.wants/lunara-smoke.service"
        (self.root / self.wants).symlink_to("../lunara-smoke.service")

    def cli(self, *args):
        return subprocess.run([sys.executable, str(BUILDER), str(self.root), *map(str, args)],
                              capture_output=True, text=True, env={**os.environ, "SOURCE_DATE_EPOCH": "1700000000"})

    def test_check_only_preserves_kernel_and_excludes_live_state(self):
        proc = self.cli("--check-source")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        plan = json.loads(proc.stdout)
        self.assertEqual(plan["kernel"], "boot/vmlinuz-1-test")
        self.assertEqual(plan["initrd"], "boot/initrd.img-1-test")
        self.assertEqual(set(plan["excludes"]), {self.wants, "run/not-persistent"})

    def configure_desktop_fixture(self):
        for name in ("usr/share/xsessions/plasmax11.desktop", "usr/bin/kwin_x11",
                     "usr/bin/plasmashell", "usr/bin/sddm"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
            if name.startswith("usr/bin/"):
                path.chmod(0o755)
        units = self.root / "etc/systemd/system"
        (units / "default.target").symlink_to("/usr/lib/systemd/system/graphical.target")
        (units / "display-manager.service").symlink_to("/usr/lib/systemd/system/sddm.service")

    def test_desktop_requires_ordinary_graphical_login_configuration(self):
        self.configure_desktop_fixture()
        proc = self.cli("--check-source", "--require-desktop")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = self.root / "etc/sddm.conf.d/99-lunara-preview.conf"
        path.parent.mkdir()
        path.write_text("[Autologin]\nUser=lunara\n")
        proc = self.cli("--check-source", "--require-desktop")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("live autologin override", proc.stderr)

    def test_desktop_refuses_nonexecutable_binary_and_wrong_boot_target(self):
        self.configure_desktop_fixture()
        binary = self.root / "usr/bin/kwin_x11"
        binary.chmod(0o644)
        proc = self.cli("--check-source", "--require-desktop")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing usable KDE login component", proc.stderr)
        binary.chmod(0o755)
        target = self.root / "etc/systemd/system/default.target"
        target.unlink()
        target.symlink_to("/usr/lib/systemd/system/multi-user.target")
        proc = self.cli("--check-source", "--require-desktop")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("does not select graphical.target", proc.stderr)

    def test_rejects_missing_initrd(self):
        (self.root / "boot/initrd.img-1-test").unlink()
        result = self.cli("--check-source")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing or unsafe", result.stderr)

    def test_rejects_escaping_link_and_fifo(self):
        invalid = self.root / "etc/invalid"
        invalid.symlink_to("../../outside")
        result = self.cli("--check-source")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("escapes rootfs", result.stderr)
        invalid.unlink()
        os.mkfifo(invalid)
        result = self.cli("--check-source")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported entry", result.stderr)

    def test_rejects_nested_mount_even_on_same_device(self):
        plan = runpy.run_path(str(BUILDER))["rootfs_plan"]
        with self.assertRaisesRegex(ValueError, "nested mount"):
            plan(self.root, f'1 2 0:1 / {self.root / "run"} rw - tmpfs tmpfs rw')

    def test_rejects_private_or_machine_state_and_in_place_staging(self):
        result = self.cli(self.root / "output")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("new directory outside the source rootfs", result.stderr)
        (self.root / "etc/machine-id").write_text("nonempty fixture")
        result = self.cli("--check-source")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("persistent /etc/machine-id", result.stderr)

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "needs squashfs-tools")
    def test_image_contains_exact_boot_and_is_reproducible(self):
        output = [self.work / "one", self.work / "two"]
        for path in output:
            proc = self.cli(path)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        images = [path / "filesystem.squashfs" for path in output]
        self.assertEqual(images[0].read_bytes(), images[1].read_bytes())
        manifest = json.loads((output[0] / "manifest.json").read_text())
        self.assertEqual(manifest["sha256"], hashlib.sha256(images[0].read_bytes()).hexdigest())
        gate = runpy.run_path(str(BUILDER.with_name("lunara-installer-write-gate.py")))
        accepted = gate["verify_payload"](output[0], os.geteuid())
        self.assertEqual(accepted["kernel_version"], "1-test")
        self.assertEqual(accepted["payload_sha256"], manifest["sha256"])
        self.assertEqual(subprocess.check_output(["unsquashfs", "-cat", str(images[0]), manifest["kernel"]]), b"kernel")
        self.assertEqual(subprocess.check_output(["unsquashfs", "-cat", str(images[0]), manifest["initrd"]]), b"initrd")
        for excluded in (self.wants, "run/not-persistent"):
            result = subprocess.run(["unsquashfs", "-cat", str(images[0]), excluded], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
