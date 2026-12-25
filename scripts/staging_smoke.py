"""HTTP smoke checks for an isolated staging deployment. No credentials logged."""
import argparse
from datetime import datetime, timezone, date
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlparse
import uuid

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:8001")
parser.add_argument("--write", action="store_true", help="Create one extra synthetic encounter (disposable CI only)")
args = parser.parse_args()
env = dict(line.strip().split("=", 1) for line in Path(".env.staging").read_text().splitlines() if line and not line.startswith("#"))
base = args.url.rstrip("/")
url = urlparse(base)
if (url.hostname not in ("localhost", "127.0.0.1", env["STAGING_HOST"])
        or url.hostname in ("www.carnetnumerique.com", "carnetnumerique.com")):
    parser.error("Not a recognized dedicated staging host")
if args.write and url.hostname not in ("localhost", "127.0.0.1"):
    parser.error("Write smoke is limited to the disposable loopback instance")

def request(path, payload=None, token=None, expected=(200,)):
    headers = {"Accept": "application/json", "Cookie": "django_language=en"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = Request(base+path, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
    try:
        res = urlopen(req, timeout=15)
    except HTTPError as exc:
        res = exc
    with res:
        raw = res.read()
        if res.status not in expected:
            raise AssertionError(f"{path}: HTTP {res.status}, expected {expected}")
        return json.loads(raw) if "application/json" in res.headers.get("Content-Type", "") else raw

def login(username, key):
    return request("/api/v1/token/", {"username":username, "password":env[f"STAGING_{key}_PASSWORD"]})["access"]

request("/healthz/")
request("/sw.js")
request("/manifest.webmanifest")
request("/static/css/app.css")
print("PASS: health, service worker, manifest, static stylesheet")
request("/api/v1/patients/", expected=(401,403))
a, b = login("staging_nurse_a","NURSE_A"), login("staging_nurse_b","NURSE_B")
manager = login("staging_manager_a","MANAGER_A")
request("/api/v1/token/", {"username":"staging_admin", "password":env["STAGING_ADMIN_PASSWORD"]}, expected=(401,403))
doctor = login("staging_doctor_a","DOCTOR_A")
ap = request("/api/v1/patients/", token=a)["results"]
bp = request("/api/v1/patients/", token=b)["results"]
assert len(ap) == len(bp) == 5 and {p["id"] for p in ap}.isdisjoint({p["id"] for p in bp})
assert all(p["is_test_data"] for p in ap+bp)
request(f"/api/v1/patients/{bp[0]['id']}/snapshot/",token=a,expected=(404,))
request(f"/api/v1/patients/{ap[0]['id']}/snapshot/",token=b,expected=(404,))
request("/api/v1/patients/",token=manager,expected=(403,))
request("/api/v1/reports/",token=manager,expected=(403,))
request("/api/v1/reports/",token=doctor,expected=(403,))
print("PASS: authenticated clinic isolation (5 patients each); denied unauthenticated and manager access")
for token, rows in ((a,ap),(b,bp)):
    for p in rows:
        snap=request(f"/api/v1/patients/{p['id']}/snapshot/",token=token)
        assert len(snap["visits"]) == 1, "one visit per seeded patient"
        v = snap["visits"][0]
        assert len(v["lab_results"]) == len(v["prescriptions"]) == len(v["vaccinations"]) == 1
print("PASS: ten patient snapshots with linked clinical records")
if args.write:
    facility = request("/api/v1/visits/",token=doctor)["results"][0]["facility_id"]
    ids = [str(uuid.uuid4()) for _ in range(5)]
    batch = [
        {"type":"patient","client_uuid":ids[0],"payload":{"first_name":"Synthetic sync","last_name":"TEST PATIENT","consent_status":"given"}},
        {"type":"visit","client_uuid":ids[1],"payload":{"patient_client_uuid":ids[0],"facility_id":facility,"visit_date":datetime.now(timezone.utc).isoformat(),"diagnosis":"Synthetic sync encounter"}},
        {"type":"lab_result","client_uuid":ids[2],"payload":{"visit_client_uuid":ids[1],"test_name":"Synthetic lab"}},
        {"type":"prescription","client_uuid":ids[3],"payload":{"visit_client_uuid":ids[1],"drug_name":"Synthetic medication"}},
        {"type":"vaccination","client_uuid":ids[4],"payload":{"visit_client_uuid":ids[1],"vaccine_name":"Synthetic vaccination","date_given":date.today().isoformat()}},
    ]
    first=request("/api/v1/sync/",{"items":batch},token=doctor)["results"]
    assert [r["status"] for r in first] == ["created"]*5, f"unexpected sync statuses: {[r['status'] for r in first]}"
    replay=request("/api/v1/sync/",{"items":batch},token=doctor)["results"]
    assert [r["status"] for r in replay] == ["replayed"]*5
    assert [r["id"] for r in replay] == [r["id"] for r in first]
    changed=dict(batch[0],payload=dict(batch[0]["payload"],first_name="Changed fictional payload"))
    assert request("/api/v1/sync/",{"items":[changed]},token=doctor)["results"][0]["status"] == "error"
    assert request("/api/v1/sync/",{"items":batch},token=b)["results"][0]["status"] == "error"
    print("PASS: five sync types, replay, changed payload conflict and cross-clinic rejection")
print("STAGING HTTP SMOKE PASSED")
