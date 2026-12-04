# Lunara Update
Unprivileged APT upgrade simulation, package version comparison, search, cancellation, and complete APT output. Uses locally cached repository data only; never installs or removes anything. Actual repository refresh and authenticated updates are intentionally deferred until a proper privileged backend is integrated.

The floating matte interface uses the same Lunara UI snapshot as Settings (5ba2546), with shared typography, native controls, and separated data surfaces. The default follows the platform palette; `--theme dark` and `--theme light` allow local previews. CI tests the backend and shared UI and captures both themes. Existing system operations are unchanged.
