#!/usr/bin/env python3
"""Fail-closed parsing of authenticated OptiBrain readiness observations.

Output one finding per line, without echoing provider bodies or credentials.
An empty/malformed/unexpected response is NEVER interpreted as healthy.
This parser does not authorize writes or change automation state.
"""
import json
from pathlib import Path
import sys


# Independent minimum roster from main readiness.py at be8cdfe2. Revalidate
# against the actual deployed contract before enabling this optional gate.
CORE_SIGNALS = frozenset((
    "API", "Auth", "Backup", "Off-host backup", "Timers", "Queue",
    "Native watch", "Cloudflare queue depth",
))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_value):
    raise ValueError("nonstandard JSON constant")


def findings(payload, *, required_names=(), recovery=False):
    # A soft warning is not a new incident, but is not evidence of recovery.
    if recovery:
        required_names = set(required_names) | CORE_SIGNALS
    if not isinstance(payload, dict):
        return ["invalid response: expected JSON object"]
    signals = payload.get("signals")
    if not isinstance(signals, list) or not signals:
        return ["invalid response: missing or empty signals array"]
    encountered = set()
    attention = []
    for index, signal in enumerate(signals):
        if not isinstance(signal, dict):
            return [f"invalid response: signal {index} is not an object"]
        name, state = signal.get("name"), signal.get("state")
        if (not isinstance(name, str) or not name.strip() or len(name) > 120
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in name)
                or not isinstance(state, str) or not state.strip()):
            return [f"invalid response: signal {index} has invalid name/state"]
        if state not in ("OK", "UNKNOWN", "DEGRADED", "ACTION REQUIRED"):
            return [f"invalid response: unexpected signal state at index {index}"]
        if name in encountered:
            return ["invalid response: duplicate signal name"]
        encountered.add(name)
        if state == "ACTION REQUIRED":
            attention.append(name)
        elif recovery and state != "OK":
            attention.append(f"recovery not proven: {name} ({state})")
    missing = sorted(set(required_names) - encountered)
    if missing:
        attention.append("invalid response: missing required signals: " + ", ".join(missing))
    return attention


def public_health(argv):
    # Accept only the documented positive marker, in exactly one JSON object.
    # Do not emit the body (it can contain private service metadata).
    if len(argv) != 4 or argv[2] not in ("status", "ok"):
        return 2
    try:
        payload = json.loads(Path(argv[3]).read_text(encoding="utf-8"),
                             object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return 2
    if not isinstance(payload, dict):
        return 1
    if argv[2] == "status":
        return 0 if payload.get("status") == "ok" else 1
    return 0 if payload.get("ok") is True else 1


def strict_object(argv):
    """Reject ambiguous provider evidence before evaluating provider predicates."""
    if len(argv) != 3:
        return 2
    try:
        payload = json.loads(Path(argv[2]).read_text(encoding="utf-8"),
                             object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return 2
    return 0 if isinstance(payload, dict) else 1


def main(argv):
    if len(argv) > 1 and argv[1] == "--strict-object":
        return strict_object(argv)
    if len(argv) > 1 and argv[1] == "--public-health":
        return public_health(argv)
    required_names = ()
    recovery = False
    if len(argv) == 3 and argv[1] in ("--require-core-signals", "--recovery-check"):
        required_names = CORE_SIGNALS
        recovery = argv[1] == "--recovery-check"
        argv = [argv[0], argv[2]]
    if len(argv) != 2:
        print("invalid response: expected one response file")
        return 2
    try:
        payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"),
                             object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("invalid response: cannot read valid JSON")
        return 2
    errors = findings(payload, required_names=required_names, recovery=recovery)
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
