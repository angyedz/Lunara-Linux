# Lunara Task Manager
Real CPU sampling from /proc/stat, available memory from /proc/meminfo, root filesystem capacity via QStorageInfo and process data via procps. Search by name/PID, sort by CPU/RSS/name, pause and manual refresh. Per-process CPU is explicitly lifetime average. Read-only initial version; process termination and per-process interval sampling are not yet implemented.

The floating matte interface uses the same Lunara UI snapshot as Settings (5ba2546), with shared typography, native controls, and separated data surfaces. The default follows the platform palette; `--theme dark` and `--theme light` allow local previews. CI tests the backend and shared UI and captures both themes. Existing system operations are unchanged.
