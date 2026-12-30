import mimetypes
import re
import uuid
from abc import ABC, abstractmethod
from datetime import date
from functools import lru_cache
from pathlib import Path, PurePosixPath

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.exceptions import FieldError, NotFoundError

_EXT = re.compile(r"\.[a-z0-9]{1,10}")


def clean_key(key: str) -> str:
    """A key is a relative POSIX path. Refuse anything that could leave the storage root."""
    path = PurePosixPath(key)
    if not key or "\\" in key or path.is_absolute() or any(part in ("", ".", "..") for part in key.split("/")):
        raise ValueError(f"Invalid storage key: {key!r}")
    return str(path)


def new_key(folder: str, filename: str | None) -> str:
    """folder/YYYY/MM/<uuid>.<ext>: the client's file name is never used, only its extension."""
    ext = Path(filename or "").suffix.lower()
    if not _EXT.fullmatch(ext):
        ext = ""
    today = date.today()
    return clean_key(f"{folder}/{today:%Y}/{today:%m}/{uuid.uuid4().hex}{ext}")


class Storage(ABC):
    """Where uploaded files live. Business code calls these five methods and never knows which backend it is."""

    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str | None = None) -> str: ...

    @abstractmethod
    def read(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def url(self, key: str, expires: int = 3600) -> str: ...


class LocalStorage(Storage):
    """Files under a folder on this server. Only fits a single server: a second one would not see them."""

    def __init__(self, root: str | Path, base_url: str):
        self.root = Path(root).resolve()
        self.base_url = base_url.rstrip("/")

    def _path(self, key: str) -> Path:
        path = (self.root / clean_key(key)).resolve()
        if not path.is_relative_to(self.root):  # a symlink inside root could still point outside
            raise ValueError(f"Invalid storage key: {key!r}")
        return path

    def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise NotFoundError(f"File {key} not found") from None

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def url(self, key: str, expires: int = 3600) -> str:
        # No signing on local: anyone with the URL can download. Serve private files through a route instead.
        return f"{self.base_url}/{clean_key(key)}"


class S3Storage(Storage):
    """AWS S3 or any S3-compatible service (MinIO, Cloudflare R2, DigitalOcean Spaces...) through endpoint_url.

    Credentials left None fall back to boto3's chain: AWS_* env vars, ~/.aws, or the server's IAM role.
    """

    def __init__(
        self,
        bucket: str,
        region: str | None = None,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        public_url: str | None = None,
    ):
        self.bucket = bucket
        self.public_url = public_url.rstrip("/") if public_url else None
        self.client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
        )

    def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        extra = {"ContentType": content_type} if content_type else {}
        self.client.put_object(Bucket=self.bucket, Key=clean_key(key), Body=data, **extra)
        return key

    def read(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=clean_key(key))["Body"].read()
        except self.client.exceptions.NoSuchKey:
            raise NotFoundError(f"File {key} not found") from None

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=clean_key(key))

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=clean_key(key))
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def url(self, key: str, expires: int = 3600) -> str:
        """public_url set (a public bucket or a CDN): a plain link. Otherwise a signed link valid for `expires` s."""
        if self.public_url:
            return f"{self.public_url}/{clean_key(key)}"
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": clean_key(key)}, ExpiresIn=expires
        )


@lru_cache
def get_storage() -> Storage:
    if settings.storage_driver == "s3":
        return S3Storage(
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            public_url=settings.s3_public_url,
        )
    return LocalStorage(settings.storage_local_dir, settings.storage_local_url)


async def save_upload(
    file: UploadFile,
    folder: str,
    allowed_ext: set[str],
    max_bytes: int,
    field: str = "file",
    storage: Storage | None = None,
) -> str:
    """Check an uploaded file and store it under a fresh key. Returns the key to keep in the database.

    The type is judged from the extension against allowed_ext; the client's Content-Type header is not trusted.
    Errors are 422 on `field`, in the shape Pydantic uses.
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed_ext:
        raise FieldError(field, f"File type not allowed. Allowed: {', '.join(sorted(allowed_ext))}", "file_type")
    # ponytail: reads the whole file into memory, bounded by max_bytes; stream to storage if uploads get large
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise FieldError(field, f"File is larger than {max_bytes} bytes", "file_too_large")
    if not data:
        raise FieldError(field, "File is empty", "file_empty")

    key = new_key(folder, file.filename)
    # save() is blocking I/O (an S3 request): in a thread, or every other request waits on the event loop.
    await run_in_threadpool((storage or get_storage()).save, key, data, mimetypes.guess_type(key)[0])
    return key
