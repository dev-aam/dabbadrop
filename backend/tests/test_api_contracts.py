import asyncio
import base64
import hashlib
import io
import os
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from httpx import ASGITransport, AsyncClient
from PIL import Image, TiffImagePlugin
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.auth.models import User
from src.auth.otp import otp_store
from src.core import database
from src.core.config import settings
from src.core.database import Base, get_db
from src.core.ratelimit import limiter
from src.core.security import hash_secret, utc_now
from src.kyc.models import KycVerification
from src.listings.models import FoodListing
from src.main import app
from src.moderation.models import AuditLog
from src.notifications.service import notify_nearby_ngos
from src.partners.models import PartnerOrganization
from src.partners.verification import compute_gstin_check_digit, verification_client
from src.seed import seed_database


@pytest_asyncio.fixture()
async def test_client(tmp_path):
    from src.core.redis_client import close_redis, get_redis

    env_test_url = os.getenv("TEST_DATABASE_URL")
    if env_test_url:
        test_url = env_test_url
        test_engine = create_async_engine(test_url)
    else:
        db_file = tmp_path / "test_dabbadrop.db"
        test_url = f"sqlite+aiosqlite:///{db_file}"
        test_engine = create_async_engine(test_url, connect_args={"check_same_thread": False, "timeout": 15})
    test_session_maker = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async with test_engine.begin() as conn:
        if env_test_url:
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with test_session_maker() as db:
        await seed_database(db)

    async def override_get_db():
        async with test_session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    original_session_local = database.AsyncSessionLocal
    database.AsyncSessionLocal = test_session_maker
    original_upload_dir = settings.UPLOAD_DIR
    original_private_dir = settings.PRIVATE_UPLOAD_DIR
    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.PRIVATE_UPLOAD_DIR = tmp_path / "private_uploads"
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    settings.PRIVATE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    otp_store.clear_all()
    verification_client.clear_cache()
    limiter.reset()
    redis = await get_redis()
    if redis is not None:
        await redis.flushdb()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, test_session_maker

    await asyncio.sleep(0.05)
    app.dependency_overrides.clear()
    database.AsyncSessionLocal = original_session_local
    settings.UPLOAD_DIR = original_upload_dir
    settings.PRIVATE_UPLOAD_DIR = original_private_dir
    otp_store.clear_all()
    verification_client.clear_cache()
    limiter.reset()
    redis = await get_redis()
    if redis is not None:
        await redis.flushdb()
    await close_redis()
    await test_engine.dispose()


def _make_jpeg_with_exif(*, dt: datetime, lat: float | None = None, lng: float | None = None) -> bytes:
    img = Image.new("RGB", (64, 64), color=(229, 154, 26))
    exif = Image.Exif()
    exif[36867] = dt.strftime("%Y:%m:%d %H:%M:%S")
    if lat is not None and lng is not None:
        def _to_dms(val: float):
            v = abs(val)
            d = int(v)
            m = int((v - d) * 60)
            s = round(((v - d) * 60 - m) * 60 * 100)
            return (
                TiffImagePlugin.IFDRational(d, 1),
                TiffImagePlugin.IFDRational(m, 1),
                TiffImagePlugin.IFDRational(s, 100),
            )

        exif[34853] = {
            1: "N" if lat >= 0 else "S",
            2: _to_dms(lat),
            3: "E" if lng >= 0 else "W",
            4: _to_dms(lng),
        }
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_signed_ekyc_xml(reference_id: str, holder_name: str, tamper: bool = False) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "UIDAI Offline Test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
        .sign(private_key, hashes.SHA256())
    )
    cert_b64 = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode("ascii")

    root = ET.Element("OfflinePaperlessKyc", {"referenceId": reference_id})
    uid_data = ET.SubElement(root, "UidData")
    ET.SubElement(uid_data, "Poi", {"name": holder_name})

    digest_b64 = base64.b64encode(hashlib.sha256(ET.tostring(uid_data, encoding="utf-8")).digest()).decode("ascii")
    sig_el = ET.SubElement(root, "Signature")
    signed_info = ET.SubElement(sig_el, "SignedInfo")
    ref_el = ET.SubElement(signed_info, "Reference")
    ET.SubElement(ref_el, "DigestValue").text = digest_b64

    signature_bytes = private_key.sign(
        ET.tostring(signed_info, encoding="utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    ET.SubElement(sig_el, "SignatureValue").text = base64.b64encode(signature_bytes).decode("ascii")
    key_info = ET.SubElement(sig_el, "KeyInfo")
    x509_data = ET.SubElement(key_info, "X509Data")
    ET.SubElement(x509_data, "X509Certificate").text = cert_b64

    if tamper:
        uid_data.find("Poi").set("name", "Tampered Name")

    return ET.tostring(root, encoding="utf-8")


async def _login_demo(client: AsyncClient, role: str, city: str = "dehradun") -> str:
    res = await client.post("/api/auth/demo-session", json={"role": role, "city": city})
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_geofence_rejects_out_of_city_and_spoofed_gps(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    headers = {"Authorization": f"Bearer {donor_token}"}

    # 1. Delhi pincode 110001 rejected with 403 on partner onboarding
    res = await client.post(
        "/api/partners/onboard",
        headers=headers,
        json={
            "partner_type": "ngo",
            "name": "Delhi Care",
            "city": "dehradun",
            "pincode": "110001",
            "darpan_id": "DL/2023/001122",
            "trust_reg_no": "AAATD1234E",
            "ekyc_completed": True,
        },
    )
    assert res.status_code == 403
    assert "Dehradun, Chandigarh & Bangalore" in res.json()["detail"]

    # 2. Spoofed GPS (Delhi coordinates) with valid Dehradun pincode rejected with 403
    res = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Rajma Chawal",
            "servings": "10",
            "dietary_type": "veg",
            "pincode": "248001",
            "city": "dehradun",
            "lat": "28.6139",
            "lng": "77.2090",
            "hygiene_pledged": "true",
            "sample_photo": "true",
        },
    )
    assert res.status_code == 403
    assert "outside Dehradun serviceable bounds" in res.json()["detail"]


@pytest.mark.asyncio
async def test_unverified_donor_cap_and_kyc_xml_signature(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    headers = {"Authorization": f"Bearer {donor_token}"}

    # Unverified donor Aarav cannot post >15 servings
    res_over = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Party Pulao",
            "servings": "25",
            "dietary_type": "veg",
            "pincode": "248001",
            "hygiene_pledged": "true",
            "sample_photo": "true",
        },
    )
    assert res_over.status_code == 403

    # Tampered UIDAI Offline XML fails verification
    tampered_xml = _make_signed_ekyc_xml("481920261201", "Aarav Rawat", tamper=True)
    selfie_bytes = _make_jpeg_with_exif(dt=utc_now())
    res_bad_kyc = await client.post(
        "/api/kyc/submit",
        headers=headers,
        data={"share_phrase": "9988"},
        files={
            "offline_xml": ("ekyc.xml", tampered_xml, "application/xml"),
            "selfie": ("selfie.jpg", selfie_bytes, "image/jpeg"),
        },
    )
    assert res_bad_kyc.status_code == 400

    # Valid signed UIDAI Offline XML succeeds & redacts raw reference ID
    valid_xml = _make_signed_ekyc_xml("481920261201", "Aarav Rawat", tamper=False)
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("offline_ekyc.xml", valid_xml)
    res_good_kyc = await client.post(
        "/api/kyc/submit",
        headers=headers,
        data={"share_phrase": "9988"},
        files={
            "offline_xml": ("ekyc.zip", zip_buf.getvalue(), "application/zip"),
            "selfie": ("selfie.jpg", selfie_bytes, "image/jpeg"),
        },
    )
    assert res_good_kyc.status_code == 200
    body = res_good_kyc.json()
    assert body["kyc_status"] == "verified"
    assert body["signature_verified"] is True
    assert body["redacted_label"] == "[Aadhaar Redacted]"
    assert "481920261201" not in body["kyc_reference_hash"]

    # Verified donor can now post >15 servings with fresh EXIF GPS photo
    fresh_gps_photo = _make_jpeg_with_exif(dt=utc_now(), lat=30.3166, lng=78.0323)
    res_ok = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Poha & Khichdi",
            "servings": "40",
            "dietary_type": "veg",
            "pincode": "248001",
            "city": "dehradun",
            "lat": "30.3165",
            "lng": "78.0322",
            "hygiene_pledged": "true",
        },
        files={"photo": ("food.jpg", fresh_gps_photo, "image/jpeg")},
    )
    assert res_ok.status_code == 201
    assert res_ok.json()["exif_gps_verified"] is True

    # Stale EXIF photo (>2 hours old) is rejected
    stale_photo = _make_jpeg_with_exif(dt=utc_now() - timedelta(hours=4), lat=30.3165, lng=78.0322)
    res_stale = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Stale Check",
            "servings": "10",
            "dietary_type": "veg",
            "pincode": "248001",
            "hygiene_pledged": "true",
        },
        files={"photo": ("stale.jpg", stale_photo, "image/jpeg")},
    )
    assert res_stale.status_code == 400


@pytest.mark.asyncio
async def test_atomic_double_claim_race_and_pin_handover(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    ngo1_token = await _login_demo(client, "ngo", "dehradun")
    ngo2_token = await _login_demo(client, "ngo", "chandigarh")

    create_res = await client.post(
        "/api/listings",
        headers={"Authorization": f"Bearer {donor_token}"},
        data={
            "food_name": "Aloo Paratha Boxes",
            "servings": "12",
            "dietary_type": "veg",
            "pincode": "248001",
            "hygiene_pledged": "true",
            "sample_photo": "true",
        },
    )
    assert create_res.status_code == 201
    listing_id = create_res.json()["id"]

    # Fire two concurrent claims simultaneously
    r1, r2 = await asyncio.gather(
        client.post(f"/api/listings/{listing_id}/claim", headers={"Authorization": f"Bearer {ngo1_token}"}),
        client.post(f"/api/listings/{listing_id}/claim", headers={"Authorization": f"Bearer {ngo2_token}"}),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [200, 409]

    winner = r1 if r1.status_code == 200 else r2
    pin = winner.json()["pickup_pin"]
    assert len(pin) == 4 and pin.isdigit()

    # Wrong PIN fails
    bad_pin = "0000" if pin != "0000" else "9999"
    res_bad = await client.post(
        f"/api/listings/{listing_id}/verify-pin",
        headers={"Authorization": f"Bearer {donor_token}"},
        json={"pin": bad_pin},
    )
    assert res_bad.status_code == 400

    # Correct PIN completes handover
    res_good = await client.post(
        f"/api/listings/{listing_id}/verify-pin",
        headers={"Authorization": f"Bearer {donor_token}"},
        json={"pin": pin},
    )
    assert res_good.status_code == 200
    assert res_good.json()["status"] == "completed"
    assert res_good.json()["unlock_rating"] is True


@pytest.mark.asyncio
async def test_auto_expiry_and_three_strike_suspension(test_client):
    client, session_maker = test_client

    # Insert an already-past-expiry available listing directly
    async with session_maker() as db:
        donor = await db.get(User, 1)
        expired_item = FoodListing(
            batch_code="DD-EXP1",
            donor_id=donor.id,
            city="dehradun",
            pincode="248001",
            locality="Rajpur Rd",
            lat=30.35,
            lng=78.06,
            food_name="Expired Batch",
            servings=10,
            dietary_type="veg",
            photo_url="/sample/exp.jpg",
            exif_gps_verified=True,
            exif_summary="Sample",
            hygiene_pledged=True,
            expires_at=utc_now() - timedelta(minutes=5),
            status="available",
        )
        db.add(expired_item)
        await db.commit()
        exp_id = expired_item.id

    # Read-time guard transitions it to expired and hides it by default
    list_res = await client.get("/api/listings?city=dehradun")
    assert list_res.status_code == 200
    assert all(item["id"] != exp_id for item in list_res.json())

    # Attempting to claim expired batch returns 409
    ngo_token = await _login_demo(client, "ngo", "dehradun")
    claim_exp = await client.post(f"/api/listings/{exp_id}/claim", headers={"Authorization": f"Bearer {ngo_token}"})
    assert claim_exp.status_code == 409

    # 3-strike suspension revokes donor JWT immediately
    donor_token = await _login_demo(client, "donor")
    admin_token = await _login_demo(client, "admin")
    for i in range(3):
        rep = await client.post(
            "/api/moderation/rate-or-report",
            headers={"Authorization": f"Bearer {ngo_token}"},
            json={"target_user_id": 1, "is_abuse_report": True, "reason": "No-show", "description": f"Strike {i+1}"},
        )
        assert rep.status_code == 201
        rep_id = rep.json()["id"]
        patch = await client.patch(
            f"/api/admin/moderation/{rep_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"entity_type": "report", "action": "strike_issued"},
        )
        assert patch.status_code == 200
        if i == 2:
            assert patch.json()["target_strike_count"] == 3
            assert patch.json()["target_is_suspended"] is True

    # Old donor JWT is now rejected with 403
    me_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {donor_token}"})
    assert me_res.status_code == 403


@pytest.mark.asyncio
async def test_thali_donation_and_city_analytics(test_client):
    client, _ = test_client
    ngos_res = await client.get("/api/partners/ngos?city=dehradun")
    assert ngos_res.status_code == 200
    ngo_id = ngos_res.json()[0]["id"]

    donate_res = await client.post(
        "/api/donations/thali",
        json={"donor_name": "Aarav Rawat", "ngo_id": ngo_id, "city": "dehradun", "amount_inr": 500},
    )
    assert donate_res.status_code == 201
    assert donate_res.json()["thali_count"] == 10
    assert donate_res.json()["thalis_total"] == 152

    analytics = await client.get("/api/analytics/cities")
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["cities"]["dehradun"]["meals_today"] == 148
    assert data["cities"]["chandigarh"]["meals_today"] == 194
    assert data["cities"]["bangalore"]["meals_today"] == 312
    assert data["thalis_total"] == 152


@pytest.mark.asyncio
async def test_partner_onboarding_approval_and_direct_drop_flow(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    ngo_token = await _login_demo(client, "ngo", "dehradun")
    admin_token = await _login_demo(client, "admin")

    # 1. Verify FSSAI endpoint
    fssai_ok = await client.post("/api/partners/verify-fssai", json={"fssai_license": "12623005000412"})
    assert fssai_ok.status_code == 200
    assert fssai_ok.json()["valid"] is True

    # 2. Onboard new NGO in Dehradun -> appears in admin queue -> approve -> appears in /api/partners/ngos
    ob_res = await client.post(
        "/api/partners/onboard",
        headers={"Authorization": f"Bearer {donor_token}"},
        json={
            "partner_type": "ngo",
            "name": "Shivalik Seva Shelter",
            "city": "dehradun",
            "pincode": "248001",
            "darpan_id": "UK/2026/0998811",
            "trust_reg_no": "AAATS9988E",
            "ekyc_completed": True,
        },
    )
    assert ob_res.status_code == 201
    partner_id = ob_res.json()["id"]

    queue_res = await client.get("/api/admin/moderation", headers={"Authorization": f"Bearer {admin_token}"})
    assert queue_res.status_code == 200
    assert any(p["id"] == partner_id for p in queue_res.json()["pending_partners"])

    approve_res = await client.patch(
        f"/api/admin/moderation/{partner_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"entity_type": "partner", "action": "approve"},
    )
    assert approve_res.status_code == 200

    ngos_res = await client.get("/api/partners/ngos?city=dehradun")
    assert ngos_res.status_code == 200
    assert any(n["name"] == "Shivalik Seva Shelter" for n in ngos_res.json())

    # 3. Direct drop from Send Food drawer (auto_assign_pin=true) -> verify PIN -> rate donor
    drop_res = await client.post(
        "/api/listings",
        headers={"Authorization": f"Bearer {donor_token}"},
        data={
            "food_name": "Dal Tadka & 25 Rotis",
            "servings": "15",
            "dietary_type": "veg",
            "pincode": "248001",
            "city": "dehradun",
            "target_ngo_id": str(partner_id),
            "hygiene_pledged": "true",
            "sample_photo": "true",
            "auto_assign_pin": "true",
        },
    )
    assert drop_res.status_code == 201
    drop_body = drop_res.json()
    assert drop_body["status"] == "claimed"
    assert len(drop_body["pickup_pin"]) == 4

    verify_res = await client.post(
        f"/api/listings/{drop_body['id']}/verify-pin",
        headers={"Authorization": f"Bearer {donor_token}"},
        json={"pin": drop_body["pickup_pin"]},
    )
    assert verify_res.status_code == 200
    claim_id = verify_res.json()["claim_id"]

    rate_res = await client.post(
        "/api/moderation/rate-or-report",
        headers={"Authorization": f"Bearer {ngo_token}"},
        json={
            "claim_id": claim_id,
            "listing_id": drop_body["id"],
            "target_user_id": drop_body["donor_id"],
            "stars": 5,
            "is_abuse_report": False,
            "description": "Packed cleanly and hot.",
        },
    )
    assert rate_res.status_code == 201
    assert rate_res.json()["new_trust_rating"] == 5.0


@pytest.mark.asyncio
async def test_phase1_production_demo_gate_security_headers_and_rate_limit(test_client):
    client, _ = test_client
    from src.core.ratelimit import limiter

    # 1. Security headers present on responses
    health_res = await client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"

    # 2. Demo session endpoint gated strictly behind APP_ENV == "development"
    orig_env = settings.APP_ENV
    try:
        settings.APP_ENV = "production"
        blocked = await client.post("/api/auth/demo-session", json={"role": "donor", "city": "dehradun"})
        assert blocked.status_code == 403

        # Real login still works in production
        login_res = await client.post(
            "/api/auth/login",
            json={"email": "aarav@dabbadrop.in", "password": "DabbaDrop@2026"},
        )
        assert login_res.status_code == 200
        assert login_res.json()["user"]["email"] == "aarav@dabbadrop.in"
    finally:
        settings.APP_ENV = orig_env

    # 3. Rate limit returns 429 after exceeding 10/minute on /api/auth/login
    limiter.reset()
    try:
        statuses = []
        for _ in range(12):
            r = await client.post(
                "/api/auth/login",
                json={"email": "aarav@dabbadrop.in", "password": "wrong-password"},
            )
            statuses.append(r.status_code)
        assert 429 in statuses
    finally:
        limiter.reset()


@pytest.mark.asyncio
async def test_phase1_presigned_media_pillow_sanitization_and_r2_mode(test_client, monkeypatch):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    headers = {"Authorization": f"Bearer {donor_token}"}

    # Reject unsupported MIME type and oversized (>5MB) upload
    bad_mime = await client.post(
        "/api/media/presign",
        headers=headers,
        json={"folder": "listings", "content_type": "application/pdf", "size_bytes": 1024},
    )
    assert bad_mime.status_code == 415

    too_big = await client.post(
        "/api/media/presign",
        headers=headers,
        json={"folder": "listings", "content_type": "image/jpeg", "size_bytes": 6 * 1024 * 1024},
    )
    assert too_big.status_code == 413

    # Local presigned upload -> EXIF extraction -> Pillow payload strip -> finalize listing
    presign_res = await client.post(
        "/api/media/presign",
        headers=headers,
        json={"folder": "listings", "content_type": "image/jpeg", "size_bytes": 4096},
    )
    assert presign_res.status_code == 200
    presign = presign_res.json()
    assert presign["storage_backend"] == "local"

    jpeg_with_gps = _make_jpeg_with_exif(dt=utc_now(), lat=30.3166, lng=78.0323) + b"<!--trailing-payload-->"
    put_res = await client.put(
        presign["upload_url"],
        headers={**headers, "Content-Type": "image/jpeg"},
        content=jpeg_with_gps,
    )
    assert put_res.status_code == 200

    listing_res = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Presigned Kadhi Chawal",
            "servings": "12",
            "dietary_type": "veg",
            "pincode": "248001",
            "city": "dehradun",
            "lat": "30.3165",
            "lng": "78.0322",
            "hygiene_pledged": "true",
            "photo_object_key": presign["object_key"],
        },
    )
    assert listing_res.status_code == 201
    created = listing_res.json()
    assert created["exif_gps_verified"] is True
    assert created["photo_url"].startswith("/uploads/listings/")

    # Stored image was re-encoded by Pillow, stripping trailing polyglot bytes
    stored_rel = created["photo_url"].removeprefix("/uploads/")
    stored_bytes = (settings.UPLOAD_DIR / stored_rel).read_bytes()
    assert b"trailing-payload" not in stored_bytes

    # S3 / Cloudflare R2 presign mode generates signed URL & CDN public URL
    from src.core.storage import media_storage

    class FakeS3:
        def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
            return f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}?sig=test"

    orig_backend = settings.STORAGE_BACKEND
    orig_cdn = settings.MEDIA_CDN_BASE_URL
    orig_s3 = media_storage._s3
    try:
        settings.STORAGE_BACKEND = "s3"
        settings.MEDIA_CDN_BASE_URL = "https://cdn.dabbadrop.in"
        media_storage._s3 = FakeS3()

        s3_presign = await client.post(
            "/api/media/presign",
            headers=headers,
            json={"folder": "listings", "content_type": "image/webp", "size_bytes": 2048},
        )
        assert s3_presign.status_code == 200
        s3_body = s3_presign.json()
        assert s3_body["storage_backend"] == "s3"
        assert s3_body["upload_url"].startswith("https://r2.example.invalid/")
        assert s3_body["public_url"].startswith("https://cdn.dabbadrop.in/listings/")
    finally:
        settings.STORAGE_BACKEND = orig_backend
        settings.MEDIA_CDN_BASE_URL = orig_cdn
        media_storage._s3 = orig_s3


@pytest.mark.asyncio
async def test_phase2_otp_verification_expiry_and_lockout(test_client):
    client, _ = test_client
    email = "newdonor@dabbadrop.in"

    reg = await client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password@123",
            "full_name": "New Donor",
            "city": "dehradun",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["is_verified"] is False

    # Request OTP
    req = await client.post("/api/auth/otp/request", json={"purpose": "register", "identifier": email})
    assert req.status_code == 200
    otp_code = req.json()["dev_otp"]
    assert otp_code and len(otp_code) == 6

    # Verify expiry enforcement (works on both in-memory TTL store and Redis)
    key = otp_store._key("register", email)
    if key in otp_store._mem:
        exp_ts, raw = otp_store._mem[key]
        otp_store._mem[key] = (exp_ts - 600, raw)
    else:
        await otp_store._delete_record(key)
    expired_res = await client.post(
        "/api/auth/otp/verify",
        json={"purpose": "register", "identifier": email, "otp": otp_code},
    )
    assert expired_res.status_code == 400

    # Request fresh OTP and trigger 5-attempt lockout
    req2 = await client.post("/api/auth/otp/request", json={"purpose": "register", "identifier": email})
    assert req2.status_code == 200
    fresh_otp = req2.json()["dev_otp"]
    wrong_otp = "000000" if fresh_otp != "000000" else "999999"

    for i in range(5):
        r = await client.post(
            "/api/auth/otp/verify",
            json={"purpose": "register", "identifier": email, "otp": wrong_otp},
        )
        if i < 4:
            assert r.status_code == 400
        else:
            assert r.status_code == 429

    # Even valid OTP fails once locked
    locked_res = await client.post(
        "/api/auth/otp/verify",
        json={"purpose": "register", "identifier": email, "otp": fresh_otp},
    )
    assert locked_res.status_code == 429

    # Requesting a new OTP clears lockout and verifies account
    req3 = await client.post("/api/auth/otp/request", json={"purpose": "register", "identifier": email})
    assert req3.status_code == 200
    valid_otp = req3.json()["dev_otp"]

    verify_ok = await client.post(
        "/api/auth/otp/verify",
        json={"purpose": "register", "identifier": email, "otp": valid_otp},
    )
    assert verify_ok.status_code == 200
    assert verify_ok.json()["user"]["is_verified"] is True
    assert settings.REFRESH_COOKIE_NAME in verify_ok.cookies


@pytest.mark.asyncio
async def test_phase2_refresh_token_rotation_and_reuse_detection(test_client):
    client, _ = test_client

    login_res = await client.post(
        "/api/auth/login",
        json={"email": "aarav@dabbadrop.in", "password": "DabbaDrop@2026"},
    )
    assert login_res.status_code == 200
    access_1 = login_res.json()["access_token"]
    cookie_1 = login_res.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert cookie_1

    # First refresh rotates token and returns a brand-new refresh cookie
    client.cookies.set(settings.REFRESH_COOKIE_NAME, cookie_1)
    ref_1 = await client.post("/api/auth/refresh")
    assert ref_1.status_code == 200
    cookie_2 = ref_1.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert cookie_2 and cookie_2 != cookie_1

    # Reusing the revoked cookie_1 triggers reuse detection & bumps user.token_version
    client.cookies.set(settings.REFRESH_COOKIE_NAME, cookie_1)
    reuse_res = await client.post("/api/auth/refresh")
    assert reuse_res.status_code == 401
    assert "reuse detected" in reuse_res.json()["detail"].lower()

    # Old access token is immediately revoked because token_version incremented
    me_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {access_1}"})
    assert me_res.status_code == 403


async def _run_asgi_websocket(path: str, query_string: str, incoming_texts: list[str], receive_count: int):
    """Drive FastAPI's ASGI WebSocket endpoint directly inside the pytest event loop."""
    in_queue: asyncio.Queue = asyncio.Queue()
    out_events: list[dict] = []
    await in_queue.put({"type": "websocket.connect"})
    for txt in incoming_texts:
        await in_queue.put({"type": "websocket.receive", "text": txt})

    async def receive():
        return await in_queue.get()

    async def send(message):
        out_events.append(message)
        if message["type"] == "websocket.send":
            received_msgs = [e for e in out_events if e["type"] == "websocket.send"]
            if len(received_msgs) >= receive_count:
                await in_queue.put({"type": "websocket.disconnect", "code": 1000})

    scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "scheme": "ws",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string.encode("utf-8"),
        "headers": [],
        "client": ("127.0.0.1", 50000),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    return out_events


@pytest.mark.asyncio
async def test_phase2_websocket_chat_auth_rejection_and_persistence(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    other_ngo_token = await _login_demo(client, "ngo", "chandigarh")

    ngos_res = await client.get("/api/partners/ngos?city=dehradun")
    ngo_id = ngos_res.json()[0]["id"]

    thread_res = await client.post(
        "/api/chat/threads",
        headers={"Authorization": f"Bearer {donor_token}"},
        json={"ngo_org_id": ngo_id},
    )
    assert thread_res.status_code == 201
    thread_id = thread_res.json()["id"]

    # 1. Missing token is rejected with websocket.close 4401
    unauth_events = await _run_asgi_websocket(f"/ws/chat/{thread_id}", "", [], 0)
    assert unauth_events[0]["type"] == "websocket.close"
    assert unauth_events[0]["code"] == 4401

    # 2. Non-participant NGO (Chandigarh coordinator) is rejected with 4403
    non_part_events = await _run_asgi_websocket(
        f"/ws/chat/{thread_id}", f"token={other_ngo_token}", [], 0
    )
    assert non_part_events[0]["type"] == "websocket.close"
    assert non_part_events[0]["code"] == 4403

    # 3. Authorized donor connects, sends a message, receives live echo, and persists in DB
    ok_events = await _run_asgi_websocket(
        f"/ws/chat/{thread_id}",
        f"token={donor_token}",
        ['{"body": "20 veg thalis packed and ready"}'],
        1,
    )
    assert any(e["type"] == "websocket.accept" for e in ok_events)
    sent_frames = [e for e in ok_events if e["type"] == "websocket.send"]
    assert len(sent_frames) == 1
    assert "20 veg thalis packed and ready" in sent_frames[0]["text"]

    hist = await client.get(
        f"/api/chat/threads/{thread_id}/messages",
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert hist.status_code == 200
    assert any(m["body"] == "20 veg thalis packed and ready" for m in hist.json())


@pytest.mark.asyncio
async def test_phase2_notify_nearby_ngos_filters_5km_city_and_approval(test_client):
    client, session_maker = test_client

    async with session_maker() as db:
        # Create isolated test users for NGO owners so seeded NGOs don't interfere
        u_near = User(
            email="near.ngo@dabbadrop.in",
            password_hash=hash_secret("Pass@123"),
            full_name="Near NGO",
            role="ngo",
            city="dehradun",
            is_verified=True,
            kyc_status="verified",
        )
        u_far = User(
            email="far.ngo@dabbadrop.in",
            password_hash=hash_secret("Pass@123"),
            full_name="Far NGO",
            role="ngo",
            city="dehradun",
            is_verified=True,
            kyc_status="verified",
        )
        u_pending = User(
            email="pending.ngo@dabbadrop.in",
            password_hash=hash_secret("Pass@123"),
            full_name="Pending NGO",
            role="ngo",
            city="dehradun",
            is_verified=True,
            kyc_status="verified",
        )
        db.add_all([u_near, u_far, u_pending])
        await db.flush()

        # 1. Approved & ~1.1 km away in Dehradun -> SHOULD notify
        p_near = PartnerOrganization(
            owner_user_id=u_near.id, partner_type="ngo", name="Near Verified Shelter",
            locality="Clock Tower", city="dehradun", pincode="248001",
            lat=30.3200, lng=78.0350, darpan_id="UK/2026/1111", trust_reg_no="T1",
            premise_photo_url="/sample/s1.jpg", approval_status="approved",
        )
        # 2. Approved & ~18 km away in Dehradun -> SHOULD NOT notify
        p_far = PartnerOrganization(
            owner_user_id=u_far.id, partner_type="ngo", name="Far Verified Shelter",
            locality="Doiwala", city="dehradun", pincode="248140",
            lat=30.1800, lng=78.1200, darpan_id="UK/2026/2222", trust_reg_no="T2",
            premise_photo_url="/sample/s2.jpg", approval_status="approved",
        )
        # 3. Pending (unapproved) & 0.2 km away -> SHOULD NOT notify
        p_pending = PartnerOrganization(
            owner_user_id=u_pending.id, partner_type="ngo", name="Unapproved Shelter",
            locality="Center", city="dehradun", pincode="248001",
            lat=30.3168, lng=78.0325, darpan_id="UK/2026/3333", trust_reg_no="T3",
            premise_photo_url="/sample/s3.jpg", approval_status="pending",
        )
        db.add_all([p_near, p_far, p_pending])
        await db.flush()

        listing = FoodListing(
            batch_code="DD-PROX1",
            donor_id=1,
            city="dehradun",
            pincode="248001",
            locality="Dehradun Center",
            lat=30.3165,
            lng=78.0322,
            food_name="Fresh Khichdi Drop",
            servings=15,
            dietary_type="veg",
            photo_url="/sample/food.jpg",
            exif_gps_verified=True,
            exif_summary="Sample",
            hygiene_pledged=True,
            expires_at=utc_now() + timedelta(hours=2),
            status="available",
        )
        db.add(listing)
        await db.commit()
        await db.refresh(listing)

        notifs = await notify_nearby_ngos(db, listing.id, radius_km=5.0)
        notified_user_ids = {n.user_id for n in notifs}
        assert u_near.id in notified_user_ids
        assert u_far.id not in notified_user_ids
        assert u_pending.id not in notified_user_ids
        # Chandigarh NGO (user id 3) must not be notified for a Dehradun listing
        assert 3 not in notified_user_ids


@pytest.mark.asyncio
async def test_phase3_razorpay_webhook_signature_and_idempotency(test_client):
    client, _ = test_client
    import hmac
    import json

    ngos_res = await client.get("/api/partners/ngos?city=dehradun")
    ngo_id = ngos_res.json()[0]["id"]

    # 1. Create Razorpay order (status=created, does not increment paid thalis_total yet)
    order_res = await client.post(
        "/api/donations/create-order",
        json={"donor_name": "Aarav Rawat", "ngo_id": ngo_id, "city": "dehradun", "amount_inr": 250},
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["order_id"]

    analytics_before = await client.get("/api/analytics/cities")
    assert analytics_before.json()["thalis_total"] == 142

    webhook_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_rzp_test_001",
                        "order_id": order_id,
                    }
                }
            },
        }
    ).encode("utf-8")

    # 2. Tampered signature rejected with 400
    bad_sig = await client.post(
        "/api/webhooks/razorpay",
        headers={
            "X-Razorpay-Signature": "deadbeef",
            "X-Razorpay-Event-Id": "evt_001",
            "Content-Type": "application/json",
        },
        content=webhook_payload,
    )
    assert bad_sig.status_code == 400

    # 3. Valid HMAC-SHA256 signature marks donation paid & generates receipt
    valid_sig = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()
    good_wh = await client.post(
        "/api/webhooks/razorpay",
        headers={
            "X-Razorpay-Signature": valid_sig,
            "X-Razorpay-Event-Id": "evt_001",
            "Content-Type": "application/json",
        },
        content=webhook_payload,
    )
    assert good_wh.status_code == 200
    assert good_wh.json()["status"] == "processed"
    receipt_no = good_wh.json()["receipt_number"]
    assert receipt_no.startswith("DDR-")

    st_res = await client.get(f"/api/donations/{order_id}/status")
    assert st_res.status_code == 200
    assert st_res.json()["status"] == "paid"
    assert st_res.json()["receipt_number"] == receipt_no
    assert st_res.json()["thalis_total"] == 147

    # 4. Replaying exact same event_id returns 200 duplicate_ignored without double-counting
    replay = await client.post(
        "/api/webhooks/razorpay",
        headers={
            "X-Razorpay-Signature": valid_sig,
            "X-Razorpay-Event-Id": "evt_001",
            "Content-Type": "application/json",
        },
        content=webhook_payload,
    )
    assert replay.status_code == 200
    assert replay.json()["status"] == "duplicate_ignored"
    analytics_after = await client.get("/api/analytics/cities")
    assert analytics_after.json()["thalis_total"] == 147


@pytest.mark.asyncio
async def test_phase3_gstin_fssai_checksum_state_and_cache(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    headers = {"Authorization": f"Bearer {donor_token}"}

    # Valid mod-36 GSTIN for Uttarakhand/Dehradun (05) and Delhi (07)
    ddn_prefix = "05AAACP1234A1Z"
    valid_ddn_gstin = ddn_prefix + compute_gstin_check_digit(ddn_prefix)
    bad_checksum_gstin = ddn_prefix + ("0" if valid_ddn_gstin[-1] != "0" else "1")

    delhi_prefix = "07AAACP1234A1Z"
    valid_delhi_gstin = delhi_prefix + compute_gstin_check_digit(delhi_prefix)

    # 1. Invalid check digit rejected with 422
    r_bad_chk = await client.post(
        "/api/partners/verify-gstin",
        json={"gstin": bad_checksum_gstin, "city": "dehradun"},
    )
    assert r_bad_chk.status_code == 422

    # 2. Delhi (07) GSTIN rejected for Dehradun restaurant with 422
    r_wrong_state = await client.post(
        "/api/partners/onboard",
        headers=headers,
        json={
            "partner_type": "restaurant",
            "name": "Wrong State Kitchen",
            "city": "dehradun",
            "pincode": "248001",
            "fssai_license": "12623005000412",
            "gstin": valid_delhi_gstin,
            "hygiene_pledged": True,
            "ekyc_completed": True,
        },
    )
    assert r_wrong_state.status_code == 422
    assert "state code" in r_wrong_state.json()["detail"].lower()

    # 3. Valid Dehradun (05) GSTIN succeeds & second verify hits cache
    r_gst1 = await client.post(
        "/api/partners/verify-gstin",
        json={"gstin": valid_ddn_gstin, "city": "dehradun"},
    )
    assert r_gst1.status_code == 200
    assert r_gst1.json()["cached"] is False

    r_gst2 = await client.post(
        "/api/partners/verify-gstin",
        json={"gstin": valid_ddn_gstin, "city": "dehradun"},
    )
    assert r_gst2.status_code == 200
    assert r_gst2.json()["cached"] is True

    r_onboard = await client.post(
        "/api/partners/onboard",
        headers=headers,
        json={
            "partner_type": "restaurant",
            "name": "Doon Spice Kitchen",
            "city": "dehradun",
            "pincode": "248001",
            "fssai_license": "12623005000412",
            "gstin": valid_ddn_gstin,
            "hygiene_pledged": True,
            "ekyc_completed": True,
        },
    )
    assert r_onboard.status_code == 201
    assert r_onboard.json()["fssai_verified"] is True
    assert r_onboard.json()["gstin_verified"] is True


@pytest.mark.asyncio
async def test_phase3_private_document_vault_access_control_and_audit(test_client):
    client, session_maker = test_client
    from sqlalchemy import select

    donor_token = await _login_demo(client, "donor")
    admin_token = await _login_demo(client, "admin")
    donor_headers = {"Authorization": f"Bearer {donor_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Presign private PDF upload
    presign_res = await client.post(
        "/api/media/presign-private",
        headers=donor_headers,
        json={"folder": "certificates", "content_type": "application/pdf", "size_bytes": 512},
    )
    assert presign_res.status_code == 200
    presign = presign_res.json()

    # Reject bad magic bytes
    bad_magic = await client.put(
        presign["upload_url"],
        headers={**donor_headers, "Content-Type": "application/pdf"},
        content=b"NOT_A_REAL_PDF_EXECUTABLE",
    )
    assert bad_magic.status_code == 415

    # Upload real PDF magic bytes
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    good_put = await client.put(
        presign["upload_url"],
        headers={**donor_headers, "Content-Type": "application/pdf"},
        content=pdf_bytes,
    )
    assert good_put.status_code == 200

    # Onboard NGO with certificate_object_key
    ob_res = await client.post(
        "/api/partners/onboard",
        headers=donor_headers,
        json={
            "partner_type": "ngo",
            "name": "Vaulted Care NGO",
            "city": "dehradun",
            "pincode": "248001",
            "darpan_id": "UK/2026/887766",
            "trust_reg_no": "AAATV8877E",
            "ekyc_completed": True,
            "certificate_object_key": presign["object_key"],
        },
    )
    assert ob_res.status_code == 201
    partner_id = ob_res.json()["id"]

    # 2. Non-admin gets 403 Forbidden
    forbidden = await client.get(
        f"/api/admin/partners/{partner_id}/document-url",
        headers=donor_headers,
    )
    assert forbidden.status_code == 403

    # 3. Admin gets time-limited 5m URL, downloads PDF, and audit log is recorded
    allowed = await client.get(
        f"/api/admin/partners/{partner_id}/document-url",
        headers=admin_headers,
    )
    assert allowed.status_code == 200
    doc_payload = allowed.json()
    assert doc_payload["expires_in_seconds"] == 300

    dl_res = await client.get(doc_payload["signed_url"])
    assert dl_res.status_code == 200
    assert dl_res.content == pdf_bytes

    async with session_maker() as db:
        audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "ADMIN_VIEWED_PRIVATE_DOC",
                AuditLog.entity_id == str(partner_id),
            )
        )
        assert audit is not None


@pytest.mark.asyncio
async def test_phase3_digilocker_callback_zero_raw_id_storage(test_client):
    client, session_maker = test_client
    from sqlalchemy import select

    donor_token = await _login_demo(client, "donor")
    start_res = await client.get(
        "/api/kyc/digilocker/start",
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert start_res.status_code == 200
    auth_url = start_res.json()["authorization_url"]

    cb_res = await client.get(auth_url)
    assert cb_res.status_code == 200
    body = cb_res.json()
    assert body["kyc_status"] == "verified"
    assert body["kyc_method"] == "digilocker"
    assert body["redacted_label"] == "[Aadhaar Redacted]"
    assert "99887766" not in body["kyc_reference_hash"]

    async with session_maker() as db:
        row = await db.scalar(
            select(KycVerification)
            .where(KycVerification.user_id == 1, KycVerification.kyc_method == "digilocker")
            .order_by(KycVerification.id.desc())
        )
        assert row is not None
        assert len(row.kyc_reference_hash) == 64
        assert "99887766" not in row.kyc_reference_hash
        assert "99887766" not in row.selfie_url


@pytest.mark.asyncio
async def test_phase4_health_probes_request_id_and_sentry_scrubber(test_client):
    client, _ = test_client
    from src.core.observability import scrub_sentry_event

    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "live"
    assert live.headers.get("x-request-id")

    ready = await client.get("/health/ready", headers={"X-Request-ID": "req-phase4-check"})
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database"] == "ok"
    assert ready.headers.get("x-request-id") == "req-phase4-check"

    scrubbed = scrub_sentry_event(
        {
            "request": {
                "headers": {"authorization": "Bearer secret-jwt", "x-request-id": "req-1"},
                "cookies": {"dabbadrop_refresh_token": "secret"},
                "data": {"phone": "+919999999999", "kyc_reference_hash": "abc", "city": "dehradun"},
            },
            "user": {"id": "1", "email": "aarav@dabbadrop.in"},
        },
        {},
    )
    assert scrubbed["request"]["headers"]["authorization"] == "[REDACTED]"
    assert scrubbed["request"]["cookies"] == "[REDACTED]"
    assert scrubbed["request"]["data"]["phone"] == "[REDACTED]"
    assert scrubbed["request"]["data"]["kyc_reference_hash"] == "[REDACTED]"
    assert scrubbed["request"]["data"]["city"] == "dehradun"
    assert scrubbed["user"] == {"id": "1"}


@pytest.mark.asyncio
async def test_phase4_dpdp_consent_export_and_account_erasure(test_client):
    client, session_maker = test_client
    from sqlalchemy import select

    # 1. Standalone DPDP Rule 3 notice
    notice = await client.get("/api/compliance/notice")
    assert notice.status_code == 200
    assert notice.json()["policy_version"] == settings.PRIVACY_POLICY_VERSION
    assert len(notice.json()["items"]) == 4

    # 2. Register a fresh user, verify selfie upload, grant + withdraw consent, export JSON
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "dpdp.user@dabbadrop.in",
            "password": "Password@123",
            "full_name": "DPDP Citizen",
            "phone": "+919876543210",
            "city": "dehradun",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    uid = reg.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Submit KYC with real selfie file so private vault object cleanup is exercised
    selfie_bytes = _make_jpeg_with_exif(dt=utc_now())
    valid_xml = _make_signed_ekyc_xml("776655443322", "DPDP Citizen", tamper=False)
    kyc_res = await client.post(
        "/api/kyc/submit",
        headers=headers,
        data={"share_phrase": "1234"},
        files={
            "offline_xml": ("ekyc.xml", valid_xml, "application/xml"),
            "selfie": ("selfie.jpg", selfie_bytes, "image/jpeg"),
        },
    )
    assert kyc_res.status_code == 200

    c_grant = await client.post(
        "/api/compliance/consent",
        headers=headers,
        json={"purpose": "location_matching"},
    )
    assert c_grant.status_code == 200
    assert c_grant.json()["withdrawn_at"] is None

    c_withdraw = await client.post(
        "/api/compliance/consent/withdraw",
        headers=headers,
        json={"purpose": "location_matching"},
    )
    assert c_withdraw.status_code == 200
    assert c_withdraw.json()["withdrawn_at"] is not None

    export_res = await client.get("/api/compliance/export", headers=headers)
    assert export_res.status_code == 200
    assert export_res.json()["profile"]["email"] == "dpdp.user@dabbadrop.in"
    assert len(export_res.json()["consents"]) == 1

    # 3. Account erasure scrubs PII, deletes private selfie, bumps token_version, retains audit_logs
    erase_res = await client.post("/api/compliance/erase-account", headers=headers)
    assert erase_res.status_code == 200
    assert erase_res.json()["status"] == "erased"
    assert erase_res.json()["audit_logs_retained"] is True

    # Old JWT is rejected with 401 Unauthorized
    old_jwt_check = await client.get("/api/auth/me", headers=headers)
    assert old_jwt_check.status_code == 401

    async with session_maker() as db:
        erased_user = await db.get(User, uid)
        assert erased_user.full_name == f"Deleted User #{uid}"
        assert erased_user.phone is None
        assert erased_user.email.endswith("@anonymized.dabbadrop.in")
        assert erased_user.token_version >= 1

        kyc_row = await db.scalar(select(KycVerification).where(KycVerification.user_id == uid))
        assert kyc_row.selfie_url == "erased://dpdp"

        audit = await db.scalar(
            select(AuditLog).where(AuditLog.action == "ACCOUNT_ERASED", AuditLog.entity_id == str(uid))
        )
        assert audit is not None
        ret = audit.retention_until
        if ret.tzinfo is None:
            ret = ret.replace(tzinfo=timezone.utc)
        assert ret > utc_now() + timedelta(days=360)


@pytest.mark.asyncio
async def test_phase4_fssai_hygiene_declaration_enforced_and_logged(test_client):
    client, _ = test_client
    donor_token = await _login_demo(client, "donor")
    headers = {"Authorization": f"Bearer {donor_token}"}

    # Missing/false hygiene declaration rejected with 422
    res_missing = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Unpledged Meal",
            "servings": "10",
            "dietary_type": "veg",
            "pincode": "248001",
            "hygiene_pledged": "false",
            "sample_photo": "true",
        },
    )
    assert res_missing.status_code == 422

    # Accepted hygiene declaration records version, timestamp, and hashed IP
    res_ok = await client.post(
        "/api/listings",
        headers=headers,
        data={
            "food_name": "Hygienic Poha Batch",
            "servings": "10",
            "dietary_type": "veg",
            "pincode": "248001",
            "hygiene_pledged": "true",
            "sample_photo": "true",
        },
    )
    assert res_ok.status_code == 201
    body = res_ok.json()
    assert body["hygiene_declaration_version"] == settings.FSSAI_HYGIENE_VERSION
    assert body["hygiene_pledged_at"] is not None
    assert len(body["hygiene_pledge_ip_hash"]) == 64


def test_neon_postgres_url_normalization_and_jwt_secret_alias():
    from src.core.config import Settings

    s = Settings(
        DATABASE_URL="postgresql://dabbadrop:pass@ep-cool.ap-south-1.aws.neon.tech/neondb?sslmode=require",
        JWT_SECRET="alias-secret-value-for-render-env-compat",
    )
    assert s.DATABASE_URL == "postgresql+asyncpg://dabbadrop:pass@ep-cool.ap-south-1.aws.neon.tech/neondb?ssl=require"
    assert s.JWT_SECRET_KEY == "alias-secret-value-for-render-env-compat"





