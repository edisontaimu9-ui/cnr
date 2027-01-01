"""Checks a running ML laboratory from outside: upload made-up data, train on it, see the registry.

LAB_ADMIN_KEY=... python3 tools/lab_smoke.py http://localhost:8081/lab/api"""
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
import uuid

LAB = sys.argv[1].rstrip("/")
KEY = os.environ["LAB_ADMIN_KEY"]


def ask(method, path, body=None, kind="application/json"):
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    request = urllib.request.Request(LAB + path, data, method=method, headers={
        "Authorization": f"Bearer {KEY}", "Content-Type": kind})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as error:
        sys.exit(f"{method} {path}: {error.code} {error.read().decode()[:500]}")


def form(fields, name, content):
    edge = uuid.uuid4().hex
    parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    parts.append(f'--{edge}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="{name}"\r\n\r\n{content}\r\n--{edge}--\r\n')
    return "".join(parts).encode(), f"multipart/form-data; boundary={edge}"


def made_up_rows():
    pick = random.Random(7)
    yield "age,bmi,salt,raised_pressure"
    for _ in range(300):
        age, bmi, salt = pick.randint(20, 79), round(pick.uniform(17, 38), 1), pick.randint(0, 9)
        risk = (age - 20) / 60 + (bmi - 17) / 21 + salt / 9 + pick.uniform(-0.5, 0.5)
        yield f"{age},{bmi},{salt},{'yes' if risk > 1.5 else 'no'}"


dataset = ask("POST", "/v1/datasets", {"name": f"Made-up check {uuid.uuid4().hex[:8]}"})["id"]
columns = [{"name": n, "action": "keep"} for n in ("age", "bmi", "salt", "raised_pressure")]
body, kind = form({"plan": json.dumps({"columns": columns}), "approval_ref": "Made-up data"},
                  "check.csv", "\n".join(made_up_rows()))
ask("POST", f"/v1/datasets/{dataset}/versions", body, kind)
run = ask("POST", "/v1/experiments", {"model_slug": "hypertension-risk", "dataset_id": dataset,
                                      "version": 1, "target": "raised_pressure"})["id"]
for _ in range(90):
    found = ask("GET", f"/v1/experiments/{run}")
    if found["status"] not in ("queued", "running"):
        break
    time.sleep(2)
if found["status"] != "completed":
    sys.exit(f"The training run is {found['status']}: {found.get('metrics_json')}")
print("trained in the worker:", json.dumps(found["summary"])[:200])
reach = ask("GET", "/v1/integration/cnr/status?probe=true")["probe"]
print("the registry:", json.dumps(reach)[:200])
if not reach.get("reachable"):
    sys.exit("The laboratory cannot reach the registry.")
