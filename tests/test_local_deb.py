import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "lpkg"))
import lpkg
import local_deb
import runtime

PACKAGE_LOCK = lpkg.package_lock


@unittest.skipUnless(Path("/usr/bin/apt-get").is_file() and Path(local_deb.DPKG_DEB).is_file(),
                     "APT and dpkg-deb required")
class LocalDebTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def build(self, name="lunara-local-test", version="1", dependency="", tag=""):
        source = self.root / ("tree" + name + version + tag)
        control = source / "DEBIAN"
        control.mkdir(parents=True)
        (control / "control").write_text(
            f"Package: {name}\nVersion: {version}\nArchitecture: all\n"
            f"Maintainer: Test <test@example.test>\nDescription: fixture {tag}\n"
            + (f"Depends: {dependency}\n" if dependency else ""))
        path = self.root / (name + tag + ".deb")
        subprocess.run([local_deb.DPKG_DEB, "--root-owner-group", "--build", str(source), str(path)],
                       check=True, stdout=subprocess.DEVNULL)
        return path

    def test_cli_classification_and_stable_staging(self):
        original = self.build()
        old = original.read_bytes()
        with patch.object(lpkg, "STATE", self.root), patch.object(lpkg, "require_root"), \
                patch.object(lpkg, "package_lock", side_effect=lambda: PACKAGE_LOCK(self.root)), \
                patch.object(lpkg, "apt_apply") as apply, \
                patch.object(sys, "argv", ["lpkg", "install", "-y", str(original)]):
            def inspect(args, local_deb):
                original.write_bytes(b"replacement")
                self.assertEqual(local_deb.read_bytes(), old)
                self.assertEqual(args, [lpkg.APT, "-y", "--no-remove", "install", "--", str(local_deb)])
            apply.side_effect = inspect
            lpkg.main()
        apply.assert_called_once()
        self.assertEqual(list(self.root.glob(".local-deb-*")), [])

    def test_refuses_unsafe_or_ambiguous_input(self):
        fake = self.root / "fifo.deb"
        os.mkfifo(fake)
        link = self.root / "link.deb"
        link.symlink_to(self.build())
        with patch.object(lpkg, "STATE", self.root), patch.object(lpkg, "apt_apply") as apply:
            for args in ([str(fake)], [str(link)], [str(link), "bash"],
                         ["https://example.test/a.deb"], ["somedir/a.deb"]):
                with self.subTest(args=args), self.assertRaises((lpkg.Error, OSError)):
                    lpkg.install_request(args)
            with patch.object(lpkg, "apt_install") as named:
                lpkg.install_request(["bash"], yes=True)
                named.assert_called_once_with(["bash"], yes=True)
            apply.assert_not_called()

    def test_real_apt_resolves_dependency_and_pre_unpack_guard(self):
        local = self.build(dependency="lunara-dependency-test (= 2)")
        dep = self.build("lunara-dependency-test", "2")
        wrong = self.build("lunara-dependency-test", "3", tag="-wrong")
        other = self.build(tag="-different-bytes")
        for d in ("lists/partial", "archives/partial"):
            (self.root / d).mkdir(parents=True)
        isolated_config = self.root / "apt.conf"
        (self.root / "no-config-parts").mkdir()
        isolated_config.write_text(f'Dir::Etc::parts "{self.root}/no-config-parts";\nDir::Etc::main "-";\n')
        configure = patch.dict(os.environ, {"APT_CONFIG": str(isolated_config)})
        configure.start()
        self.addCleanup(configure.stop)
        (self.root / "status").touch()
        (self.root / "sources").write_text(f"deb [trusted=yes] file:{self.root} ./\n")
        package = subprocess.check_output([local_deb.DPKG_DEB, "--field", str(dep)], text=True)
        (self.root / "Packages").write_text(
            package + f"Filename: ./{dep.name}\nSize: {dep.stat().st_size}\n"
            f"SHA256: {local_deb.digest(dep)}\n\n")
        config = [
            "-o", "Debug::NoLocking=true",
            "-o", f"Dir::Log={self.root}",
            "-o", f"Dir::State::lists={self.root}/lists",
            "-o", f"Dir::State={self.root}",
            "-o", f"Dir::State::status={self.root}/status",
            "-o", f"Dir::State::extended_states={self.root}/extended_states",
            "-o", f"Dir::Cache={self.root}",
            "-o", f"Dir::Cache::archives={self.root}/archives",
            "-o", "Dir::Cache::pkgcache=",
            "-o", "Dir::Cache::srcpkgcache=",
            "-o", "Dir::Etc::sourceparts=-",
            "-o", f"Dir::Etc::sourcelist={self.root}/sources",
        ]
        subprocess.run([lpkg.APT, *config, "update"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        fake = self.root / "fake-dpkg"
        log = self.root / "dpkg.log"
        fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> " + str(log) + "\n")
        fake.chmod(0o755)
        config += ["-o", f"Dir::Bin::dpkg={fake}"]
        with local_deb.stage(str(local), self.root) as staged:
            args = [lpkg.APT, *config, "-y", "--no-remove", "install", "--", str(staged)]
            with self.assertRaisesRegex(runtime.Error, "breaks restrictive"):
                local_deb.prepare(args, [{"id": "restrictive",
                                          "packages": ["lunara-dependency-test"],
                                          "package_versions": {"lunara-dependency-test": {"min": "3"}}}], staged)
            command = local_deb.prepare(args, [], staged)
            self.assertIn("DPkg::Pre-Install-Pkgs::=", command[2])
            plan = staged.parent / "plan.json"
            hook = [sys.executable, str(TOP / "lpkg/local_deb.py"), str(plan)]
            for path, status in ((staged, 0), (dep, 0), (wrong, 1), (other, 1)):
                with self.subTest(path=path):
                    result = subprocess.run(hook, input=str(path) + "\n", text=True,
                                            stderr=subprocess.PIPE)
                    self.assertEqual(result.returncode, status, result.stderr)
            staged.write_bytes(other.read_bytes())
            result = subprocess.run(command, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("different bytes for the local DEB", result.stderr)
            self.assertFalse(log.exists() and "--unpack" in log.read_text())
            staged.write_bytes(local.read_bytes())
            result = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("--unpack", log.read_text())
        self.assertEqual((self.root / "status").read_bytes(), b"")
