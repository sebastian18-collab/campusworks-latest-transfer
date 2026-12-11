"""Store decoded photographs privately. Resolve a storage reference after ticket authorization."""

import os
from pathlib import Path
from urllib.parse import urlsplit
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from fastapi.responses import FileResponse, StreamingResponse


def store(path: Path) -> str:
    bucket = os.getenv("S3_IMAGE_BUCKET")
    if not bucket:
        return str(path)
    key = "complaints/" + path.name
    try:
        boto3.client("s3").upload_file(
            str(path),
            bucket,
            key,
            ExtraArgs={"ContentType": "image/jpeg", "ServerSideEncryption": "AES256"},
        )
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, "Photo storage is unavailable.") from exc
    path.unlink()
    return f"s3://{bucket}/{key}"


def remove(reference: str):
    if reference.startswith("s3://"):
        ref = urlsplit(reference)
        boto3.client("s3").delete_object(Bucket=ref.netloc, Key=ref.path.lstrip("/"))
    else:
        Path(reference).unlink(missing_ok=True)


def response(reference: str | None):
    if not reference:
        raise HTTPException(404, "Image not found.")
    options = {
        "media_type": "image/jpeg",
        "headers": {"Cache-Control": "private, no-store"},
    }
    if reference.startswith("s3://"):
        ref = urlsplit(reference)
        try:
            obj = boto3.client("s3").get_object(
                Bucket=ref.netloc, Key=ref.path.lstrip("/")
            )
        except ClientError as exc:
            raise HTTPException(503, "Photo storage is unavailable.") from exc

        def body():
            stream = obj["Body"]
            try:
                yield from stream.iter_chunks(chunk_size=65536)
            finally:
                stream.close()

        return StreamingResponse(body(), **options)
    if not Path(reference).is_file():
        raise HTTPException(404, "Image not found.")
    return FileResponse(reference, **options)


def save_upload(file):
    from .db import DATA
    from uuid import uuid4
    from PIL import Image, UnidentifiedImageError

    if not file or file.size is None or file.size > 5 * 1024 * 1024:
        raise HTTPException(413, "Choose an image up to 5 MB.")
    directory = DATA / "images"
    directory.mkdir(exist_ok=True)
    path = directory / (uuid4().hex + ".jpg")
    try:
        with Image.open(file.file, formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 12_000_000:
                raise HTTPException(422, "Image exceeds twelve megapixels.")
            im.convert("RGB").save(path, "JPEG", quality=88)
        return store(path)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        path.unlink(missing_ok=True)
        raise HTTPException(422, "Choose a valid JPEG, PNG or WebP image.")
    except Exception:
        path.unlink(missing_ok=True)
        raise
