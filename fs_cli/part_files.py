"""A part set's release's files, for FRCDesignApp: its catalog (`fs_cli.render.write_catalog`: every configuration's
thumbnails, STEP file and metadata, and their `index.json`), uploaded to the parts bucket under a folder of its own
(`<set>/<version>/`), which the manifest released beside its Part Studios names (`partFiles`). FRCDesignApp copies
them when it loads that version, so it shows and downloads the parts without asking Onshape.

The bucket is Cloudflare R2, reached through its S3 API, signed here (AWS Signature Version 4) as no more than a PUT
and a HEAD is needed. See docs/parts.md#files-for-frcdesignapp.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import datetime
import hashlib
import hmac
import os
import pathlib
import re
import urllib.parse
from typing import Callable

import requests

# Where a release's files are found: `partFiles` in its manifest
PART_FILES_KEY = "partFiles"
INDEX_NAME = "index.json"
TEST_FOLDER = "test"

# Read from the environment, as the Onshape keys are
ENVIRONMENT = ("R2_ENDPOINT", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")

_CONTENT_TYPES = {
    ".png": "image/png",
    ".step": "model/step",
    ".json": "application/json",
    ".glb": "model/gltf-binary",
}
_UPLOADS_AT_ONCE = 16


class PartFilesError(Exception):
    pass


def release_prefix(part_set: str, version: str) -> str:
    """A release's folder: `fasteners/v1.2.0`."""
    return f"{part_set}/v{version}"


def test_prefix(part_set: str, branch: str | None, commit: str | None) -> str:
    """A test release's folder, named for its branch and commit as its versions are: `test/fasteners/my-branch-1a2b3c4`.
    A branch's slashes become dashes, keeping it one folder."""
    branch = re.sub(r"[^A-Za-z0-9._-]+", "-", branch or "no-branch").strip("-") or "no-branch"
    return f"{TEST_FOLDER}/{part_set}/{branch}" + (f"-{commit[:7]}" if commit else "")


@dataclasses.dataclass
class Credentials:
    endpoint: str  # https://<account id>.r2.cloudflarestorage.com
    bucket: str
    access_key_id: str
    secret_access_key: str

    @staticmethod
    def from_environment(environ=os.environ) -> Credentials:
        missing = [name for name in ENVIRONMENT if not environ.get(name)]
        if missing:
            raise PartFilesError(
                f"Uploading a part set's files for FRCDesignApp needs {', '.join(missing)} set (see docs/parts.md); "
                "--no-part-files releases without them, and the app renders the set through Onshape"
            )
        return Credentials(*(environ[name] for name in ENVIRONMENT))


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


def sign(method: str, url: str, headers: dict[str, str], payload_hash: str, access_key_id: str, secret_access_key: str,
         now: datetime.datetime, region: str = "auto") -> str:
    """The `Authorization` header of an S3 request (Signature Version 4), signing `headers` (which hold `host`,
    `x-amz-date` and `x-amz-content-sha256`), for `url` without a query."""
    date = now.strftime("%Y%m%d")
    path = urllib.parse.quote(urllib.parse.urlsplit(url).path or "/", safe="/-_.~")
    canonical_headers = {name.lower(): " ".join(value.split()) for name, value in headers.items()}
    signed = ";".join(sorted(canonical_headers))
    canonical = "\n".join([
        method,
        path,
        "",
        "".join(f"{name}:{canonical_headers[name]}\n" for name in sorted(canonical_headers)),
        signed,
        payload_hash,
    ])
    scope = f"{date}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", now.strftime("%Y%m%dT%H%M%SZ"), scope,
                         hashlib.sha256(canonical.encode()).hexdigest()])
    key = _hmac(_hmac(_hmac(_hmac(f"AWS4{secret_access_key}".encode(), date), region), "s3"), "aws4_request")
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={access_key_id}/{scope}, SignedHeaders={signed}, Signature={signature}"


class Bucket:
    """The parts bucket: what a release needs of it."""

    def __init__(self, credentials: Credentials, session: requests.Session | None = None):
        self.credentials = credentials
        self.session = session or requests.Session()

    @property
    def name(self) -> str:
        return self.credentials.bucket

    def _url(self, key: str) -> str:
        return f"{self.credentials.endpoint.rstrip('/')}/{self.credentials.bucket}/{key}"

    def _request(self, method: str, key: str, body: bytes = b"", headers: dict[str, str] | None = None):
        url = self._url(key)
        now = datetime.datetime.now(datetime.timezone.utc)
        payload_hash = hashlib.sha256(body).hexdigest()
        signed = {
            "host": urllib.parse.urlsplit(url).netloc,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": now.strftime("%Y%m%dT%H%M%SZ"),
            **(headers or {}),
        }
        authorization = sign(method, url, signed, payload_hash, self.credentials.access_key_id,
                             self.credentials.secret_access_key, now)
        return self.session.request(method, url, data=body or None, timeout=60,
                                    headers={**signed, "Authorization": authorization})

    def exists(self, key: str) -> bool:
        response = self._request("HEAD", key)
        if response.status_code == 404:
            return False
        if not response.ok:
            raise PartFilesError(f"The parts bucket answered {response.status_code} for {key}")
        return True

    def put(self, key: str, body: bytes, content_type: str) -> None:
        for attempt in range(3):
            response = self._request("PUT", key, body, {"content-type": content_type})
            if response.ok:
                return
            if response.status_code < 500 and response.status_code != 429:
                break
        raise PartFilesError(f"Couldn't upload {key}: the parts bucket answered {response.status_code} {response.text[:200]}")


def parts_bucket() -> Bucket:
    """The parts bucket, reached with the credentials in the environment."""
    return Bucket(Credentials.from_environment())


def uploaded(bucket: Bucket, prefix: str) -> bool:
    """Whether a release's folder is there whole: its index is uploaded last."""
    return bucket.exists(f"{prefix}/{INDEX_NAME}")


def upload(bucket: Bucket, folder: pathlib.Path, prefix: str, log: Callable[[str], None] = print) -> int:
    """Uploads a catalog `folder` under `prefix`, its index last, so a folder whose index is there is whole. Returns how
    many files it uploaded."""
    files = sorted(path for path in folder.rglob("*") if path.is_file() and path.suffix in _CONTENT_TYPES)
    index = folder / INDEX_NAME
    if index not in files:
        raise PartFilesError(f"No {INDEX_NAME} in {folder.as_posix()}")
    files.remove(index)

    def put(path: pathlib.Path) -> None:
        key = f"{prefix}/{path.relative_to(folder).as_posix()}"
        bucket.put(key, path.read_bytes(), _CONTENT_TYPES[path.suffix])

    done = 0
    with concurrent.futures.ThreadPoolExecutor(_UPLOADS_AT_ONCE) as pool:
        for future in concurrent.futures.as_completed([pool.submit(put, path) for path in files]):
            future.result()
            done += 1
            if done % 1000 == 0:
                log(f"Uploaded {done} of {len(files)}")
    put(index)
    return done + 1
