# Desktop Live benchmark

The Desktop QEMU workflow records the exact ISO size, elapsed host-monotonic
time from QEMU launch to a verified visible KDE panel, and time from that
point to a verified Settings window. It records guest memory once at
desktop readiness as Linux `MemTotal - MemAvailable`. This is a guest
memory-pressure estimate, not the QEMU process's memory use. No real
hardware, installer, idle-state or sustained memory usage is implied.

The Actions summary and `lunara-desktop-benchmark` artifact contain each
verified measurement. A failed screenshot, missing or invalid guest sample,
or failed Settings verification does not produce a successful measurement.

To compare, dispatch **QEMU desktop preview** with the run ID of a prior
benchmark from this repository while its artifact is still available.
Results are compared only for the same profile, acceleration, memory and
CPU count. Hosted load and caching still vary; a single measured delta is
informational, not a pass/fail performance threshold.

For two extracted reports:

```sh
python3 tests/desktop_benchmark.py desktop-benchmark.json --baseline reference.json
```
