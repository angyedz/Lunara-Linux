# First use: review a Lunara profile

Open **Lunara Welcome** from the app menu, or run:

```sh
lpkg onboard
```

The guide is opt-in. It does not open automatically on login and does not
change packages, APT sources, user settings or module state. It shows the
native package choices from Lunara's profile catalog:

- **Ready to use:** the Desktop live preview selection, including KDE,
  Dolphin, Konsole and desktop networking tools.
- **Let me build my system:** the base selection. Choose native packages or
  optional profiles such as `development` yourself when you want them.
  Reviewing this option does not remove anything already installed.

For a non-interactive review, pass either profile explicitly:

```sh
lpkg onboard ready-to-use
lpkg onboard build-my-system
```

The guide shows separate commands to inspect the full catalog choice
(`lpkg profile show`) or simulate dependency changes (`lpkg profile plan`).
It doesn't run those commands automatically. Profiles describe native
packages; neither requires or installs a Lunara Runtime Module (LMR).
This is a first-use guide, not an installer or a switch between installed
system variants.
