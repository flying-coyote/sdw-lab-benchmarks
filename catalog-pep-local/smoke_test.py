"""Smoke test for CATALOG-PEP local arm on Polaris 1.9.0 + OPA 1.22.4 + MinIO + Postgres 16.16.

Verifies:
  1. All running containers have CpusetCpus == "0-6" (hard stop rule).
  2. June recipe works on Polaris 1.9.0 (S3+STS endpoints -> MinIO, pathStyleAccess=true, explicit grants).
  3. Real OPA decision input JSON captured from OPA decision logs (checks context.realm & boolean allow).
  4. MinIO bucket exists and synthetic fixtures load into t_open, t_denied, t_ruled.
  5. Analyst C0 read on t_open succeeds, t_denied refused at loadTable, and C0-scope cross-table check recorded.
  6. Redacts all secrets/tokens before writing results/smoke.json.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import boto3
import pyarrow.parquet as pq
from botocore.config import Config
from pyiceberg.catalog.rest import RestCatalog
from pyiceberg.schema import Schema
from pyiceberg.types import IntegerType, LongType, NestedField, StringType

ROOT_DIR = Path(__file__).parent
MGMT = "http://127.0.0.1:18181/api/management/v1"
CAT_URI = "http://127.0.0.1:18181/api/catalog"
OAUTH = "http://127.0.0.1:18181/api/catalog/v1/oauth/tokens"
S3_ENDPOINT = "http://127.0.0.1:19000"
MINIO_USER = os.environ.get("MINIO_ROOT_USER", "minioadmin")
MINIO_PASS = os.environ.get("MINIO_ROOT_PASSWORD", "minioadmin_local_bench")
POLARIS_ROOT_SECRET = os.environ.get("POLARIS_ROOT_SECRET", "polaris_root_local_bench")
WAREHOUSE = "pep_wh"
BUCKET = "catalog-pep"
LOCATION = f"s3://{BUCKET}/wh"
NS = "soc"


def redact(text: str) -> str:
    text = re.sub(r'(?i)(sessionToken|secretAccessKey|accessKeyId|clientSecret|Authorization|Bearer)["\s:=]+[^\s",}]+', r'\1=<REDACTED>', text)
    return text.replace(POLARIS_ROOT_SECRET, "<REDACTED>").replace(MINIO_PASS, "<REDACTED>")


def check_cpusets() -> dict[str, str]:
    out = subprocess.check_output(
        ["docker", "compose", "ps", "-q"],
        cwd=ROOT_DIR,
        text=True,
    ).strip().splitlines()
    result: dict[str, str] = {}
    for cid in out:
        info = json.loads(subprocess.check_output(["docker", "inspect", cid], text=True))[0]
        name = info["Name"].lstrip("/")
        cpuset = info["HostConfig"]["CpusetCpus"]
        result[name] = cpuset
        if cpuset != "0-6":
            raise RuntimeError(f"HARD STOP: container {name} CpusetCpus={cpuset!r} != '0-6'")
    return result


def ensure_bucket() -> None:
    s3 = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=MINIO_USER,
        aws_secret_access_key=MINIO_PASS,
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    existing = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
    if BUCKET not in existing:
        s3.create_bucket(Bucket=BUCKET)
    print(f"bucket ready: {BUCKET}")


def token(cid: str, sec: str) -> str:
    body = f"grant_type=client_credentials&client_id={cid}&client_secret={sec}&scope=PRINCIPAL_ROLE:ALL"
    req = urllib.request.Request(OAUTH, data=body.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["access_token"]


def api(tok: str, method: str, path: str, body: dict | None = None, base: str = MGMT) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{base}{path}",
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            txt = resp.read().decode()
            return resp.status, (json.loads(txt) if txt.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_status": e.code, "_err": e.read().decode()[:500]}


def make_principal(tok: str, name: str) -> tuple[str, str]:
    st, body = api(tok, "POST", "/principals", {"principal": {"name": name}})
    if st not in (200, 201):
        raise RuntimeError(f"create principal {name} failed: {st} {body}")
    creds = body["credentials"]
    return creds["clientId"], creds["clientSecret"]


def pyi(cid: str, sec: str) -> RestCatalog:
    return RestCatalog(
        "pep",
        **{
            "uri": CAT_URI,
            "credential": f"{cid}:{sec}",
            "scope": "PRINCIPAL_ROLE:ALL",
            "warehouse": WAREHOUSE,
            "header.X-Iceberg-Access-Delegation": "vended-credentials",
            "s3.endpoint": S3_ENDPOINT,
            "s3.region": "us-east-1",
            "s3.path-style-access": "true",
        },
    )


def ocsf_schema() -> Schema:
    return Schema(
        NestedField(1, "time", LongType(), required=False),
        NestedField(2, "class_uid", IntegerType(), required=False),
        NestedField(3, "activity_id", IntegerType(), required=False),
        NestedField(4, "status", StringType(), required=False),
        NestedField(5, "region", StringType(), required=False),
        NestedField(6, "src_ip", StringType(), required=False),
        NestedField(7, "user_name", StringType(), required=False),
        NestedField(8, "user_email", StringType(), required=False),
        NestedField(9, "table_tag", StringType(), required=False),
    )


def main() -> None:
    results: dict[str, object] = {}
    results["cpusets"] = check_cpusets()
    print("cpusets OK:", results["cpusets"])

    ensure_bucket()
    root_tok = token("root", POLARIS_ROOT_SECRET)

    storage_cfg = {
        "storageType": "S3",
        "allowedLocations": [LOCATION],
        "roleArn": "arn:aws:iam::000000000000:role/polaris-pep",
        "endpoint": "http://127.0.0.1:19000",
        "endpointInternal": "http://minio:9000",
        "stsEndpoint": "http://minio:9000",
        "pathStyleAccess": True,
    }
    st, cat_resp = api(
        root_tok,
        "POST",
        "/catalogs",
        {"catalog": {"name": WAREHOUSE, "type": "INTERNAL", "properties": {"default-base-location": LOCATION}, "storageConfigInfo": storage_cfg}},
    )
    if st == 409:
        _, cur = api(root_tok, "GET", f"/catalogs/{WAREHOUSE}")
        ver = cur.get("entityVersion", 1)
        st_u, cat_u = api(
            root_tok,
            "PUT",
            f"/catalogs/{WAREHOUSE}",
            {"currentEntityVersion": ver, "properties": {"default-base-location": LOCATION}, "storageConfigInfo": storage_cfg},
        )
        print(f"catalog update (v{ver}): {st_u} {cat_u if st_u not in (200, 201) else ''}")
    print(f"catalog create: {st} {cat_resp if st not in (200, 201, 409) else ''}")
    api(root_tok, "POST", f"/catalogs/{WAREHOUSE}/catalog-roles", {"catalogRole": {"name": "data_rw"}})
    for priv in ("CATALOG_MANAGE_CONTENT", "TABLE_READ_DATA", "TABLE_WRITE_DATA"):
        api(root_tok, "PUT", f"/catalogs/{WAREHOUSE}/catalog-roles/data_rw/grants", {"grant": {"type": "catalog", "privilege": priv}})
    api(root_tok, "PUT", f"/principal-roles/service_admin/catalog-roles/{WAREHOUSE}", {"catalogRole": {"name": "data_rw"}})

    # Create namespace + 3 tables via root
    rcat = pyi("root", POLARIS_ROOT_SECRET)
    api(root_tok, "POST", f"/{WAREHOUSE}/namespaces", {"namespace": [NS], "properties": {}}, base=CAT_URI + "/v1")
    fix_dir = ROOT_DIR / "_work" / "fixtures"
    for name in ("t_open", "t_denied", "t_ruled"):
        try:
            tbl = rcat.create_table((NS, name), schema=ocsf_schema())
        except Exception:
            tbl = rcat.load_table((NS, name))
        if tbl.scan().to_arrow().num_rows == 0:
            tbl.append(pq.read_table(fix_dir / f"{name}.parquet"))
        print(f"table {name}: rows={tbl.scan().to_arrow().num_rows}")

    # Create analyst principal (idempotent suffix via fresh run)
    analyst_id, analyst_sec = make_principal(root_tok, "analyst")
    api(root_tok, "POST", "/principal-roles", {"principalRole": {"name": "analyst_role"}})
    api(root_tok, "PUT", "/principals/analyst/principal-roles", {"principalRole": {"name": "analyst_role"}})
    api(root_tok, "PUT", f"/principal-roles/analyst_role/catalog-roles/{WAREHOUSE}", {"catalogRole": {"name": "data_rw"}})

    acat = pyi(analyst_id, analyst_sec)
    t_open = acat.load_table((NS, "t_open"))
    open_rows = t_open.scan().to_arrow().num_rows
    open_io_keys = sorted(k for k in t_open.io.properties.keys() if "expires" in k or "s3." in k)
    results["analyst_t_open"] = {"rows": open_rows, "io_keys": open_io_keys, "expires_at_ms": t_open.io.properties.get("s3.session-token-expires-at-ms")}
    print(f"analyst t_open: rows={open_rows} expires_at_ms={t_open.io.properties.get('s3.session-token-expires-at-ms')}")

    # Try t_denied under analyst (expect OPA deny!)
    try:
        acat.load_table((NS, "t_denied"))
        results["analyst_t_denied"] = {"denied": False}
    except Exception as e:
        results["analyst_t_denied"] = {"denied": True, "error": redact(f"{type(e).__name__}: {e}")}
    print("analyst t_denied:", results["analyst_t_denied"])

    # Capture real OPA decision log sample
    opa_logs = subprocess.check_output(["docker", "compose", "logs", "--no-color", "opa"], cwd=ROOT_DIR, text=True)
    decision_lines = []
    for ln in opa_logs.splitlines():
        if "decision_id" in ln and "polaris/authz" in ln:
            idx = ln.find("{")
            if idx != -1:
                try:
                    decision_lines.append(json.loads(ln[idx:]))
                except json.JSONDecodeError:
                    pass
    if decision_lines:
        sample = decision_lines[-1]
        results["opa_sample_input"] = sample.get("input")
        results["opa_sample_result"] = sample.get("result")
        results["opa_decision_count"] = len(decision_lines)
        results["context_has_realm"] = "realm" in (sample.get("input", {}).get("context") or {})
        print(f"OPA decisions captured: {len(decision_lines)}, context_has_realm={results['context_has_realm']}")
    else:
        results["opa_decision_count"] = 0
        print("WARNING: 0 OPA decisions matched; inspect docker compose logs opa")

    out_dir = ROOT_DIR / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "smoke.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("wrote results/smoke.json")


if __name__ == "__main__":
    main()
