"""Version 1 declarative application integration; never load module code."""
from pathlib import Path
import stat

import runtime

DESCRIPTOR = Path("config/settings.json")


def settings(store):
    rows = []
    if runtime.safe_mode():
        return {"schema": 1, "extensions": rows}
    for path in sorted(store.directory.glob("*/module.json")):
        if not runtime.ID.fullmatch(path.parent.name):
            continue
        try:
            # Do not advertise integration metadata from an untrusted tree.
            for parent in (store.directory, path.parent, path.parent / "config"):
                st = parent.lstat()
                runtime.check(st.st_uid == 0 and stat.S_ISDIR(st.st_mode)
                              and not st.st_mode & 0o022, "untrusted integration path")
            meta = path.parent / DESCRIPTOR
            runtime.check(meta.lstat().st_uid == 0, "untrusted Settings descriptor owner")
            row = runtime.settings_descriptor(meta)
            if row:
                obj = store.get(path.parent.name)
                rows.append(dict(id=obj["id"], version=obj["version"], mode=obj["mode"],
                                 title=row["title"], description=row["description"]))
        except (OSError, ValueError, runtime.Error):
            continue
    return {"schema": 1, "extensions": rows}
