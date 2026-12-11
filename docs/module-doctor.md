# Diagnosing Lunara modules offline

Run `lpkg module doctor` to see whether the **current boot** used the
`lunara.modules=off` recovery option. Recovery suppresses module service
launches, OTA apply, and module cards in Settings. It neither erases modules
nor rolls back previous changes. A normal boot means the recovery override is
absent, not that any particular module is running or healthy.

Run `lpkg module doctor ID` to add one module's installed version, retained
previous version (if any), and the installed DEB versions compared with its
declared requirements. It reads local metadata only: it does not fetch OTA
information, ask systemd for live state, or modify anything. Use
`lpkg module status ID` for current unit state, `lpkg module logs ID` for logs,
and `lpkg module ota check` only when intentionally contacting the configured
publisher.

Add `--json` for versioned output. The command returns a successful report
even if a package is missing or incompatible; those findings are in the
report. An unknown module or unreadable/invalid local metadata is reported as
an error rather than a healthy state.
