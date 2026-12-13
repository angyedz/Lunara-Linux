import json
from pathlib import Path
import tempfile
import unittest

import desktop_benchmark as benchmark

MEMORY = b"LUNARA_PREVIEW_MEMORY total_kib=4010000 available_kib=3000000\r\n"


class DesktopBenchmarkTests(unittest.TestCase):
    def metrics(self, directory, accel="tcg", ready=93000):
        iso = directory / "preview.iso"
        iso.write_bytes(b"test ISO")
        destination = directory / f"{accel}-{ready}.json"
        benchmark.record(iso, destination, accel, b"booting\r\n" + MEMORY, ready_ms=ready,
                         settings_ms=3500, source_commit="0" * 40)
        return benchmark.load(destination)

    def test_guest_memory_is_total_minus_available_and_not_host_memory(self):
        with tempfile.TemporaryDirectory() as work:
            metrics = self.metrics(Path(work))
        self.assertEqual(metrics["guest_ram_total_kib"], 4010000)
        self.assertEqual(metrics["guest_ram_used_kib"], 1010000)
        self.assertEqual(metrics["desktop_ready_ms"], 93000)
        self.assertEqual(metrics["iso_bytes"], 8)

    def test_reads_real_journal_console_format(self):
        record = (b"[  395.252723] report-desktop-ready[2121]: "
                  b"LUNARA_PREVIEW_MEMORY total_kib=4004520 available_kib=3129832\r\n")
        self.assertEqual(benchmark.memory_from_serial(b"boot log\r\n" + record),
                         (4004520, 874688))
        for serial in (record + MEMORY, record.replace(b"report-desktop-ready", b"unrelated")):
            with self.subTest(serial=serial), self.assertRaises(ValueError):
                benchmark.memory_from_serial(serial)

    def test_requires_exact_single_plausible_measurement(self):
        for serial in (b"", MEMORY * 2, b"wrong " + MEMORY,
                       b"LUNARA_PREVIEW_MEMORY total_kib=4096 available_kib=9000\n"):
            with self.subTest(serial=serial), self.assertRaises(ValueError):
                benchmark.memory_from_serial(serial)

    def test_compares_like_for_like_and_refuses_mixed_acceleration_or_memory(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            a, b = self.metrics(root), self.metrics(root, ready=98000)
            self.assertIn("+5.0 s", benchmark.summary(b, a))
            self.assertIn("Reference skipped", benchmark.summary(b, self.metrics(root, accel="kvm")))
            self.assertIn("Reference skipped", benchmark.summary(b, a | {"vm_memory_mib": 5120}))

    def test_refuses_oversized_or_bool_report_fields(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            report = self.metrics(root)
            path = root / "bad.json"
            path.write_bytes(b" " * (benchmark.LIMIT + 1))
            with self.assertRaisesRegex(ValueError, "size limit"):
                benchmark.load(path)
            path.write_text(json.dumps(report | {"desktop_ready_ms": True}))
            with self.assertRaisesRegex(ValueError, "desktop_ready_ms"):
                benchmark.load(path)
