"""Private media storage adapters.

The database row and verified tenant scope remain the authorization boundary.
Object-key prefixes are defense-in-depth only; never authorize from a key alone.
"""
from __future__ import annotations

import hashlib
import shutil
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol
from uuid import UUID


class MediaStorage(Protocol):
    def put_stream(self, key: str, stream: BinaryIO, content_type: str) -> int: ...
    def open_stream(self, key: str): ...
    def download_to_path(self, key: str, destination: Path) -> None: ...
    def delete(self, key: str) -> None: ...



_MEDIA_SIGNATURES = {
    ".jpg": lambda data: data.startswith(b"\xff\xd8\xff"),
    ".jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
    ".png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
    ".webp": lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    ".gif": lambda data: data.startswith((b"GIF87a", b"GIF89a")),
    ".mp4": lambda data: len(data) >= 12 and data[4:8] == b"ftyp",
    ".m4v": lambda data: len(data) >= 12 and data[4:8] == b"ftyp",
    ".mov": lambda data: len(data) >= 12 and data[4:8] == b"ftyp",
    ".webm": lambda data: data.startswith(b"\x1a\x45\xdf\xa3"),
    ".mkv": lambda data: data.startswith(b"\x1a\x45\xdf\xa3"),
    ".flac": lambda data: data.startswith(b"fLaC"),
    ".mp3": lambda data: data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0),
    ".wav": lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE",
    ".m4a": lambda data: len(data) >= 12 and data[4:8] == b"ftyp",
    ".ogg": lambda data: data.startswith(b"OggS"),
    ".aac": lambda data: len(data) >= 2 and data[0] == 0xff and data[1] & 0xf6 == 0xf0,
}


def sha256_stream(stream: BinaryIO, chunk_size: int = 1024 * 1024) -> str:
    """Hash the complete stream without changing its current position."""
    position = stream.tell()
    digest = hashlib.sha256()
    try:
        stream.seek(0)
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    finally:
        stream.seek(position)
    return digest.hexdigest()


def validate_media_signature(filename: str, header: bytes) -> bool:
    """Check file content against the allowed extension; MIME headers are untrusted."""
    suffix = Path(filename or "").suffix.lower()
    validator = _MEDIA_SIGNATURES.get(suffix)
    return bool(validator and validator(header[:16]))

def tenant_object_key(owner_id: str, object_id: str, suffix: str = "") -> str:
    owner = str(UUID(owner_id))
    object_name = str(UUID(object_id))
    if suffix and (not suffix.startswith(".") or "/" in suffix or "\\" in suffix):
        raise ValueError("Invalid media suffix.")
    return f"{owner}/{object_name}{suffix.lower()}"


class LocalMediaStorage:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not isinstance(key, str) or not key or "\\" in key:
            raise ValueError("Invalid media object key.")
        relative = PurePosixPath(key)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError("Invalid media object key.")
        target = (self.root / Path(*relative.parts)).resolve()
        if self.root not in target.parents:
            raise ValueError("Media object key escapes the storage root.")
        return target

    def put_stream(self, key: str, stream: BinaryIO, content_type: str) -> int:
        del content_type  # The tenant-scoped database row stores the detected MIME type.
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(stream, "seek"):
            stream.seek(0)
        with destination.open("wb") as output:
            shutil.copyfileobj(stream, output, length=1024 * 1024)
        return destination.stat().st_size

    def open_stream(self, key: str):
        return self._path(key).open("rb")

    def download_to_path(self, key: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self._path(key), destination)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3MediaStorage:
    def __init__(
        self,
        bucket: str,
        endpoint_url: str = "",
        region: str = "",
        access_key_id: str = "",
        secret_access_key: str = "",
        session_token: str = "",
        addressing_style: str = "auto",
    ):
        if not bucket.strip():
            raise ValueError("S3_BUCKET is required for S3 media storage.")
        if bool(access_key_id) != bool(secret_access_key):
            raise ValueError("S3 access key ID and secret must be configured together.")
        import boto3
        from botocore.config import Config

        client_args = {
            "service_name": "s3",
            "endpoint_url": endpoint_url or None,
            "region_name": region or None,
        }
        if access_key_id:
            client_args["aws_access_key_id"] = access_key_id
            client_args["aws_secret_access_key"] = secret_access_key
        if session_token:
            client_args["aws_session_token"] = session_token
        self.client = boto3.client(
            **client_args,
            config=Config(s3={"addressing_style": addressing_style}),
        )
        self.bucket = bucket

    @staticmethod
    def _validate_key(key: str) -> str:
        if not key or key.startswith("/") or "\\" in key or ".." in PurePosixPath(key).parts:
            raise ValueError("Invalid media object key.")
        return key

    def put_stream(self, key: str, stream: BinaryIO, content_type: str) -> int:
        key = self._validate_key(key)
        if hasattr(stream, "seek"):
            stream.seek(0)
        self.client.upload_fileobj(
            stream,
            self.bucket,
            key,
            ExtraArgs={"ContentType": content_type or "application/octet-stream"},
        )
        return -1  # Caller already measured the stream before upload.

    def open_stream(self, key: str):
        response = self.client.get_object(Bucket=self.bucket, Key=self._validate_key(key))
        return response["Body"]

    def download_to_path(self, key: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, self._validate_key(key), str(destination))

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._validate_key(key))


@lru_cache(maxsize=8)
def _storage_for_config(
    backend: str,
    root: str,
    bucket: str,
    endpoint_url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
    session_token: str,
    addressing_style: str,
):
    if backend == "local":
        return LocalMediaStorage(Path(root))
    if backend == "s3":
        return S3MediaStorage(
            bucket=bucket,
            endpoint_url=endpoint_url,
            region=region,
            access_key_id=access_key_id,
            secret_access_key=secret_access_key,
            session_token=session_token,
            addressing_style=addressing_style,
        )
    raise ValueError("MEDIA_STORAGE_BACKEND must be 'local' or 's3'.")


def get_media_storage(local_root: Path) -> MediaStorage:
    from .config import settings

    return _storage_for_config(
        settings.media_storage_backend.strip().lower(),
        str(local_root.expanduser().resolve()),
        settings.s3_bucket,
        settings.s3_endpoint_url,
        settings.s3_region,
        settings.s3_access_key_id,
        settings.s3_secret_access_key,
        settings.s3_session_token,
        settings.s3_addressing_style,
    )
