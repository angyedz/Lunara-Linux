# Review an LMR bundle before trusting it

```sh
lpkg module review ./example.lmod
lpkg module review ./example.lmod --json
```

This offline command reads a local bundle without extracting or running any
files. It verifies ZIP layout and integrity, validates the manifest (including
optional Settings data), and reports the bundle SHA-256, entry point, module
and DEB requirements, and the selected runtime mode. An unsafe or malformed
archive produces no report. Review accepts stored and DEFLATE members, the
formats used by Lunara's fixtures and builder. A hash identifies the bytes seen; it does not
identify or authenticate their author.

The source is always reported as **local file** and signature status is
**not verified**. A GitHub catalog entry, file name, or successful report
does not authenticate a publisher or enroll an OTA module. This is a
metadata and integrity check, not a code safety audit, real-time systemd
inspection, or proof of isolation. In particular, check the installed units
separately if your distribution overrides its templates.

The report shows what the stock templates permit if the reviewed code is
later installed and started. Isolated and hybrid use a dynamic service
user; hybrid has access to the host network, including local services.
Native runs as root even though its manifest lists no extra permissions.
The human and JSON reports show which **separate** explicit installation
flags the existing CLI would require. The review does not grant those
flags, change trust, enable anything, start a service, or affect OTA.
