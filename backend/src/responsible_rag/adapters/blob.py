"""BlobStore adapters: S3 multipart (AWS) and the local disk."""

from __future__ import annotations

import hashlib
import math
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from responsible_rag.adapters.ports import CompletedPart, PresignedPart, UploadHandle
from responsible_rag.config import Settings

_PART_URL_TTL = 3600
LOCAL_PART_URL = "/api/v1/admin/sources/uploads/parts/{upload_id}/{n}"


def part_count(size: int, part_size: int) -> int:
    return max(1, math.ceil(size / part_size))


class S3BlobStore:
    def __init__(self, settings: Settings) -> None:
        import boto3

        self._bucket = settings.blob.bucket
        self._part_size = settings.blob.part_size
        self._s3 = boto3.client("s3", region_name=settings.blob.aws_region)

    def create_upload(self, key: str, content_type: str, size: int) -> UploadHandle:
        resp = self._s3.create_multipart_upload(
            Bucket=self._bucket, Key=key, ContentType=content_type or "application/octet-stream"
        )
        return UploadHandle(upload_id=resp["UploadId"], part_size=self._part_size)

    def presign_parts(self, key: str, upload_id: str, part_numbers: list[int]) -> list[PresignedPart]:
        return [
            PresignedPart(
                number=n,
                url=self._s3.generate_presigned_url(
                    "upload_part",
                    Params={"Bucket": self._bucket, "Key": key, "UploadId": upload_id, "PartNumber": n},
                    ExpiresIn=_PART_URL_TTL,
                ),
            )
            for n in part_numbers
        ]

    def complete_upload(self, key: str, upload_id: str, parts: list[CompletedPart]) -> None:
        self._s3.complete_multipart_upload(
            Bucket=self._bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [{"PartNumber": p.number, "ETag": p.etag} for p in sorted(parts, key=lambda p: p.number)]
            },
        )

    def abort_upload(self, key: str, upload_id: str) -> None:
        self._s3.abort_multipart_upload(Bucket=self._bucket, Key=key, UploadId=upload_id)

    def open(self, key: str) -> BinaryIO:
        return self._s3.get_object(Bucket=self._bucket, Key=key)["Body"]  # type: ignore[return-value]

    def delete(self, key: str) -> None:
        self._s3.delete_object(Bucket=self._bucket, Key=key)


class LocalBlobStore:
    """Files under ``cfg.blob.local_dir``; parts wait in ``tmp/<upload_id>/`` until completed."""

    def __init__(self, settings: Settings) -> None:
        self._root = Path(settings.blob.local_dir)
        self._part_size = settings.blob.part_size

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root.resolve()):
            raise ValueError(f"Invalid blob key: {key!r}")
        return path

    def _part_dir(self, upload_id: str) -> Path:
        if not upload_id.isalnum():
            raise ValueError("Invalid upload id")
        return self._root / "tmp" / upload_id

    def create_upload(self, key: str, content_type: str, size: int) -> UploadHandle:
        upload_id = uuid.uuid4().hex
        self._part_dir(upload_id).mkdir(parents=True, exist_ok=True)
        (self._part_dir(upload_id) / "key").write_text(key)
        return UploadHandle(upload_id=upload_id, part_size=self._part_size)

    def presign_parts(self, key: str, upload_id: str, part_numbers: list[int]) -> list[PresignedPart]:
        return [PresignedPart(n, LOCAL_PART_URL.format(upload_id=upload_id, n=n)) for n in part_numbers]

    def put_part(self, upload_id: str, number: int, data: bytes) -> str:
        """Store one part (called by the local PUT endpoint); returns its ETag."""
        part_dir = self._part_dir(upload_id)
        if not (part_dir / "key").exists():
            raise FileNotFoundError("Unknown upload")
        (part_dir / f"{number:05d}").write_bytes(data)
        return f'"{hashlib.md5(data).hexdigest()}"'  # noqa: S324 - S3-style ETag, not security

    def complete_upload(self, key: str, upload_id: str, parts: list[CompletedPart]) -> None:
        part_dir = self._part_dir(upload_id)
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = part_dir / "assembled"
        with tmp.open("wb") as out:
            for part in sorted(parts, key=lambda p: p.number):
                part_file = part_dir / f"{part.number:05d}"
                if not part_file.exists():
                    raise ValueError(f"Part {part.number} was not uploaded")
                data = part_file.read_bytes()
                if part.etag.strip('"') != hashlib.md5(data).hexdigest():  # noqa: S324
                    raise ValueError(f"ETag mismatch for part {part.number}")
                out.write(data)
        shutil.move(str(tmp), target)
        shutil.rmtree(part_dir, ignore_errors=True)

    def abort_upload(self, key: str, upload_id: str) -> None:
        shutil.rmtree(self._part_dir(upload_id), ignore_errors=True)

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
