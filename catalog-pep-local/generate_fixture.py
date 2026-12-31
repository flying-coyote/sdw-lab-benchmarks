"""Seeded 100,000-row synthetic OCSF-shaped authentication fixture generator for CATALOG-PEP.

Creates three Parquet tables in _work/ (gitignored) with deterministic seed 20261206:
  - t_open
  - t_denied
  - t_ruled  (intent: analyst sees only region = 'emea' and not user_email)

No real telemetry is used; all records are synthetic structured fields.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

SEED = 20261206
ROWS = 100_000
REGIONS = ["us-east", "us-west", "emea", "apac"]
OUTCOMES = ["Success", "Failure"]


def build_table(table_name: str, seed_offset: int) -> pa.Table:
    rng = random.Random(SEED + seed_offset)
    base_ts = 1_765_000_000_000  # epoch ms
    times = [base_ts + i * 1000 for i in range(ROWS)]
    regions = [rng.choice(REGIONS) for _ in range(ROWS)]
    users = [f"user_{rng.randint(0, 999):04d}" for _ in range(ROWS)]
    emails = [f"{u}@example.invalid" for u in users]
    src_ips = [f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}" for _ in range(ROWS)]
    outcomes = [rng.choice(OUTCOMES) for _ in range(ROWS)]
    activity_ids = [1 if o == "Success" else 2 for o in outcomes]
    tname = [table_name] * ROWS

    return pa.table(
        {
            "time": pa.array(times, pa.int64()),
            "class_uid": pa.array([3002] * ROWS, pa.int32()),
            "activity_id": pa.array(activity_ids, pa.int32()),
            "status": pa.array(outcomes, pa.string()),
            "region": pa.array(regions, pa.string()),
            "src_ip": pa.array(src_ips, pa.string()),
            "user_name": pa.array(users, pa.string()),
            "user_email": pa.array(emails, pa.string()),
            "table_tag": pa.array(tname, pa.string()),
        }
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    out_dir = Path(__file__).parent / "_work" / "fixtures"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, object]] = {"seed": SEED, "rows_per_table": ROWS, "tables": {}}  # type: ignore[dict-item]
    for idx, name in enumerate(["t_open", "t_denied", "t_ruled"]):
        tbl = build_table(name, idx * 100)
        path = out_dir / f"{name}.parquet"
        pq.write_table(tbl, path, compression="zstd")
        emea_count = sum(1 for r in tbl.column("region").to_pylist() if r == "emea")
        manifest["tables"][name] = {  # type: ignore[index]
            "path": str(path.name),
            "rows": tbl.num_rows,
            "columns": tbl.column_names,
            "emea_rows": emea_count,
            "sha256": sha256_file(path),
        }
        print(f"wrote {path} ({tbl.num_rows} rows, {len(tbl.column_names)} cols, emea={emea_count})")
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {manifest_path}")


if __name__ == "__main__":
    main()
