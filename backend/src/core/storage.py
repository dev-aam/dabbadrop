import hashlib
import hmac
import io
import time
import urllib.parse
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import boto3
from botocore.client import Config as BotoConfig
from fastapi import HTTPException, status
from PIL import Image, ImageOps

from src.core.config import settings

ALLOWED_MIME_TYPES = {
    "image/jpeg": ("JPEG", ".jpg"),
    "image/png": ("PNG", ".png"),
    "image/webp": ("WEBP", ".webp"),
}
ALLOWED_PRIVATE_MIME_TYPES = {
    "application/pdf": ("PDF", ".pdf"),
    "image/jpeg": ("JPEG", ".jpg"),
    "image/png": ("PNG", ".png"),
}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass
class PresignedUploadPayload:
    upload_url: str
    object_key: str
    public_url: str
    method: str
    headers: dict[str, str]
    storage_backend: str


def _safe_object_key(folder: str, ext: str, *, allow_private: bool = False) -> str:
    clean_folder = folder.strip("/").replace("..", "")
    allowed = ("listings", "kyc", "partners", "certificates") if allow_private else ("listings", "kyc", "partners")
    if clean_folder not in allowed:
        clean_folder = "certificates" if allow_private else "listings"
    return f"{clean_folder}/{uuid.uuid4().hex}{ext}"


def validate_private_magic_bytes(raw_bytes: bytes, content_type: Optional[str] = None) -> tuple[str, str]:
    """Validate size <= 5 MB and magic bytes for PDF, JPEG, or PNG."""
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
    if len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB maximum size limit",
        )

    detected_mime: Optional[str] = None
    detected_ext: Optional[str] = None
    if raw_bytes.startswith(b"%PDF-"):
        detected_mime, detected_ext = "application/pdf", ".pdf"
    elif raw_bytes.startswith(b"\xff\xd8\xff"):
        detected_mime, detected_ext = "image/jpeg", ".jpg"
    elif raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_mime, detected_ext = "image/png", ".png"

    if not detected_mime or not detected_ext:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid file magic bytes. Only PDF, JPEG, and PNG documents are allowed.",
        )

    if content_type and content_type in ALLOWED_PRIVATE_MIME_TYPES and content_type != detected_mime:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File content does not match declared Content-Type ({content_type}).",
        )

    if detected_mime in ("image/jpeg", "image/png"):
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Corrupted image payload in private upload",
            ) from exc

    return detected_mime, detected_ext


def sanitize_and_compress_image(raw_bytes: bytes, max_dimension: int = 1600) -> tuple[bytes, str, str]:
    """
    Validate file size (<= 5 MB) and image MIME/format via Pillow, strip unsafe payloads
    (raw EXIF/comments/trailing bytes) by re-encoding pixel data, and compress cleanly.
    """
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image is empty")
    if len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB maximum size limit",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            img.verify()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid image payload") from exc

    if img_format not in ALLOWED_PIL_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG, PNG, and WebP images are allowed",
        )

    with Image.open(io.BytesIO(raw_bytes)) as img:
        clean = ImageOps.exif_transpose(img)
        clean.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        if img_format == "PNG":
            if clean.mode not in ("RGB", "RGBA"):
                clean = clean.convert("RGBA")
            clean.save(out, format="PNG", optimize=True)
            return out.getvalue(), ".png", "image/png"
        if img_format == "WEBP":
            if clean.mode not in ("RGB", "RGBA"):
                clean = clean.convert("RGB")
            clean.save(out, format="WEBP", quality=84, method=6)
            return out.getvalue(), ".webp", "image/webp"

        if clean.mode != "RGB":
            clean = clean.convert("RGB")
        clean.save(out, format="JPEG", quality=84, optimize=True)
        return out.getvalue(), ".jpg", "image/jpeg"


class MediaStorageService:
    def __init__(self) -> None:
        self._s3 = None

    @property
    def public_bucket(self) -> str:
        return settings.MEDIA_PUBLIC_BUCKET or settings.S3_BUCKET

    @property
    def private_bucket(self) -> str:
        return settings.MEDIA_PRIVATE_BUCKET

    def _get_s3_client(self):
        if self._s3 is None:
            self._s3 = boto3.client(
                "s3",
                endpoint_url=settings.S3_ENDPOINT_URL,
                region_name=settings.S3_REGION,
                aws_access_key_id=settings.S3_ACCESS_KEY_ID,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
                config=BotoConfig(signature_version="s3v4"),
            )
        return self._s3

    def public_url_for(self, object_key: str) -> str:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            if settings.MEDIA_CDN_BASE_URL:
                return f"{settings.MEDIA_CDN_BASE_URL.rstrip('/')}/{clean_key}"
            if settings.S3_ENDPOINT_URL:
                return f"{settings.S3_ENDPOINT_URL.rstrip('/')}/{self.public_bucket}/{clean_key}"
            return f"https://{self.public_bucket}.s3.{settings.S3_REGION}.amazonaws.com/{clean_key}"
        return f"/uploads/{clean_key}"

    def create_presigned_upload(
        self,
        *,
        folder: str,
        content_type: str,
        size_bytes: int,
    ) -> PresignedUploadPayload:
        if content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only image/jpeg, image/png, and image/webp are supported",
            )
        if size_bytes <= 0 or size_bytes > settings.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File size must be between 1 byte and {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
            )

        _, ext = ALLOWED_MIME_TYPES[content_type]
        object_key = _safe_object_key(folder, ext)
        public_url = self.public_url_for(object_key)

        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            upload_url = client.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self.public_bucket,
                    "Key": object_key,
                    "ContentType": content_type,
                },
                ExpiresIn=settings.PRESIGN_EXPIRY_SECONDS,
            )
            return PresignedUploadPayload(
                upload_url=upload_url,
                object_key=object_key,
                public_url=public_url,
                method="PUT",
                headers={"Content-Type": content_type},
                storage_backend="s3",
            )

        return PresignedUploadPayload(
            upload_url=f"/api/media/local-upload/{object_key}",
            object_key=object_key,
            public_url=public_url,
            method="PUT",
            headers={"Content-Type": content_type},
            storage_backend="local",
        )

    def create_presigned_private_upload(
        self,
        *,
        folder: str,
        content_type: str,
        size_bytes: int,
    ) -> PresignedUploadPayload:
        if content_type not in ALLOWED_PRIVATE_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only application/pdf, image/jpeg, and image/png are supported for private documents",
            )
        if size_bytes <= 0 or size_bytes > settings.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File size must be between 1 byte and {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
            )

        _, ext = ALLOWED_PRIVATE_MIME_TYPES[content_type]
        object_key = _safe_object_key(folder, ext, allow_private=True)

        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            upload_url = client.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self.private_bucket,
                    "Key": object_key,
                    "ContentType": content_type,
                },
                ExpiresIn=settings.PRESIGN_EXPIRY_SECONDS,
            )
            return PresignedUploadPayload(
                upload_url=upload_url,
                object_key=object_key,
                public_url="",
                method="PUT",
                headers={"Content-Type": content_type},
                storage_backend="s3",
            )

        return PresignedUploadPayload(
            upload_url=f"/api/media/local-private-upload/{object_key}",
            object_key=object_key,
            public_url="",
            method="PUT",
            headers={"Content-Type": content_type},
            storage_backend="local",
        )

    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            client.put_object(
                Bucket=self.public_bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
            return self.public_url_for(clean_key)

        target_path: Path = (settings.UPLOAD_DIR / clean_key).resolve()
        if not str(target_path).startswith(str(settings.UPLOAD_DIR.resolve())):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid object key")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)
        return self.public_url_for(clean_key)

    def get_bytes(self, object_key: str) -> bytes:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            try:
                obj = client.get_object(Bucket=self.public_bucket, Key=clean_key)
                return obj["Body"].read()
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded media object not found") from exc

        target_path: Path = (settings.UPLOAD_DIR / clean_key).resolve()
        if not str(target_path).startswith(str(settings.UPLOAD_DIR.resolve())) or not target_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded media object not found")
        return target_path.read_bytes()

    def put_private_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            client.put_object(
                Bucket=self.private_bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
            return clean_key

        target_path: Path = (settings.PRIVATE_UPLOAD_DIR / clean_key).resolve()
        if not str(target_path).startswith(str(settings.PRIVATE_UPLOAD_DIR.resolve())):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid private object key")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)
        return clean_key

    def get_private_bytes(self, object_key: str) -> bytes:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            try:
                obj = client.get_object(Bucket=self.private_bucket, Key=clean_key)
                return obj["Body"].read()
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Private document not found") from exc

        target_path: Path = (settings.PRIVATE_UPLOAD_DIR / clean_key).resolve()
        if not str(target_path).startswith(str(settings.PRIVATE_UPLOAD_DIR.resolve())) or not target_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Private document not found")
        return target_path.read_bytes()

    def create_private_read_url(self, object_key: str, expires_in: int = 300) -> str:
        clean_key = object_key.lstrip("/")
        if settings.STORAGE_BACKEND == "s3":
            client = self._get_s3_client()
            return client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": self.private_bucket, "Key": clean_key},
                ExpiresIn=expires_in,
            )

        exp = int(time.time()) + expires_in
        sig = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"),
            f"{clean_key}:{exp}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        params = urllib.parse.urlencode({"key": clean_key, "exp": exp, "sig": sig})
        return f"/api/media/private-download?{params}"

    def verify_private_read_signature(self, object_key: str, exp: int, sig: str) -> None:
        if exp < int(time.time()):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Signed document link expired")
        expected = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"),
            f"{object_key.lstrip('/')}:{exp}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid document signature")

    def store_sanitized_image(self, folder: str, raw_bytes: bytes) -> tuple[str, str]:
        clean_bytes, ext, content_type = sanitize_and_compress_image(raw_bytes)
        object_key = _safe_object_key(folder, ext)
        url = self.put_bytes(object_key, clean_bytes, content_type)
        return object_key, url

    def store_private_image(self, folder: str, raw_bytes: bytes) -> str:
        clean_bytes, ext, content_type = sanitize_and_compress_image(raw_bytes)
        object_key = _safe_object_key(folder, ext, allow_private=True)
        return self.put_private_bytes(object_key, clean_bytes, content_type)


media_storage = MediaStorageService()
