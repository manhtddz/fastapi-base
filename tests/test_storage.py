from datetime import date
from urllib.parse import parse_qs, urlparse

import boto3
import pytest
from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
from moto import mock_aws

from app.core.exceptions import NotFoundError, register_exception_handlers
from app.core.storage import LocalStorage, S3Storage, clean_key, new_key, save_upload


@pytest.fixture
def local(tmp_path):
    return LocalStorage(tmp_path, "/files")


@pytest.fixture
def s3(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")  # never reach a real account
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="demo")
        yield S3Storage(bucket="demo", region="us-east-1")


@pytest.mark.parametrize("backend", ["local", "s3"])
def test_save_read_exists_delete(backend, request):
    storage = request.getfixturevalue(backend)
    storage.save("avatars/a.png", b"png-bytes", "image/png")

    assert storage.exists("avatars/a.png")
    assert storage.read("avatars/a.png") == b"png-bytes"
    storage.delete("avatars/a.png")
    assert not storage.exists("avatars/a.png")
    with pytest.raises(NotFoundError):
        storage.read("avatars/a.png")
    storage.delete("avatars/a.png")  # deleting twice is fine


@pytest.mark.parametrize("key", ["../etc/passwd", "/abs/path", "a/../../b", "a\\b", "", "a//b", "./a"])
def test_keys_that_could_escape_are_refused(key, local):
    with pytest.raises(ValueError):
        clean_key(key)
    with pytest.raises(ValueError):
        local.save(key, b"x")


def test_new_key_drops_client_file_name():
    key = new_key("avatars", "../../My Photo.PNG")
    today = date.today()
    assert key.startswith(f"avatars/{today:%Y}/{today:%m}/") and key.endswith(".png")
    assert "Photo" not in key and ".." not in key
    # An extension that is not plain [a-z0-9] is dropped instead of reaching the key.
    assert "." not in new_key("docs", "x.ph p").rsplit("/", 1)[1]
    assert "." not in new_key("docs", None).rsplit("/", 1)[1]


def test_urls(local, s3):
    assert local.url("avatars/a.png") == "/files/avatars/a.png"

    signed = urlparse(s3.url("avatars/a.png", expires=60))
    assert signed.path.endswith("/avatars/a.png")
    assert parse_qs(signed.query)["X-Amz-Expires"] == ["60"] and "X-Amz-Signature" in parse_qs(signed.query)

    cdn = S3Storage(bucket="demo", region="us-east-1", public_url="https://cdn.example.com/")
    assert cdn.url("avatars/a.png") == "https://cdn.example.com/avatars/a.png"


def test_save_upload(tmp_path):
    storage = LocalStorage(tmp_path, "/files")
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/upload")
    async def upload(file: UploadFile):
        return {"key": await save_upload(file, "avatars", {".png", ".jpg"}, max_bytes=10, storage=storage)}

    client = TestClient(app)

    ok = client.post("/upload", files={"file": ("me.PNG", b"12345", "image/png")})
    assert ok.status_code == 200
    assert storage.read(ok.json()["key"]) == b"12345"

    for name, data, error_type in [
        ("shell.php", b"<?php", "file_type"),
        ("fake.png.php", b"<?php", "file_type"),  # only the last extension counts
        ("big.png", b"x" * 11, "file_too_large"),
        ("empty.png", b"", "file_empty"),
    ]:
        r = client.post("/upload", files={"file": (name, data, "image/png")})  # header lies: ignored
        assert r.status_code == 422
        assert r.json()["detail"][0]["type"] == error_type
        assert r.json()["detail"][0]["loc"] == ["body", "file"]
