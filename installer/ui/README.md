# Lunara Setup Preview

A native Qt Quick guided front end for the same dry-run planner as the terminal
flow. It is a standalone development tool, not the graphical installer.
Lunara uses Calamares for the graphic installation path. This Qt test
frontend is not shipped in the Live or installed image.
It does not inspect disks, elevate, mount, partition, install, or launch Calamares.
It records only a profile, system locale, keyboard layout and optional fixed
fixture hint. Copying a plan is an explicit clipboard action; no plan is saved to a
file automatically.

The three stages are System, Storage and Review. Storage starts undecided. The
disposable VM option only contributes the fixed path and expected serial to the
plan. Review visibly distinguishes that hint from an observed device and never
offers Apply or Install. Preview content uses the bundled Lunara UI components,
with keyboard focus, locale-independent CLI IDs and translatable display strings.
Choosing a system language does not translate the current preview session.

## Build and exercise without privilege

From the repository root, with CMake, Qt 6 Quick/Controls/Layouts and the Qt SVG
image decoder installed:

```sh
cmake -S installer/ui -B build/installer-ui \
  -DLUNARA_PLAN_BACKEND="$(pwd)/installer/plan/plan.py"
cmake --build build/installer-ui
build/installer-ui/lunara-installer-preview
```

The backend path is fixed at configure time. The default is
`<libexec>/lunara/installer-plan.py`; a packaged build must install the shared
planner there. If missing, the UI refuses the plan. Backend argv comes only from
the validated choices, with no shell or elevated wrappers. The response is
limited to 8 KiB and five seconds and must exactly match the dry-run contract,
including `observed: false` and `writes_authorized: false`.

Use the same compiled program to capture the real interface:

```sh
QT_QUICK_BACKEND=software QT_QPA_PLATFORM=offscreen \
  build/installer-ui/lunara-installer-preview --page review --screenshot /tmp/lunara-review.png
```

Use `--page system` or `--page storage` for earlier stages (neither invokes the
backend). The Review capture fails if the real backend rejects the plan or emits
unexpected output. A successful capture proves only the planning interface, not
that a disk was touched or that a system can boot.

## Upstream issues that informed the design

- [archinstall #1734](https://github.com/archlinux/archinstall/issues/1734) reported
  imported configuration silently dropping a requested encryption choice. The
  preview neither imports plans nor suggests encryption is configured; it checks
  the returned profile, locale, keyboard and target against the fields sent.
- [CachyOS Calamares #270](https://github.com/CachyOS/cachyos-calamares/issues/270)
  describes an EFI system partition large enough on paper but too full for
  bootloader installation. The preview does not equate any storage hint with
  validation of bootability or free space. A future installer needs separate
  observations and disk-only boot evidence.
