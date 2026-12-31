"""Check Spark Iceberg 1.12.0 runtime availability and prepare runner."""
from __future__ import annotations

import os
import sys

# Usage inside apache/spark:4.1.4 container:
#   /opt/spark/bin/spark-submit --master local[4] \
#     --packages org.apache.iceberg:iceberg-spark-runtime-4.1_2.13:1.12.0 \
#     /app/spark_cell.py <mode> <table_name> <client_id> <client_secret> [direct_s3_path]
import json
from pyspark.sql import SparkSession


def main() -> None:
    mode, tbl, cid, sec = sys.argv[1:5]
    direct_path = sys.argv[5] if len(sys.argv) > 5 else None
    builder = (
        SparkSession.builder.appName(f"catalog-pep-{mode}-{tbl}")
        .master("local[4]")
        .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .config("spark.sql.catalog.pep", "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.pep.type", "rest")
        .config("spark.sql.catalog.pep.uri", "http://polaris:8181/api/catalog")
        .config("spark.sql.catalog.pep.warehouse", "pep_wh")
        .config("spark.sql.catalog.pep.credential", f"{cid}:{sec}")
        .config("spark.sql.catalog.pep.scope", "PRINCIPAL_ROLE:ALL")
        .config("spark.sql.catalog.pep.header.X-Iceberg-Access-Delegation", "vended-credentials")
        .config("spark.sql.catalog.pep.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
        .config("spark.sql.catalog.pep.s3.endpoint", "http://minio:9000")
        .config("spark.sql.catalog.pep.s3.path-style-access", "true")
        .config("spark.sql.catalog.pep.client.region", "us-east-1")
    )
    spark = builder.getOrCreate()
    try:
        if mode == "catalog":
            df = spark.table(f"pep.soc.{tbl}")
            print(json.dumps({"ok": True, "rows": df.count(), "cols": list(df.columns)}))
        elif mode == "direct" and direct_path:
            df = spark.read.parquet(direct_path)
            print(json.dumps({"ok": True, "rows": df.count(), "cols": list(df.columns)}))
        else:
            raise ValueError(f"Unknown mode: {mode}")
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
