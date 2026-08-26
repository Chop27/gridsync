"""GridSync schedule validator.

Usage: py -3.13 tools/validate_schedule.py [path/to/schedule.json]

Exits 0 when the file is valid, 1 when it is not. Warnings are reported but do
not fail the run. Structural rules live in the integration's
`schedule_validation` module so this CLI and the integration agree.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_DIR = REPO_ROOT / "custom_components" / "gridsync"

# Import the module directly rather than as part of the package: importing
# `gridsync` proper would pull in homeassistant, which isn't installed here.
sys.path.insert(0, str(PACKAGE_DIR))
from schedule_validation import validate_schedule  # noqa: E402


def check_encoding(raw: bytes) -> list[str]:
    """Byte-level checks the parsed-object validator can't make."""
    problems: list[str] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("File starts with a UTF-8 BOM — write it without one")
    if b"\r\n" in raw:
        problems.append("File has CRLF line endings — LF expected")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as err:
        problems.append(f"File is not valid UTF-8: {err}")
    return problems


def main() -> int:
    path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else PACKAGE_DIR / "motorsport_schedule.json"
    )

    print(f"Validating: {path}")

    try:
        raw = path.read_bytes()
    except OSError as err:
        print(f"FAILED — cannot read file: {err}")
        return 1

    errors = check_encoding(raw)

    try:
        schedule = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        print(f"FAILED — not parseable JSON: {err}")
        return 1

    structural_errors, warnings = validate_schedule(schedule)
    errors.extend(structural_errors)

    if warnings:
        print(f"\nWarnings ({len(warnings)}):")
        for warning in warnings:
            print(f"  - {warning}")

    if errors:
        print(f"\nFAILED — {len(errors)} error(s):")
        for error in errors:
            print(f"  - {error}")
        return 1

    series = schedule["series"]
    events = sum(len(s.get("events", [])) for s in series.values())
    sessions = sum(
        len(ev.get("sessions", {}))
        for s in series.values()
        for ev in s.get("events", [])
    )

    print("\nPASSED")
    print(f"  Version:  {schedule['version']}")
    print(f"  Updated:  {schedule['last_updated']}")
    print(f"  Series:   {len(series)}")
    print(f"  Events:   {events}")
    print(f"  Sessions: {sessions}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
