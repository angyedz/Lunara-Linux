"""Local discovery records, deliberately independent of module trust and OTA."""
import json
import os
from pathlib import Path
import re
import stat

MAX_BYTES = 64 * 1024
MAX_PROJECTS = 256
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
REPOSITORY = re.compile(OWNER + r"/[A-Za-z0-9_.-]{1,100}")
PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.-]{1,100}")
CHANNELS = ("official", "community")
CATALOG = "module-catalog.json"


def need(condition, reason):
    if not condition:
        raise ValueError(f"module catalog: {reason}")


def unique_pairs(items):
    result = {}
    for key, value in items:
        need(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def nonstandard_constant(_value):
    raise ValueError("module catalog: nonstandard JSON constant")


def read_local(path):
    # O_PATH inspects the final node without opening a device or blocking on a
    # FIFO. Re-open by descriptor to ensure that the checked inode is read.
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode), "expected a regular, non-symlink file")
        need(info.st_size <= MAX_BYTES, "input exceeds 64 KiB")
        with open(f"/proc/self/fd/{fd}", "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        need(len(raw) <= MAX_BYTES, "input exceeds 64 KiB")
        return raw
    finally:
        os.close(fd)


def plain_label(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and value.isprintable() and value == value.strip()


def load(path):
    try:
        source = json.loads(read_local(path).decode("utf-8"), object_pairs_hook=unique_pairs,
                            parse_constant=nonstandard_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("module catalog: malformed UTF-8 JSON") from exc
    need(isinstance(source, dict) and set(source) == {"schema", "projects"}
         and type(source["schema"]) is int and source["schema"] == 1, "invalid schema")
    projects = source["projects"]
    need(isinstance(projects, list) and len(projects) <= MAX_PROJECTS, "invalid project list")
    rows = []
    seen = set()
    for index, row in enumerate(projects, 1):
        where = f"project {index}: "
        need(isinstance(row, dict) and set(row) <= {"id", "channel", "repository", "path", "title", "summary"}
             and {"id", "channel", "repository", "title", "summary"} <= set(row), where + "invalid fields")
        key, channel, repo = row["id"], row["channel"], row["repository"]
        need(isinstance(key, str) and ID.fullmatch(key) and key not in seen, where + "invalid or repeated ID")
        need(channel in CHANNELS, where + "invalid channel")
        need(isinstance(repo, str) and REPOSITORY.fullmatch(repo)
             and repo.split("/", 1)[1] not in {".", ".."} and not repo.lower().endswith(".git"),
             where + "expected a canonical GitHub OWNER/REPOSITORY")
        need(plain_label(row["title"], 80) and plain_label(row["summary"], 240),
             where + "invalid printable title or summary")
        if "path" in row:
            path = row["path"]
            need(isinstance(path, str) and 0 < len(path) <= 240
                 and all(PATH_COMPONENT.fullmatch(part) and part not in {".", ".."} for part in path.split("/")),
                 where + "invalid repository-relative source path")
        seen.add(key)
        rows.append(row | {"github_url": f"https://github.com/{repo}"})
    return sorted(rows, key=lambda row: (row["channel"] != "official", row["id"]))


def show(args):
    local = Path(__file__).with_name(CATALOG)
    # Development checkout has adjacent data; packaged data lives in /usr/share.
    path = args.file if args.file is not None else (local if local.is_file()
                                                   else Path("/usr/share/lunara") / CATALOG)
    origin = "local-file" if args.file is not None else "bundled"
    need(args.id is None or ID.fullmatch(args.id), "invalid query ID")
    projects = [row for row in load(path)
                if (args.channel is None or row["channel"] == args.channel)
                and (args.id is None or row["id"] == args.id)]
    need(args.id is None or projects, "project not found in the selected catalog")
    if args.json:
        print(json.dumps({"schema": 1, "catalog_origin": origin, "discovery_only": True,
                          "projects": projects}, ensure_ascii=False))
        return
    print("Local module catalog (discovery only; no trust, install, or OTA changes).")
    if origin == "local-file":
        print("Channel labels in this local file are self-declared, not verified endorsements.")
    for row in projects:
        print(f"[{row['channel']}] {row['id']}  {row['title']}")
        print(f"  {row['summary']}")
        print(f"  {row['github_url']}" + (f"  (source: {row['path']})" if "path" in row else ""))
    if not projects:
        print("No matching projects.")
