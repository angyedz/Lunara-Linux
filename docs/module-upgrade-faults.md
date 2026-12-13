# Fault tests for LMR upgrades

Run `python3 -m unittest discover -s tests -p test_runtime_upgrade_faults.py`
(or `make check`). The fixture uses disposable module and state directories,
no installed service, and no publisher keys. It exercises:

- a real process kill after staging but before the first live tree exchange;
- injected `ENOSPC` while unpacking and while retaining the previous version;
- an injected connection failure while fetching a bundle after catalog
  acceptance.

For each failure it checks the current and previous code and the persistent
state file's contents and inode. After the process kill it also checks that the
next upgrade can proceed. A hard kill before the exchange can leave an ignored
`.upgrade-*` staging directory; a killed process cannot execute cleanup.

The disk-full and network failures are injected, not produced by filling a
filesystem or cutting a real connection. The test does not prove durability
across a power loss, a kill between the two exchange steps, or an I/O failure
while restoring a prior tree.
