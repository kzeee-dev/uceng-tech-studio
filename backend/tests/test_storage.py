import io

import boto3
import pytest

from app.storage import LocalMediaStorage, S3MediaStorage, sha256_stream, tenant_object_key, validate_media_signature


def test_tenant_object_key_uses_verified_uuid_components():
    key = tenant_object_key(
        "9f8d5e35-5e4d-4cc2-96f8-8efed0a0b80b",
        "c7cdb3b5-6b84-44e4-bbdb-0cbb7bb3e15c",
        ".MP4",
    )
    assert key == "9f8d5e35-5e4d-4cc2-96f8-8efed0a0b80b/c7cdb3b5-6b84-44e4-bbdb-0cbb7bb3e15c.mp4"


def test_local_storage_round_trip_and_path_traversal_protection(tmp_path):
    storage = LocalMediaStorage(tmp_path / "private-media")
    key = "9f8d5e35-5e4d-4cc2-96f8-8efed0a0b80b/c7cdb3b5-6b84-44e4-bbdb-0cbb7bb3e15c.mp4"
    assert storage.put_stream(key, io.BytesIO(b"private video"), "video/mp4") == 13
    with storage.open_stream(key) as stream:
        assert stream.read() == b"private video"

    target = tmp_path / "copy" / "media.mp4"
    storage.download_to_path(key, target)
    assert target.read_bytes() == b"private video"
    storage.delete(key)
    assert not (tmp_path / "private-media" / key).exists()

    with pytest.raises(ValueError):
        storage.put_stream("../outside.txt", io.BytesIO(b"no"), "text/plain")
    with pytest.raises(ValueError):
        storage.open_stream("../../etc/passwd")


def test_s3_adapter_uses_private_upload_and_stream_operations(monkeypatch):
    class FakeS3:
        def __init__(self):
            self.objects = {}
            self.deleted = []

        def upload_fileobj(self, stream, bucket, key, ExtraArgs):
            self.objects[(bucket, key)] = (stream.read(), ExtraArgs)

        def get_object(self, Bucket, Key):
            return {"Body": io.BytesIO(self.objects[(Bucket, Key)][0])}

        def download_file(self, bucket, key, destination):
            with open(destination, "wb") as output:
                output.write(self.objects[(bucket, key)][0])

        def delete_object(self, Bucket, Key):
            self.deleted.append((Bucket, Key))
            self.objects.pop((Bucket, Key), None)

    fake = FakeS3()
    monkeypatch.setattr(boto3, "client", lambda **kwargs: fake)
    storage = S3MediaStorage(bucket="private-bucket", endpoint_url="https://s3.example.invalid")

    key = "9f8d5e35-5e4d-4cc2-96f8-8efed0a0b80b/c7cdb3b5-6b84-44e4-bbdb-0cbb7bb3e15c.mp4"
    storage.put_stream(key, io.BytesIO(b"private object"), "video/mp4")
    assert fake.objects[("private-bucket", key)][1] == {"ContentType": "video/mp4"}
    assert "ACL" not in fake.objects[("private-bucket", key)][1]
    with storage.open_stream(key) as stream:
        assert stream.read() == b"private object"

    destination = __import__("pathlib").Path("/tmp/uceng-storage-test.bin")
    storage.download_to_path(key, destination)
    assert destination.read_bytes() == b"private object"
    destination.unlink()
    storage.delete(key)
    assert fake.deleted == [("private-bucket", key)]


def test_s3_adapter_rejects_missing_bucket_and_partial_credentials():
    with pytest.raises(ValueError, match="S3_BUCKET"):
        S3MediaStorage(bucket="")
    with pytest.raises(ValueError, match="configured together"):
        S3MediaStorage(bucket="private-bucket", access_key_id="only-half")



@pytest.mark.parametrize(
    ("filename", "header"),
    [
        ("photo.jpg", bytes.fromhex("ffd8ffe0") + b"0" * 12),
        ("photo.png", bytes.fromhex("89504e470d0a1a0a") + b"0" * 8),
        ("photo.webp", b"RIFF0000WEBP" + b"0" * 4),
        ("photo.gif", b"GIF89a" + b"0" * 10),
        ("clip.mp4", bytes.fromhex("000000186674797069736f6d") + b"0" * 4),
        ("clip.webm", bytes.fromhex("1a45dfa3") + b"0" * 12),
        ("audio.mp3", b"ID3" + b"0" * 13),
        ("audio.wav", b"RIFF0000WAVE" + b"0" * 4),
        ("audio.m4a", bytes.fromhex("00000018667479704d344120") + b"0" * 4),
        ("audio.ogg", b"OggS" + b"0" * 12),
        ("audio.aac", bytes.fromhex("fff1") + b"0" * 14),
    ],
)
def test_media_signature_accepts_matching_file_headers(filename, header):
    assert validate_media_signature(filename, header)


@pytest.mark.parametrize(
    ("filename", "header"),
    [
        ("photo.png", b"not a real png"),
        ("clip.mp4", b"account-a-video"),
        ("audio.mp3", b"plain text pretending to be audio"),
        ("unknown.exe", bytes.fromhex("000000186674797069736f6d")),
    ],
)
def test_media_signature_rejects_mismatched_or_unsupported_content(filename, header):
    assert not validate_media_signature(filename, header)


def test_sha256_stream_hashes_entire_content_and_restores_position():
    import hashlib

    stream = io.BytesIO(b"prefix-and-content")
    stream.seek(7)
    expected = hashlib.sha256(b"prefix-and-content").hexdigest()
    assert sha256_stream(stream, chunk_size=3) == expected
    assert stream.tell() == 7
    assert stream.read() == b"and-content"


def test_inventory_audit_reports_checksum_mismatch_and_legacy_rows():
    import hashlib

    from scripts.media_storage_inventory import audit_objects

    good = b"correct media bytes"
    corrupt = b"altered media bytes"
    legacy = b"legacy media bytes"

    class FakeS3:
        def __init__(self):
            self.data = {"tenant/good.mp4": good, "tenant/corrupt.mp4": corrupt, "tenant/legacy.mp4": legacy}

        def get_object(self, Bucket, Key):
            return {"Body": io.BytesIO(self.data[Key])}

    database_objects = {
        "tenant/good.mp4": {"size_bytes": len(good), "sha256": hashlib.sha256(good).hexdigest()},
        "tenant/corrupt.mp4": {"size_bytes": len(corrupt), "sha256": hashlib.sha256(good).hexdigest()},
        "tenant/legacy.mp4": {"size_bytes": len(legacy), "sha256": None},
        "tenant/missing.mp4": {"size_bytes": 12, "sha256": None},
    }
    bucket_objects = {
        key: {"Size": len(value)}
        for key, value in FakeS3().data.items()
    }
    bucket_objects["tenant/orphan.mp4"] = {"Size": 4}

    findings = audit_objects(database_objects, bucket_objects, FakeS3(), "private-bucket")

    assert findings["missing_objects"] == ["tenant/missing.mp4"]
    assert findings["orphan_objects"] == ["tenant/orphan.mp4"]
    assert findings["checksum_verified"] == 2
    assert findings["checksum_unavailable_legacy_rows"] == 1
    assert [item["key"] for item in findings["checksum_mismatches"]] == ["tenant/corrupt.mp4"]
    assert findings["size_mismatches"] == []
