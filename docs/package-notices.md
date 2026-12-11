# Inventory package notices for an image

Use a completed Lunara rootfs, after package installation and before
compression. The generator needs Python 3 and the host's Debian
`dpkg-query`. It reads package metadata and notices from the supplied
rootfs, not the host's installed packages or documentation. It does not
contact a repository or change the rootfs.

```sh
python3 scripts/build-package-notices.py ROOTFS package-notices.tar.gz \
  --package-list /path/to/packages.tsv
tar -tzf package-notices.tar.gz
```

The optional comparison requires the exact installed-only binary-package
and version table, with tab separators and package identities sorted in the
C locale. The generator exits before writing the new archive if the table
does not match.

- `package-sources.json` lists installed binary and source package
  identities from the same package database and records the raw
  `Source` field when present. Source names and versions are what
  `dpkg-query` reports, including Debian defaults when applicable.
- `notice-text/` contains deduplicated copyright and common license files
  as packaged. The inventory records unresolved, unsupported or unreadable
  notices without substituting a guessed license. Linked documentation is
  resolved inside the target rootfs.
- `lunara-project-notices.json` and `lunara-notice-text/` separately cover
  conventionally named project notices. A component with no located notice
  is explicitly flagged. This scan does not classify embedded notices or
  grant rights for the project code or its assets.

This is inventory material, not license clearance or fulfillment of any
corresponding-source obligation. Review missing entries and the relevant
license and source obligations before redistributing a release.
