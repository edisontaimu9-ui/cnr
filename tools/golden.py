"""Record the current API's answers, or compare another server against them.

    python tools/golden.py record
    python tools/golden.py compare http://localhost:8080 [case-id-prefix]

Needs only the Python standard library, so it runs in Termux.
"""

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDED = ROOT / "tests" / "golden" / "recorded"
REVIEW = ROOT / "docs" / "golden-review.md"
# Answers checked by hand: case id -> SHA-256 of the recorded file.
VERIFIED = ROOT / "tests" / "golden" / "verified.json"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
# The date a care note was written, so it changes daily. Other dates are compared.
NOTE_DATE = re.compile(r"(?<=Date: )\d{4}-\d\d-\d\d")
DATETIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)")
OLD_API = "https://api.chakudya.xyz"
# Changing fields, plus fields that could name a person: none of these are saved or compared.
VOLATILE = {"request_id", "requestId", "timestamp", "generated_at", "lastUpdated", "cached", "reviewed_by", "submitted_by"}

sys.path.insert(0, str(ROOT / "tests" / "golden"))
from cases import CASES
from edition import in_2020, without_codes


def call(base, key, method, path, params):
    url, body = base.rstrip("/") + path, None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        body = json.dumps(params).encode()
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": "cnr-golden/1.0",
    }
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw.decode(errors="replace")


def clean(value):
    """Drop fields that change between identical requests."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        return NOTE_DATE.sub("<date>", DATETIME.sub("<datetime>", UUID.sub("<uuid>", value)))
    return value


def differences(old, new, where="$"):
    if isinstance(old, dict) and isinstance(new, dict):
        found = []
        for k in sorted(old.keys() | new.keys()):
            if k not in old or k not in new:
                found.append(f"{where}.{k}: only in {'old' if k in old else 'new'}")
            else:
                found += differences(old[k], new[k], f"{where}.{k}")
        return found
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return [d for i, (a, b) in enumerate(zip(old, new)) for d in differences(a, b, f"{where}[{i}]")]
    numbers = (int, float)
    if type(old) in numbers and type(new) in numbers:
        return [] if abs(old - new) < 1e-6 else [f"{where}: {old} != {new}"]
    return [] if type(old) is type(new) and old == new else [f"{where}: {old!r} != {new!r}"]


def record(key):
    RECORDED.mkdir(parents=True, exist_ok=True)
    review = ["# Clinical review", "", "Check each answer by hand. Tick it only if correct.", "",
              "These are the old API's answers, with NCP codes of the 2006 edition. cnr uses 2020.", ""]
    failed = []
    verified = json.loads(VERIFIED.read_text()) if VERIFIED.exists() else {}
    for case_id, method, path, params in CASES:
        status, body = call(OLD_API, key, method, path, params)
        # An input error is a valid answer only for the cases meant to fail.
        expected = 400 <= status < 500 if case_id.startswith("error-") else status == 200
        print(f"{'ok  ' if expected else 'FAIL'} {status} {case_id}")
        if status == 401:
            sys.exit(f"Key refused: {body}")
        if not expected:
            failed.append(f"{case_id}: {status} {json.dumps(body)[:300]}")
        else:
            body = clean(body)
            result = {"status": status, "body": body}
            text = json.dumps(result, indent=2) + "\n"
            (RECORDED / f"{case_id}.json").write_text(text)
            tick = "x" if verified.get(case_id) == hashlib.sha256(text.encode()).hexdigest() else " "
            review += [
                f"## {case_id}", "", f"- [{tick}] Correct", "",
                f"`{method} {path}`", "", "```json", json.dumps(params), "```", "",
                f"Answer ({status}):", "", "```json", json.dumps(body, indent=2), "```", "",
            ]
        time.sleep(1)
    REVIEW.write_text("\n".join(review))
    print(f"\n{len(CASES) - len(failed)} of {len(CASES)} recorded")
    for line in failed:
        print(line)
    return 1 if failed else 0


def compare(base, key, only=""):
    bad = 0
    for case_id, method, path, params in [c for c in CASES if c[0].startswith(only)]:
        file = RECORDED / f"{case_id}.json"
        if not file.exists():
            print(f"MISSING {case_id}")
            bad += 1
            continue
        # The recorded answers are in the 2006 edition of the NCP terminology, which the old API uses
        old = json.loads(file.read_text())
        old = in_2020(old) if base.rstrip("/") != OLD_API else old
        status, body = call(base, key, method, path, params)
        found = differences(old, {"status": status, "body": without_codes(clean(body))})
        print(f"{'DIFF' if found else 'ok  '} {case_id}")
        for line in found[:5]:
            print("      " + line)
        bad += bool(found)
    return 1 if bad else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args != ["record"] and not (len(args) in (2, 3) and args[0] == "compare"):
        sys.exit(__doc__)
    api_key = os.environ.get("CNR_API_KEY") or getpass("API key (hidden): ").strip()
    sys.exit(record(api_key) if args[0] == "record" else compare(args[1], api_key, *args[2:]))
