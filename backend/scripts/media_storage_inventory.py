"""Read-only inventory of private media objects against PostgreSQL metadata.

Run with a dedicated audit identity that can see every tenant row (RLS-safe
privileged role). This command never deletes or mutates database/object data.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import boto3
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required")
    return value


def main() -> int:
    database_url = required("MEDIA_AUDIT_DATABASE_URL")
    bucket = required("S3_BUCKET")
    endpoint = os.getenv("S3_ENDPOINT_URL", "").strip() or None
    region = os.getenv("S3_REGION", "").strip() or None
    access_key = os.getenv("S3_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("S3_SECRET_ACCESS_KEY", "").strip()
    if bool(access_key) != bool(secret_key):
        raise SystemExit("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be set together")
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        raise SystemExit("MEDIA_AUDIT_DATABASE_URL must be PostgreSQL")
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")

    client_args = {"service_name": "s3", "endpoint_url": endpoint, "region_name": region}
    if access_key:
        client_args.update(aws_access_key_id=access_key, aws_secret_access_key=secret_key)
    s3 = boto3.client(**client_args)

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            role = conn.execute(text("""
                SELECT rolsuper, rolbypassrls
                FROM pg_roles WHERE rolname = current_user
            """)).mappings().one()
            if role["rolsuper"] or not role["rolbypassrls"]:
                raise SystemExit(
                    "Audit DB role must be a dedicated non-superuser BYPASSRLS role "
                    "so forced tenant RLS cannot silently hide other accounts."
                )
            rows = conn.execute(text("""
                SELECT user_id::text AS user_id, stored_name, size_bytes
                FROM media_assets
                WHERE stored_name IS NOT NULL AND stored_name <> ''
            """)).mappings().all()
        database_objects = {row["stored_name"]: dict(row) for row in rows}
        bucket_objects = {}
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            for item in page.get("Contents", []):
                bucket_objects[item["Key"]] = item

        missing_objects = sorted(set(database_objects) - set(bucket_objects))
        orphan_objects = sorted(set(bucket_objects) - set(database_objects))
        size_mismatches = []
        for key in sorted(set(database_objects) & set(bucket_objects)):
            expected = int(database_objects[key]["size_bytes"])
            actual = int(bucket_objects[key]["Size"])
            if expected != actual:
                size_mismatches.append({"key": key, "database_bytes": expected, "object_bytes": actual})

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "bucket": bucket,
            "database_media_rows": len(database_objects),
            "bucket_objects": len(bucket_objects),
            "missing_objects": missing_objects,
            "orphan_objects": orphan_objects,
            "size_mismatches": size_mismatches,
            "checksum_note": (
                "No trusted content digest is currently persisted in media_assets. "
                "S3 checksum fields are provider-dependent; this report compares object sizes only "
                "and does not claim end-to-end checksum verification."
            ),
            "deletion_performed": False,
        }
        output = os.getenv("MEDIA_AUDIT_REPORT", "media-storage-inventory.json")
        with open(output, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print(json.dumps({k: v for k, v in report.items() if k not in {"missing_objects", "orphan_objects"}}, indent=2))
        print(f"Full report: {output}")
        return 0 if not missing_objects and not orphan_objects and not size_mismatches else 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
