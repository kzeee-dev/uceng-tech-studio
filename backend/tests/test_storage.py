import io

import boto3
import pytest

from app.storage import LocalMediaStorage, S3MediaStorage, tenant_object_key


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
