import base64
import hashlib
import hmac
import io
import json
import time
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

import httpx
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import HTTPException, status

from src.core.config import settings
from src.core.security import sha256_hex


@dataclass
class ParsedOfflineKyc:
    reference_id: str
    holder_name: str
    signature_verified: bool
    kyc_reference_hash: str


def _extract_xml_bytes(raw_bytes: bytes, share_phrase: str) -> bytes:
    """Extract XML bytes from a password-protected UIDAI ZIP or raw XML payload."""
    if raw_bytes[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                xml_names = [name for name in zf.namelist() if name.lower().endswith(".xml")]
                if not xml_names:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No XML found inside ZIP")
                pwd = share_phrase.encode("utf-8") if share_phrase else None
                return zf.read(xml_names[0], pwd=pwd)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Share Phrase for UIDAI Offline e-KYC ZIP",
            ) from exc
    return raw_bytes


def _verify_xml_signature(root: ET.Element) -> bool:
    """
    Verify embedded RSA-SHA256 XML signature using cryptography.
    Supports standard enveloped <Signature> containing <SignedInfo>, <DigestValue>,
    <SignatureValue>, and <X509Certificate>.
    """
    sig_el = None
    for el in root.iter():
        if el.tag.endswith("Signature"):
            sig_el = el
            break
    if sig_el is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="UIDAI Offline e-KYC XML missing digital signature",
        )

    def _find_text(parent: ET.Element, local_name: str) -> Optional[str]:
        for node in parent.iter():
            if node.tag.endswith(local_name) and node.text:
                return node.text.strip()
        return None

    sig_val_b64 = _find_text(sig_el, "SignatureValue")
    cert_b64 = _find_text(sig_el, "X509Certificate")
    digest_b64 = _find_text(sig_el, "DigestValue")

    if not sig_val_b64 or not cert_b64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed XML signature block in UIDAI Offline e-KYC",
        )

    # Check document digest if DigestValue is present
    if digest_b64:
        uid_data = None
        for el in root.iter():
            if el.tag.endswith("UidData"):
                uid_data = el
                break
        target_el = uid_data if uid_data is not None else root
        canonical_payload = ET.tostring(target_el, encoding="utf-8")
        computed_digest = base64.b64encode(hashlib.sha256(canonical_payload).digest()).decode("ascii")
        if computed_digest != digest_b64:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="UIDAI Offline e-KYC XML digest mismatch (document altered)",
            )

    signed_info = None
    for el in sig_el.iter():
        if el.tag.endswith("SignedInfo"):
            signed_info = el
            break
    if signed_info is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing SignedInfo in XML signature")

    try:
        cert_der = base64.b64decode(cert_b64)
        cert = x509.load_der_x509_certificate(cert_der)
        public_key = cert.public_key()
        signature_bytes = base64.b64decode(sig_val_b64)
        signed_bytes = ET.tostring(signed_info, encoding="utf-8")
        public_key.verify(
            signature_bytes,
            signed_bytes,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except (InvalidSignature, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="UIDAI Offline e-KYC XML digital signature verification failed",
        ) from exc


def parse_and_verify_offline_kyc(raw_bytes: bytes, share_phrase: str) -> ParsedOfflineKyc:
    """
    Decrypt UIDAI ZIP/XML in memory, verify signature, extract Name + Reference ID,
    hash reference ID, and discard raw XML immediately.
    """
    xml_bytes = _extract_xml_bytes(raw_bytes, share_phrase)
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Offline e-KYC XML") from exc

    signature_verified = _verify_xml_signature(root)

    reference_id = root.attrib.get("referenceId") or ""
    holder_name = ""
    for el in root.iter():
        if el.tag.endswith("Poi"):
            holder_name = el.attrib.get("name", holder_name)
        if not reference_id and el.attrib.get("referenceId"):
            reference_id = el.attrib["referenceId"]

    if not reference_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing referenceId in e-KYC XML")

    # Immediately discard raw XML bytes; retain only one-way SHA-256 hash
    ref_hash = sha256_hex(f"{reference_id}:{share_phrase}")
    del xml_bytes
    del raw_bytes

    return ParsedOfflineKyc(
        reference_id="[Aadhaar Redacted]",
        holder_name=holder_name or "Verified Citizen",
        signature_verified=signature_verified,
        kyc_reference_hash=ref_hash,
    )


def create_digilocker_state(user_id: int, ttl_seconds: int = 600) -> str:
    payload = json.dumps({"uid": user_id, "exp": int(time.time()) + ttl_seconds}, separators=(",", ":"))
    b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    sig = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_digilocker_state(state: str) -> int:
    try:
        b64, sig = state.split(".", 1)
        expected = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"),
            b64.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise ValueError("Invalid signature")
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(data["exp"]) < int(time.time()):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DigiLocker state expired")
        return int(data["uid"])
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid DigiLocker state") from exc


def build_digilocker_start_url(user_id: int) -> tuple[str, str, str]:
    state = create_digilocker_state(user_id)
    if settings.DIGILOCKER_CLIENT_ID and settings.DIGILOCKER_CLIENT_SECRET:
        params = urllib.parse.urlencode(
            {
                "response_type": "code",
                "client_id": settings.DIGILOCKER_CLIENT_ID,
                "redirect_uri": settings.DIGILOCKER_REDIRECT_URI,
                "state": state,
            }
        )
        return f"https://digilocker.meripehchaan.gov.in/public/oauth2/1/authorize?{params}", state, "live"

    if settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DigiLocker credentials are not configured",
        )
    params = urllib.parse.urlencode({"code": f"dl_mock_code_{user_id}", "state": state})
    return f"/api/kyc/digilocker/callback?{params}", state, "mock"


async def exchange_digilocker_code(code: str, state: str) -> tuple[int, str, str]:
    """
    Verify DigiLocker OAuth callback, exchange code for verified reference ID,
    hash reference ID (zero raw ID retention), and discard raw response immediately.
    """
    user_id = verify_digilocker_state(state)
    if not code or len(code.strip()) < 4:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid DigiLocker authorization code")

    if settings.DIGILOCKER_CLIENT_ID and settings.DIGILOCKER_CLIENT_SECRET:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_resp = await client.post(
                "https://digilocker.meripehchaan.gov.in/public/oauth2/1/token",
                data={
                    "code": code,
                    "grant_type": "authorization_code",
                    "client_id": settings.DIGILOCKER_CLIENT_ID,
                    "client_secret": settings.DIGILOCKER_CLIENT_SECRET,
                    "redirect_uri": settings.DIGILOCKER_REDIRECT_URI,
                },
            )
            if token_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DigiLocker token exchange failed")
            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            user_resp = await client.get(
                "https://digilocker.meripehchaan.gov.in/public/oauth2/1/user",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if user_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DigiLocker profile fetch failed")
            raw_profile = user_resp.json()
            raw_ref = str(raw_profile.get("digilockerid") or raw_profile.get("eaadhaar_ref") or code)
            holder_name = str(raw_profile.get("name") or "DigiLocker Verified Citizen")
            ref_hash = sha256_hex(f"digilocker:{raw_ref}")
            del raw_profile
            del raw_ref
            return user_id, ref_hash, holder_name

    # Development sandbox mock — hashes reference ID and discards raw string
    raw_ref = f"DL-MOCK-99887766-{user_id}-{code}"
    ref_hash = sha256_hex(f"digilocker:{raw_ref}")
    del raw_ref
    return user_id, ref_hash, "DigiLocker Verified Citizen"
