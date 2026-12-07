# Product principles

Lunara is an unobtrusive, everyday desktop distribution. Linux Mint is the reference for the feeling of a complete, familiar and dependable system, not a source of copied desktop code.

- Use the stable Ubuntu LTS base and upstream security updates. Avoid unnecessary services and packages, but do not remove essentials simply to improve a metric.
- Preserve familiar desktop conventions: taskbar, launcher, system tray, conventional windows, accessible settings and clear error messages.
- Use the shared Lunara UI component library for a coherent appearance. Keep proven KDE/Qt features instead of replacing their implementations unnecessarily.
- Keep package operations transparent: show consequences before making changes. No hidden tuning, mandatory account, invented optimization scores or separate all-encompassing control center.
- Prefer real, working features to large placeholder interfaces. A missing dependency must be reported honestly.
- Make normal desktop tasks possible without a terminal, including updates, hardware settings and driver installation, as those features mature.
- Measure boot reliability, resource consumption and real interactions; do not make unsupported performance or stability claims.

The initial Settings application is a small navigation layer around installed KDE modules with a read-only system overview. It does not duplicate display, network or audio backends. Future work is driven by actual usability gaps.

## Extension platform

- Do not turn native packages into artificial modules. Package profiles are only convenience selections.
- LMR is optional and exists for independently managed functionality, not to replace APT.
- An extension may depend on host packages; upstream updates remain independent.
- Prefer reversible, documented extension points and explicit permissions. Trusted root code is not a sandbox.
