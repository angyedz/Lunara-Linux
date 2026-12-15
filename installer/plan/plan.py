#!/usr/bin/env python3
"""Read-only, frontend-neutral Lunara installer plan. This never installs."""
import argparse
import json
import sys

PROFILES = {"ready-to-use": "Ready to use (KDE)", "build-my-system": "Build my system"}
LOCALES = {"en_US.UTF-8": "English (US)", "ru_RU.UTF-8": "Русский", "de_DE.UTF-8": "Deutsch"}
KEYBOARDS = {"us": "US", "ru": "Russian", "de": "German"}
TARGETS = {"defer": "No target selected yet",
           "fixture-vda": "Disposable test fixture only (/dev/vda, lunara-install-ci)"}
OPTIONS = (("profile", PROFILES), ("locale", LOCALES), ("keyboard", KEYBOARDS), ("target", TARGETS))
MAX_PLAN = 16 * 1024


class Cancelled(Exception):
    pass


def build_plan(profile, locale, keyboard, target):
    for (field, choices), value in zip(OPTIONS, (profile, locale, keyboard, target)):
        if not isinstance(value, str) or value not in choices:
            raise ValueError(f"unknown {field}")
    fixture = target == "fixture-vda"
    return {
        "schema": 1, "mode": "dry-run", "writes_authorized": False,
        "profile": profile, "locale": locale, "keyboard": keyboard,
        "target": {"id": target, "path_hint": "/dev/vda" if fixture else None,
                   "expected_serial": "lunara-install-ci" if fixture else None, "observed": False},
    }


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {
        "schema", "mode", "writes_authorized", "profile", "locale", "keyboard", "target"
    }:
        raise ValueError("unexpected installer plan fields")
    if type(plan["schema"]) is not int or plan["schema"] != 1 or plan["mode"] != "dry-run" \
            or plan["writes_authorized"] is not False:
        raise ValueError("not a supported read-only installer plan")
    target = plan["target"]
    if not isinstance(target, dict) or target.get("observed") is not False:
        raise ValueError("target must be an unobserved hint")
    expected = build_plan(plan["profile"], plan["locale"], plan["keyboard"], target.get("id"))
    if target != expected["target"]:
        raise ValueError("target hints differ from the fixture contract")
    return expected


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate installer plan field")
        result[key] = value
    return result


def wizard(input_stream, messages):
    print("Lunara planning only. No disk inspection or writing. Enter 0 to cancel.", file=messages)
    selected = []
    for field, choices in OPTIONS:
        entries = list(choices)
        print(f"\n{field.capitalize()}:", file=messages)
        for index, value in enumerate(entries, 1):
            print(f"  {index}. {choices[value]} [{value}]", file=messages)
        while True:
            print("Choose a number: ", file=messages, end="", flush=True)
            line = input_stream.readline(129)
            if not line or line.strip() == "0":
                raise Cancelled
            if len(line) > 128:
                raise ValueError("choice line exceeds 128 characters")
            choice = line.strip()
            if choice in tuple(str(i) for i in range(1, len(entries) + 1)):
                selected.append(entries[int(choice) - 1])
                break
            print("Not a listed choice. Nothing was changed.", file=messages)
    print("Plan collected only; no installation has taken place.", file=messages)
    return build_plan(*selected)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="plan through a TTY, or with all four choices")
    mode.add_argument("--validate-plan", action="store_true", help="validate bounded JSON on stdin")
    for field, choices in OPTIONS:
        parser.add_argument("--" + field, choices=tuple(choices))
    args = parser.parse_args(argv)
    chosen = tuple(getattr(args, field) for field, _ in OPTIONS)
    try:
        if args.validate_plan:
            if any(value is not None for value in chosen):
                raise ValueError("validation does not accept additional choices")
            data = sys.stdin.buffer.read(MAX_PLAN + 1)
            if len(data) > MAX_PLAN:
                raise ValueError("plan exceeds 16 KiB")
            result = validate_plan(json.loads(data, object_pairs_hook=unique_object))
        elif all(value is not None for value in chosen):
            result = build_plan(*chosen)
        elif any(value is not None for value in chosen) or not sys.stdin.isatty():
            raise ValueError("use an interactive TTY or supply all four choices")
        else:
            result = wizard(sys.stdin, sys.stderr)
        print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    except (Cancelled, KeyboardInterrupt):
        print("Plan cancelled; no installation was attempted.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RecursionError) as error:
        print(f"Lunara plan: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
