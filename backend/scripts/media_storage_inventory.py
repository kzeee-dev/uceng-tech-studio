"""Read-only inventory of private media objects against PostgreSQL metadata.

Run with a dedicated audit identity that can see every tenant row (RLS-safe
privileged role). This command never deletes or mutates database/object data.
"""
from __future__ import annotations

import hashlib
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


def _sha256_s3_object(s3, bucket: str, key: str) -> str:
    """Read and hash S3 object bytes; ETags are not trusted as content digests."""
    body = s3.get_object(Bucket=bucket, Key=key)["Body"]
    digest = hashlib.sha256()
    try:
        while True:
            chunk = body.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    finally:
        body.close()
    return digest.hexdigest()


def begin_read_only_transaction(connection) -> None:
    """Make the current PostgreSQL transaction read-only before any query runs."""
    connection.exec_driver_sql("SET TRANSACTION READ ONLY")


def audit_objects(database_objects: dict, bucket_objects: dict, s3, bucket: str) -> dict:
    """Compare DB metadata with bucket contents without mutating either source."""
    missing_objects = sorted(set(database_objects) - set(bucket_objects))
    orphan_objects = sorted(set(bucket_objects) - set(database_objects))
    size_mismatches = []
    checksum_mismatches = []
    checksum_verified = 0
    checksum_unavailable = 0
    for key in sorted(set(database_objects) & set(bucket_objects)):
        expected_size = int(database_objects[key]["size_bytes"])
        actual_size = int(bucket_objects[key]["Size"])
        if expected_size != actual_size:
            size_mismatches.append({"key": key, "database_bytes": expected_size, "object_bytes": actual_size})
        expected_sha256 = database_objects[key].get("sha256")
        if expected_sha256:
            actual_sha256 = _sha256_s3_object(s3, bucket, key)
            checksum_verified += 1
            if actual_sha256 != expected_sha256:
                checksum_mismatches.append({"key": key, "database_sha256": expected_sha256, "object_sha256": actual_sha256})
        else:
            checksum_unavailable += 1
    return {
        "missing_objects": missing_objects,
        "orphan_objects": orphan_objects,
        "size_mismatches": size_mismatches,
        "checksum_mismatches": checksum_mismatches,
        "checksum_verified": checksum_verified,
        "checksum_unavailable_legacy_rows": checksum_unavailable,
    }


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
            with conn.begin():
                # Must be the first statement: prevent accidental writes even if
                # future audit code is changed or an unsafe query is introduced.
                begin_read_only_transaction(conn)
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
                    SELECT user_id::text AS user_id, stored_name, size_bytes, sha256
                    FROM media_assets
                    WHERE stored_name IS NOT NULL AND stored_name <> ''
                """)).mappings().all()
        database_objects = {row["stored_name"]: dict(row) for row in rows}
        bucket_objects = {}
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            for item in page.get("Contents", []):
                bucket_objects[item["Key"]] = item

        findings = audit_objects(database_objects, bucket_objects, s3, bucket)
        missing_objects = findings["missing_objects"]
        orphan_objects = findings["orphan_objects"]
        size_mismatches = findings["size_mismatches"]
        checksum_mismatches = findings["checksum_mismatches"]
        checksum_verified = findings["checksum_verified"]
        checksum_unavailable = findings["checksum_unavailable_legacy_rows"]

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "bucket": bucket,
            "database_media_rows": len(database_objects),
            "bucket_objects": len(bucket_objects),
            "missing_objects": missing_objects,
            "orphan_objects": orphan_objects,
            "size_mismatches": size_mismatches,
            "checksum_mismatches": checksum_mismatches,
            "checksum_verified": checksum_verified,
            "checksum_unavailable_legacy_rows": checksum_unavailable,
            "checksum_note": (
                "SHA-256 is computed from stored object bytes and compared with the upload-time "
                "digest. Legacy rows with NULL sha256 are reported as unavailable, not verified."
            ),
            "deletion_performed": False,
        }
        output = os.getenv("MEDIA_AUDIT_REPORT", "media-storage-inventory.json")
        with open(output, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print(json.dumps({k: v for k, v in report.items() if k not in {"missing_objects", "orphan_objects"}}, indent=2))
        print(f"Full report: {output}")
        return 0 if not missing_objects and not orphan_objects and not size_mismatches and not checksum_mismatches else 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
