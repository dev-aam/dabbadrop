from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field

from src.auth.models import User
from src.auth.service import get_current_user
from src.core.ratelimit import limiter
from src.core.storage import (
    media_storage,
    sanitize_and_compress_image,
    validate_private_magic_bytes,
)

router = APIRouter(prefix="/api/media", tags=["media"])


class PresignRequest(BaseModel):
    folder: Literal["listings", "kyc", "partners"] = "listings"
    content_type: str = Field(default="image/jpeg")
    size_bytes: int = Field(ge=1)


class PrivatePresignRequest(BaseModel):
    folder: Literal["partners", "certificates", "kyc"] = "certificates"
    content_type: str = Field(default="application/pdf")
    size_bytes: int = Field(ge=1)


class PresignResponse(BaseModel):
    upload_url: str
    object_key: str
    public_url: str
    method: str
    headers: dict[str, str]
    storage_backend: str


@router.post("/presign", response_model=PresignResponse)
@limiter.limit("20/minute")
async def create_presigned_upload(
    request: Request,
    payload: PresignRequest,
    _user: User = Depends(get_current_user),
):
    presigned = media_storage.create_presigned_upload(
        folder=payload.folder,
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
    )
    return PresignResponse(**presigned.__dict__)


@router.put("/local-upload/{object_key:path}", status_code=status.HTTP_200_OK)
@limiter.limit("20/minute")
async def local_presigned_put(
    object_key: str,
    request: Request,
    _user: User = Depends(get_current_user),
):
    raw_bytes = await request.body()
    # Keep raw uploaded bytes for EXIF parsing on finalize, while validating image size/format
    sanitize_and_compress_image(raw_bytes)
    content_type = request.headers.get("content-type", "image/jpeg")
    public_url = media_storage.put_bytes(object_key, raw_bytes, content_type)
    return {"object_key": object_key, "public_url": public_url}


@router.post("/presign-private", response_model=PresignResponse)
@limiter.limit("20/minute")
async def create_presigned_private_upload(
    request: Request,
    payload: PrivatePresignRequest,
    _user: User = Depends(get_current_user),
):
    presigned = media_storage.create_presigned_private_upload(
        folder=payload.folder,
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
    )
    return PresignResponse(**presigned.__dict__)


@router.put("/local-private-upload/{object_key:path}", status_code=status.HTTP_200_OK)
@limiter.limit("20/minute")
async def local_private_presigned_put(
    object_key: str,
    request: Request,
    _user: User = Depends(get_current_user),
):
    raw_bytes = await request.body()
    declared_ct = request.headers.get("content-type")
    detected_mime, _ = validate_private_magic_bytes(raw_bytes, declared_ct)
    stored_key = media_storage.put_private_bytes(object_key, raw_bytes, detected_mime)
    return {"object_key": stored_key, "content_type": detected_mime}


@router.get("/private-download")
async def download_private_document(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
):
    media_storage.verify_private_read_signature(key, exp, sig)
    data = media_storage.get_private_bytes(key)
    mime, _ = validate_private_magic_bytes(data)
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "no-store"},
    )
