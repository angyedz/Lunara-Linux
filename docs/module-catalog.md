# Local Lunara module catalog

List GitHub-hosted module projects without contacting GitHub:

```sh
lpkg module catalog
lpkg module catalog --channel official
lpkg module catalog runtime-demo --json
lpkg module catalog --file tests/fixtures/module-catalog/projects.json --channel community
```

The bundled catalog's **official** entries are selected first-party Lunara
project references; at present it lists only the LMR runtime demonstration,
not an official package or OTA feed. **Community** labels identify third-party
project references rather than Lunara-maintained modules. The bundled
prototype makes no claim to a live community catalog; the checked-in test
fixture contains synthetic entries for both channels.

A custom `--file` is read locally and its channel labels are self-declared.
They do not establish authorship, endorsement, project availability or trust.
The versioned JSON output marks whether it came from the bundled catalog or
a local file. Links are formatted from GitHub repository names, never fetched.
Optional source paths are displayed separately from the project link; they
are not checked against any branch.

Catalog queries don't load module code, register repositories, enroll OTA,
download, install, or enable anything. To use a module, independently review
its source and local bundle before following the existing explicit-trust
install procedure. An OTA publisher must be configured and enrolled separately.

The JSON format is schema `1` with a `projects` list (up to 256 records, 64 KiB
total). Records require `id`, `channel`, `repository`, `title`, and `summary`,
and may specify a repository-relative `path`. A malformed catalog fails as a
whole rather than returning a partially trusted list. Special files and
final-path symlinks are refused.
