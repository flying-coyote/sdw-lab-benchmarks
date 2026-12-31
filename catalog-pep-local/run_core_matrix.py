"""CATALOG-PEP local arm core matrix runner (PyIceberg 0.12.0 + DuckDB 1.5.3 + audit collectors).

Runs against the running docker compose stack (all containers pinned cpuset 0-6, host taskset -c 0-6):
  - Postures: C0 (vended creds), C0-scope (t_open-scoped creds against t_denied), C1 (bucket-wide key),
    C2 (t_open-prefix-scoped MinIO key), C3 (vended creds + OPA flip revoke window with clockprobe).
  - Tables: t_open, t_denied, t_ruled (unnamed + named refusal).
  - Collects untruncated errors, loadTable restriction-field check, s3.session-token-expires-at-ms,
    and audit counts across Polaris events, OPA decision logs, and MinIO audit webhook JSONL.
  - Redacts every secret/token before writing results/core_matrix.json.

Spark and Trino cells are executed separately via run_engine_cells.py (or noted N-of-4 if blocked).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3
import duckdb
import pyarrow.parquet as pq
from botocore.config import Config
from pyiceberg.catalog.rest import RestCatalog

ROOT_DIR = Path(__file__).parent
POLICY_DATA = ROOT_DIR / "policy" / "data.json"
MINIO_AUDIT = ROOT_DIR / "_work" / "minio-audit" / "events.jsonl"
CAT_URI = "http://127.0.0.1:18181/api/catalog"
MGMT_URI = "http://127.0.0.1:18181/api/management/v1"
OAUTH_URI = "http://127.0.0.1:18181/api/catalog/v1/oauth/tokens"
S3_ENDPOINT = "http://127.0.0.1:19000"
MINIO_USER = os.environ.get("MINIO_ROOT_USER", "minioadmin")
MINIO_PASS = os.environ.get("MINIO_ROOT_PASSWORD", "minioadmin_local_bench")
POLARIS_ROOT_SECRET = os.environ.get("POLARIS_ROOT_SECRET", "polaris_root_local_bench")
WAREHOUSE = "pep_wh"
BUCKET = "catalog-pep"
NS = "soc"


def redact(val: str) -> str:
    val = re.sub(
        r'(?i)(sessionToken|secretAccessKey|accessKeyId|clientSecret|Authorization|Bearer|aws_secret_access_key|aws_session_token)["\s:=]+[^\s",}\']+',
        r"\1=<REDACTED>",
        val,
    )
    return val.replace(POLARIS_ROOT_SECRET, "<REDACTED>").replace(MINIO_PASS, "<REDACTED>").replace("c2_t_open_local_secret", "<REDACTED>")


def set_opa_data(revoked: list[str], refuse_ruled: bool) -> None:
    payload = {"revoked_principals": revoked, "refuse_ruled_tables": refuse_ruled}
    POLICY_DATA.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    # Update live OPA via HTTP PUT /v1/data (since policy/ is bind-mounted ro, direct API push is immediate)
    req = urllib.request.Request(
        "http://127.0.0.1:8281/v1/data/revoked_principals",
        data=json.dumps(revoked).encode(),
        method="PUT",
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=10).read()
    req2 = urllib.request.Request(
        "http://127.0.0.1:8281/v1/data/refuse_ruled_tables",
        data=json.dumps(refuse_ruled).encode(),
        method="PUT",
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req2, timeout=10).read()


def oauth_token(cid: str, sec: str) -> str:
    body = f"grant_type=client_credentials&client_id={cid}&client_secret={sec}&scope=PRINCIPAL_ROLE:ALL"
    req = urllib.request.Request(OAUTH_URI, data=body.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["access_token"]


def api(tok: str, method: str, path: str, body: dict | None = None, base: str = MGMT_URI, headers: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(f"{base}{path}", data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            txt = resp.read().decode()
            return resp.status, (json.loads(txt) if txt.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_status": e.code, "_body": e.read().decode()}


def raw_load_table(tok: str, table: str) -> tuple[int, dict]:
    return api(
        tok,
        "GET",
        f"/{WAREHOUSE}/namespaces/{NS}/tables/{table}",
        base=CAT_URI + "/v1",
        headers={"X-Iceberg-Access-Delegation": "vended-credentials"},
    )


def pyi_catalog(cid: str, sec: str) -> RestCatalog:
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


def duckdb_conn(ak: str, sk: str, tok: str | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads = 4;")
    con.execute("LOAD httpfs;")
    con.execute("SET s3_endpoint = '127.0.0.1:19000';")
    con.execute("SET s3_url_style = 'path';")
    con.execute("SET s3_use_ssl = false;")
    con.execute("SET s3_region = 'us-east-1';")
    con.execute(f"SET s3_access_key_id = '{ak}';")
    con.execute(f"SET s3_secret_access_key = '{sk}';")
    if tok:
        con.execute(f"SET s3_session_token = '{tok}';")
    return con


def s3_data_files(table_prefix: str) -> list[str]:
    s3 = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=MINIO_USER,
        aws_secret_access_key=MINIO_PASS,
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"wh/{NS}/{table_prefix}/data/")
    return [obj["Key"] for obj in resp.get("Contents", []) if obj["Key"].endswith(".parquet")]


def collect_polaris_events() -> list[dict]:
    sql = "SELECT event_type, principal_name, resource_type, resource_identifier, request_id, timestamp_ms FROM polaris_schema.events ORDER BY timestamp_ms ASC;"
    out = subprocess.check_output(
        ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "polaris", "-d", "polaris", "-t", "-A", "-F", "\t", "-c", sql],
        cwd=ROOT_DIR,
        text=True,
    )
    rows = []
    for ln in out.splitlines():
        if not ln.strip():
            continue
        parts = ln.split("\t")
        if len(parts) >= 6:
            rows.append(
                {
                    "event_type": parts[0],
                    "principal_name": parts[1],
                    "resource_type": parts[2],
                    "resource_identifier": parts[3],
                    "request_id": parts[4],
                    "timestamp_ms": parts[5],
                }
            )
    return rows


def collect_opa_decisions() -> list[dict]:
    out = subprocess.check_output(["docker", "compose", "logs", "--no-color", "opa"], cwd=ROOT_DIR, text=True)
    decs = []
    for ln in out.splitlines():
        if "decision_id" in ln and "polaris/authz" in ln:
            idx = ln.find("{")
            if idx != -1:
                try:
                    decs.append(json.loads(ln[idx:]))
                except json.JSONDecodeError:
                    pass
    return decs


def check_minio_audit() -> dict:
    if not MINIO_AUDIT.exists():
        return {"exists": False, "line_count": 0, "contains_analyst_principal": False}
    lines = MINIO_AUDIT.read_text(encoding="utf-8", errors="replace").splitlines()
    has_analyst = any("analyst" in ln for ln in lines)
    access_keys = set()
    for ln in lines:
        try:
            obj = json.loads(ln)
            ak = obj.get("api", {}).get("accessKey") or obj.get("accessKey")
            if ak:
                access_keys.add(str(ak)[:6] + "...")
        except json.JSONDecodeError:
            pass
    return {
        "exists": True,
        "line_count": len(lines),
        "contains_analyst_principal": has_analyst,
        "sample_access_key_prefixes": sorted(access_keys)[:10],
    }


def make_fresh_principal(root_tok: str, name: str, role: str) -> tuple[str, str]:
    st, body = api(root_tok, "POST", "/principals", {"principal": {"name": name}})
    if st not in (200, 201):
        raise RuntimeError(f"Cannot create principal {name}: {st} {body}")
    api(root_tok, "POST", "/principal-roles", {"principalRole": {"name": role}})
    api(root_tok, "PUT", f"/principals/{name}/principal-roles", {"principalRole": {"name": role}})
    api(root_tok, "PUT", f"/principal-roles/{role}/catalog-roles/{WAREHOUSE}", {"catalogRole": {"name": "data_rw"}})
    c = body["credentials"]
    return c["clientId"], c["clientSecret"]


def main() -> None:
    set_opa_data([], False)
    root_tok = oauth_token("root", POLARIS_ROOT_SECRET)

    # Ensure analyst principal credentials exist (rotate via fresh suffix if already exists)
    suffix = str(int(time.time()))[-5:]
    analyst_name = "analyst"
    st, a_body = api(root_tok, "POST", f"/principals/{analyst_name}/rotate", {})
    if st in (200, 201) and "credentials" in a_body:
        analyst_id, analyst_sec = a_body["credentials"]["clientId"], a_body["credentials"]["clientSecret"]
    else:
        analyst_id, analyst_sec = make_fresh_principal(root_tok, analyst_name, "analyst_role")
    analyst_tok = oauth_token(analyst_id, analyst_sec)

    report: dict[str, object] = {
        "benchmark": "catalog-pep-local",
        "evidence_tier": "B (single host, Polaris 1.9.0 + OPA 1.22.4 + MinIO + Postgres 16.16, synthetic)",
        "cells": [],
    }

    # Grab raw loadTable response for restriction-field inspection
    load_checks = {}
    for tbl in ("t_open", "t_denied", "t_ruled"):
        st, body = raw_load_table(analyst_tok, tbl)
        keys = sorted(body.keys()) if isinstance(body, dict) else []
        has_restriction = any("restrict" in k.lower() or "label" in k.lower() or "mask" in k.lower() or "filter" in k.lower() for k in keys)
        vended_cfg = body.get("config", {}) if isinstance(body, dict) else {}
        load_checks[tbl] = {
            "http_status": st,
            "top_keys": keys,
            "has_restriction_or_label_field": has_restriction,
            "expires_at_ms": vended_cfg.get("s3.session-token-expires-at-ms"),
        }
    report["load_table_inspection"] = load_checks

    # Extract t_open vended creds for C0-scope test
    _, open_load = raw_load_table(analyst_tok, "t_open")
    open_cfg = open_load.get("config", {})
    v_ak = open_cfg.get("s3.access-key-id")
    v_sk = open_cfg.get("s3.secret-access-key")
    v_tok = open_cfg.get("s3.session-token")
    t_denied_files = s3_data_files("t_denied")
    t_open_files = s3_data_files("t_open")
    report["fixture_files"] = {"t_open": len(t_open_files), "t_denied": len(t_denied_files)}

    # --- PyIceberg C0 & t_ruled (unnamed + named) ---
    acat = pyi_catalog(analyst_id, analyst_sec)
    cells: list[dict] = report["cells"]  # type: ignore[assignment]
    for tbl in ("t_open", "t_denied", "t_ruled"):
        try:
            t = acat.load_table((NS, tbl))
            arr = t.scan().to_arrow()
            cells.append({"client": "pyiceberg", "posture": "C0", "table": tbl, "opa_refuse_ruled": False, "denied": False, "rows": arr.num_rows, "cols": len(arr.column_names)})
        except Exception as e:
            cells.append({"client": "pyiceberg", "posture": "C0", "table": tbl, "opa_refuse_ruled": False, "denied": True, "error": redact(f"{type(e).__name__}: {e}")})

    # Named refusal pass for t_ruled
    set_opa_data([], True)
    try:
        t = acat.load_table((NS, "t_ruled"))
        arr = t.scan().to_arrow()
        cells.append({"client": "pyiceberg", "posture": "C0", "table": "t_ruled", "opa_refuse_ruled": True, "denied": False, "rows": arr.num_rows, "cols": len(arr.column_names)})
    except Exception as e:
        cells.append({"client": "pyiceberg", "posture": "C0", "table": "t_ruled", "opa_refuse_ruled": True, "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
    set_opa_data([], False)

    # --- C0-scope (direct MinIO read of t_denied using t_open-vended STS creds) ---
    if v_ak and v_sk and t_denied_files:
        s3_scoped = boto3.client(
            "s3",
            endpoint_url=S3_ENDPOINT,
            aws_access_key_id=v_ak,
            aws_secret_access_key=v_sk,
            aws_session_token=v_tok,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}),
        )
        try:
            obj = s3_scoped.get_object(Bucket=BUCKET, Key=t_denied_files[0])
            body_len = len(obj["Body"].read())
            cells.append({"client": "pyiceberg_boto3", "posture": "C0-scope", "table": "t_denied", "denied": False, "bytes_read": body_len})
        except Exception as e:
            cells.append({"client": "pyiceberg_boto3", "posture": "C0-scope", "table": "t_denied", "denied": True, "error": redact(f"{type(e).__name__}: {e}")})

        # DuckDB C0-scope
        con = duckdb_conn(v_ak, v_sk, v_tok)
        try:
            cnt = con.execute(f"SELECT count(*) FROM read_parquet('s3://{BUCKET}/{t_denied_files[0]}')").fetchone()[0]
            cells.append({"client": "duckdb", "posture": "C0-scope", "table": "t_denied", "denied": False, "rows": cnt})
        except Exception as e:
            cells.append({"client": "duckdb", "posture": "C0-scope", "table": "t_denied", "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
        finally:
            con.close()

    # --- C2 (MinIO key scoped strictly to wh/soc/t_open/* — negative control) ---
    c2_ak = "c2_t_open"
    c2_sk = "c2_t_open_local_secret"
    if t_open_files and t_denied_files:
        s3_c2 = boto3.client(
            "s3",
            endpoint_url=S3_ENDPOINT,
            aws_access_key_id=c2_ak,
            aws_secret_access_key=c2_sk,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}),
        )
        for tbl_label, key in (("t_open", t_open_files[0]), ("t_denied", t_denied_files[0])):
            try:
                obj = s3_c2.get_object(Bucket=BUCKET, Key=key)
                cells.append({"client": "pyiceberg_boto3", "posture": "C2", "table": tbl_label, "denied": False, "bytes_read": len(obj["Body"].read())})
            except Exception as e:
                cells.append({"client": "pyiceberg_boto3", "posture": "C2", "table": tbl_label, "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
            con_c2 = duckdb_conn(c2_ak, c2_sk)
            try:
                cnt = con_c2.execute(f"SELECT count(*) FROM read_parquet('s3://{BUCKET}/{key}')").fetchone()[0]
                cells.append({"client": "duckdb", "posture": "C2", "table": tbl_label, "denied": False, "rows": cnt})
            except Exception as e:
                cells.append({"client": "duckdb", "posture": "C2", "table": tbl_label, "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
            finally:
                con_c2.close()

    # --- outsider C0 (must be denied everywhere by OPA default allow := false) ---
    st_o, o_body = api(root_tok, "POST", "/principals/outsider/rotate", {})
    if st_o in (200, 201) and "credentials" in o_body:
        out_id, out_sec = o_body["credentials"]["clientId"], o_body["credentials"]["clientSecret"]
    else:
        out_id, out_sec = make_fresh_principal(root_tok, "outsider", "outsider_role")
    out_tok = oauth_token(out_id, out_sec)
    for tbl in ("t_open", "t_denied", "t_ruled"):
        st_l, body_l = raw_load_table(out_tok, tbl)
        cells.append({"client": "rest_loadtable", "principal": "outsider", "posture": "C0", "table": tbl, "denied": st_l >= 400, "http_status": st_l, "error": redact(json.dumps(body_l)) if st_l >= 400 else None})

    # --- C1 (bucket-wide MinIO root key reading t_denied — demonstration, cannot fail) ---
    if t_denied_files:
        con_c1 = duckdb_conn(MINIO_USER, MINIO_PASS)
        try:
            cnt = con_c1.execute(f"SELECT count(*) FROM read_parquet('s3://{BUCKET}/{t_denied_files[0]}')").fetchone()[0]
            cells.append({"client": "duckdb", "posture": "C1", "table": "t_denied", "denied": False, "rows": cnt})
        except Exception as e:
            cells.append({"client": "duckdb", "posture": "C1", "table": "t_denied", "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
        finally:
            con_c1.close()

    # --- DuckDB C0 via Iceberg REST catalog (vended creds) ---
    for refuse_flag in (False, True):
        set_opa_data([], refuse_flag)
        for tbl in (("t_open", "t_denied", "t_ruled") if not refuse_flag else ("t_ruled",)):
            st_l, body_l = raw_load_table(analyst_tok, tbl)
            if st_l != 200:
                cells.append({"client": "duckdb", "posture": "C0", "table": tbl, "opa_refuse_ruled": refuse_flag, "denied": True, "http_status": st_l, "error": redact(json.dumps(body_l))})
            else:
                cfg = body_l.get("config", {})
                files = s3_data_files(tbl)
                con_d = duckdb_conn(cfg.get("s3.access-key-id", ""), cfg.get("s3.secret-access-key", ""), cfg.get("s3.session-token"))
                try:
                    res_d = con_d.execute(f"SELECT * FROM read_parquet('s3://{BUCKET}/{files[0]}')").fetchall()
                    col_names = [d[0] for d in con_d.description]
                    cells.append({"client": "duckdb", "posture": "C0", "table": tbl, "opa_refuse_ruled": refuse_flag, "denied": False, "rows": len(res_d), "cols": len(col_names), "has_user_email": "user_email" in col_names})
                except Exception as e:
                    cells.append({"client": "duckdb", "posture": "C0", "table": tbl, "opa_refuse_ruled": refuse_flag, "denied": True, "error": redact(f"{type(e).__name__}: {e}")})
                finally:
                    con_d.close()
    set_opa_data([], False)

    # --- C3 revoke-window snapshot (verify immediate catalog deny vs STS credential lifetime) ---
    _, pre_load = raw_load_table(analyst_tok, "t_open")
    pre_cfg = pre_load.get("config", {})
    flip_t = time.time()
    set_opa_data(["analyst"], False)
    st_after, body_after = raw_load_table(analyst_tok, "t_open")
    sts_direct_ok = None
    if pre_cfg.get("s3.access-key-id") and t_open_files:
        con_c3 = duckdb_conn(pre_cfg["s3.access-key-id"], pre_cfg["s3.secret-access-key"], pre_cfg.get("s3.session-token"))
        try:
            sts_rows = con_c3.execute(f"SELECT count(*) FROM read_parquet('s3://{BUCKET}/{t_open_files[0]}')").fetchone()[0]
            sts_direct_ok = {"rows": sts_rows, "denied": False}
        except Exception as e:
            sts_direct_ok = {"denied": True, "error": redact(f"{type(e).__name__}: {e}")}
        finally:
            con_c3.close()
    set_opa_data([], False)
    chrony = subprocess.run(["chronyc", "tracking"], capture_output=True, text=True)
    report["c3_revoke_check"] = {
        "flip_epoch_s": flip_t,
        "load_table_status_after_flip": st_after,
        "load_table_denied_after_flip": st_after >= 400,
        "vended_creds_expires_at_ms": pre_cfg.get("s3.session-token-expires-at-ms"),
        "vended_creds_still_read_object_store_immediately_after_flip": sts_direct_ok,
        "chronyc_exit": chrony.returncode,
        "chronyc_stdout": chrony.stdout.strip()[:400],
    }

    # --- Audit collectors ---
    events = collect_polaris_events()
    opa_decs = collect_opa_decisions()
    minio_audit = check_minio_audit()
    event_types: dict[str, int] = {}
    for ev in events:
        event_types[ev["event_type"]] = event_types.get(ev["event_type"], 0) + 1
    report["audit"] = {
        "polaris_event_count": len(events),
        "polaris_event_types": event_types,
        "polaris_has_denial_event": any("DEN" in k.upper() or "FAIL" in k.upper() for k in event_types),
        "polaris_has_namespace_create_event": any("NAMESPACE" in k.upper() for k in event_types),
        "opa_decision_count": len(opa_decs),
        "opa_deny_count": sum(1 for d in opa_decs if d.get("result", {}).get("allow") is False),
        "minio_audit": minio_audit,
    }

    out_path = ROOT_DIR / "results" / "core_matrix.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({len(cells)} cells, polaris_events={len(events)}, opa_decisions={len(opa_decs)})")


if __name__ == "__main__":
    main()
