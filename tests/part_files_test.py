"""The parts bucket: signing its requests, and where a release's files go (fs_cli/part_files.py)."""

import datetime
import hashlib

import pytest

from fs_cli import part_files
from fs_cli.part_files import Bucket, Credentials, PartFilesError, release_prefix, sign


def test_requests_are_signed_as_aws_documents():
    # AWS's Signature Version 4 example "GET Object", signature and all
    empty = hashlib.sha256(b"").hexdigest()
    headers = {
        "host": "examplebucket.s3.amazonaws.com",
        "range": "bytes=0-9",
        "x-amz-content-sha256": empty,
        "x-amz-date": "20130524T000000Z",
    }
    authorization = sign("GET", "https://examplebucket.s3.amazonaws.com/test.txt", headers, empty,
                         "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                         datetime.datetime(2013, 5, 24, tzinfo=datetime.timezone.utc), "us-east-1")
    assert authorization == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )


def test_a_release_and_a_test_release_have_folders_of_their_own():
    assert release_prefix("fasteners", "1.2.0") == "fasteners/v1.2.0"
    assert part_files.test_prefix("fasteners", "ethan/part-files", "1a2b3c4d5e") == "test/fasteners/ethan-part-files-1a2b3c4"
    assert part_files.test_prefix("fasteners", None, None) == "test/fasteners/no-branch"


class Response:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.ok = status_code < 400
        self.text = ""


class Session:
    def __init__(self, *statuses: int):
        self.statuses = list(statuses)
        self.requests = []

    def request(self, method, url, data=None, timeout=None, headers=None):
        self.requests.append((method, url, data, headers))
        return Response(self.statuses.pop(0))


CREDENTIALS = Credentials("https://account.r2.cloudflarestorage.com", "parts", "key", "secret")


def test_the_bucket_puts_and_heads_its_objects_by_path():
    session = Session(200, 404, 200)
    bucket = Bucket(CREDENTIALS, session)
    bucket.put("fasteners/v1.2.0/index.json", b"{}", "application/json")
    assert not bucket.exists("fasteners/v1.3.0/index.json")
    assert bucket.exists("fasteners/v1.2.0/index.json")
    method, url, data, headers = session.requests[0]
    assert (method, url, data) == ("PUT", "https://account.r2.cloudflarestorage.com/parts/fasteners/v1.2.0/index.json", b"{}")
    assert headers["host"] == "account.r2.cloudflarestorage.com"
    assert headers["x-amz-content-sha256"] == hashlib.sha256(b"{}").hexdigest()
    assert "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date" in headers["Authorization"]
    assert "/auto/s3/aws4_request" in headers["Authorization"]


def test_a_put_is_retried_only_when_the_bucket_might_take_it_later():
    bucket = Bucket(CREDENTIALS, Session(503, 200))
    bucket.put("a.png", b"png", "image/png")
    with pytest.raises(PartFilesError, match="answered 403"):
        Bucket(CREDENTIALS, Session(403)).put("a.png", b"png", "image/png")


def test_the_credentials_come_from_the_environment():
    with pytest.raises(PartFilesError, match="R2_BUCKET, R2_SECRET_ACCESS_KEY"):
        Credentials.from_environment({"R2_ENDPOINT": "https://x", "R2_ACCESS_KEY_ID": "key"})
    environ = {"R2_ENDPOINT": "https://x", "R2_BUCKET": "parts", "R2_ACCESS_KEY_ID": "key", "R2_SECRET_ACCESS_KEY": "s"}
    assert Credentials.from_environment(environ).bucket == "parts"
