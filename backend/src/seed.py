import asyncio
import json
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.database import AsyncSessionLocal
from src.core.security import hash_secret, sha256_hex, utc_now
from src.donations.models import ThaliDonation
from src.listings.models import Claim, FoodListing
from src.moderation.models import AuditLog, RatingAndReport
from src.partners.models import PartnerOrganization


async def seed_database(db: AsyncSession) -> None:
    existing = await db.scalar(select(User.id).limit(1))
    if existing is not None:
        return

    now = utc_now()
    default_pw = hash_secret("DabbaDrop@2026")
    pin_4829_hash = hash_secret("4829")

    # 1. Core Users
    aarav = User(
        email="aarav@dabbadrop.in",
        password_hash=default_pw,
        full_name="Aarav Rawat",
        role="donor",
        city="dehradun",
        kyc_status="unverified",
        trust_rating=Decimal("4.80"),
    )
    ngo_ddn = User(
        email="ngo@dabbadrop.in",
        password_hash=default_pw,
        full_name="Aasraa Coordinator",
        role="ngo",
        city="dehradun",
        kyc_status="verified",
        trust_rating=Decimal("4.95"),
    )
    ngo_chd = User(
        email="ngo.chd@dabbadrop.in",
        password_hash=default_pw,
        full_name="Chandigarh Roti Coordinator",
        role="ngo",
        city="chandigarh",
        kyc_status="verified",
        trust_rating=Decimal("4.90"),
    )
    ngo_blr = User(
        email="ngo.blr@dabbadrop.in",
        password_hash=default_pw,
        full_name="Bengaluru Annadaan Coordinator",
        role="ngo",
        city="bangalore",
        kyc_status="verified",
        trust_rating=Decimal("4.92"),
    )
    admin = User(
        email="admin@dabbadrop.in",
        password_hash=default_pw,
        full_name="DabbaDrop Safety Admin",
        role="admin",
        city="dehradun",
        kyc_status="verified",
        trust_rating=Decimal("5.00"),
    )
    kalsang = User(
        email="kalsang@dabbadrop.in",
        password_hash=default_pw,
        full_name="Kalsang Kitchen",
        role="restaurant",
        city="dehradun",
        kyc_status="verified",
    )
    pal_dhaba = User(
        email="paldhaba@dabbadrop.in",
        password_hash=default_pw,
        full_name="Pal Dhaba Sector 28",
        role="restaurant",
        city="chandigarh",
        kyc_status="verified",
    )
    sukhna = User(
        email="sukhna@dabbadrop.in",
        password_hash=default_pw,
        full_name="Sukhna Banquet Hall",
        role="restaurant",
        city="chandigarh",
        kyc_status="verified",
    )
    mtr_hub = User(
        email="mtr@dabbadrop.in",
        password_hash=default_pw,
        full_name="MTR Catering Hub",
        role="restaurant",
        city="bangalore",
        kyc_status="verified",
    )
    meghana = User(
        email="meghana@dabbadrop.in",
        password_hash=default_pw,
        full_name="Meghana Kitchen BLR",
        role="restaurant",
        city="bangalore",
        kyc_status="verified",
    )
    rohan = User(
        email="rohan@dabbadrop.in",
        password_hash=default_pw,
        full_name="Rohan Mehra",
        role="donor",
        city="dehradun",
        kyc_status="unverified",
        trust_rating=Decimal("3.80"),
    )
    sector9 = User(
        email="sector9@dabbadrop.in",
        password_hash=default_pw,
        full_name="Sector 9 Caterers",
        role="restaurant",
        city="chandigarh",
        kyc_status="verified",
        trust_rating=Decimal("4.00"),
    )

    seeded_users = [aarav, ngo_ddn, ngo_chd, ngo_blr, admin, kalsang, pal_dhaba, sukhna, mtr_hub, meghana, rohan, sector9]
    for u in seeded_users:
        u.is_verified = True
    db.add_all(seeded_users)
    await db.flush()

    # 2. Partner Organizations (9 approved NGOs across 3 cities + 2 pending applications)
    partners = [
        PartnerOrganization(
            owner_user_id=ngo_ddn.id, partner_type="ngo", name="Aasraa Trust", locality="Rajpur Road",
            capacity_label="Needs 45 meals", city="dehradun", pincode="248001", lat=30.3545, lng=78.0645,
            darpan_id="UK/2018/0204112", trust_reg_no="AAATA2018E", premise_photo_url="/sample/shelter-ddn-1.jpg",
            ekyc_reference_hash=sha256_hex("seed-aasraa"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_ddn.id, partner_type="ngo", name="Doon Roti Bank", locality="Clock Tower",
            capacity_label="Open for 80 meals", city="dehradun", pincode="248001", lat=30.3244, lng=78.0419,
            darpan_id="UK/2020/0289104", trust_reg_no="AAATD2020F", premise_photo_url="/sample/shelter-ddn-2.jpg",
            ekyc_reference_hash=sha256_hex("seed-doonroti"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_ddn.id, partner_type="ngo", name="Seva Kitchen Premnagar", locality="Premnagar",
            capacity_label="Needs 30 meals", city="dehradun", pincode="248007", lat=30.3332, lng=77.9632,
            darpan_id="UK/2022/0311092", trust_reg_no="AAATS2022G", premise_photo_url="/sample/shelter-ddn-3.jpg",
            ekyc_reference_hash=sha256_hex("seed-seva"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_chd.id, partner_type="ngo", name="Chandigarh Roti Bank", locality="Sector 17",
            capacity_label="Open for 90 meals", city="chandigarh", pincode="160017", lat=30.7415, lng=76.7821,
            darpan_id="CH/2019/0241882", trust_reg_no="AAATC2019H", premise_photo_url="/sample/shelter-chd-1.jpg",
            ekyc_reference_hash=sha256_hex("seed-chdroti"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_chd.id, partner_type="ngo", name="Langar Seva Society", locality="Sector 22",
            capacity_label="Needs 50 meals", city="chandigarh", pincode="160022", lat=30.7310, lng=76.7710,
            darpan_id="CH/2021/0295103", trust_reg_no="AAATL2021J", premise_photo_url="/sample/shelter-chd-2.jpg",
            ekyc_reference_hash=sha256_hex("seed-langar"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_chd.id, partner_type="ngo", name="Tricity Annapurna Trust", locality="Sector 35",
            capacity_label="Needs 40 meals", city="chandigarh", pincode="160035", lat=30.7222, lng=76.7601,
            darpan_id="CH/2023/0339412", trust_reg_no="AAATT2023K", premise_photo_url="/sample/shelter-chd-3.jpg",
            ekyc_reference_hash=sha256_hex("seed-tricity"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_blr.id, partner_type="ngo", name="Bengaluru Annadaan Hub", locality="Koramangala",
            capacity_label="Open for 120 meals", city="bangalore", pincode="560034", lat=12.9352, lng=77.6245,
            darpan_id="KA/2019/0231044", trust_reg_no="AAATB2019L", premise_photo_url="/sample/shelter-blr-1.jpg",
            ekyc_reference_hash=sha256_hex("seed-annadaan"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_blr.id, partner_type="ngo", name="Indiranagar Roti Collective", locality="Indiranagar",
            capacity_label="Needs 65 meals", city="bangalore", pincode="560038", lat=12.9784, lng=77.6408,
            darpan_id="KA/2021/0284910", trust_reg_no="AAATI2021M", premise_photo_url="/sample/shelter-blr-2.jpg",
            ekyc_reference_hash=sha256_hex("seed-indiranagar"), approval_status="approved",
        ),
        PartnerOrganization(
            owner_user_id=ngo_blr.id, partner_type="ngo", name="Namma Shelter Kitchen", locality="Jayanagar",
            capacity_label="Needs 50 meals", city="bangalore", pincode="560041", lat=12.9299, lng=77.5824,
            darpan_id="KA/2022/0319822", trust_reg_no="AAATN2022N", premise_photo_url="/sample/shelter-blr-3.jpg",
            ekyc_reference_hash=sha256_hex("seed-namma"), approval_status="approved",
        ),
        # Pending Onboarding Queue (OB-101, OB-102)
        PartnerOrganization(
            owner_user_id=ngo_ddn.id, partner_type="ngo", name="Doon Valley Shelter Trust", locality="Pin 248006",
            capacity_label="Open for 50 meals", city="dehradun", pincode="248006", lat=30.3410, lng=78.0550,
            darpan_id="UK/2023/0341822", trust_reg_no="AAATD2023P", premise_photo_url="/sample/shelter-pending-1.jpg",
            ekyc_reference_hash=sha256_hex("seed-ob101"), approval_status="pending",
        ),
        PartnerOrganization(
            owner_user_id=meghana.id, partner_type="restaurant", name="Truffles Indiranagar Kitchen", locality="Indiranagar",
            capacity_label="Surplus Donor", city="bangalore", pincode="560038", lat=12.9780, lng=77.6412,
            fssai_license="11223334000881", gstin="29AABCT1234F1Z2", premise_photo_url="/sample/kitchen-pending-1.jpg",
            ekyc_reference_hash=sha256_hex("seed-ob102"), approval_status="pending",
        ),
    ]
    db.add_all(partners)
    await db.flush()

    # 3. Food Listings (exact 6 live batches from UI)
    dd501 = FoodListing(
        batch_code="DD-501", donor_id=aarav.id, target_ngo_id=partners[0].id,
        city="dehradun", pincode="248001", locality="Rajpur Rd, Dehradun", lat=30.3550, lng=78.0650,
        food_name="Paneer Butter Masala & Jeera Rice", servings=35, dietary_type="veg",
        photo_url="/sample/food-dd501.jpg", exif_gps_verified=True, exif_summary="GPS matched: 248001 Dehradun",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=115), status="claimed",
    )
    dd502 = FoodListing(
        batch_code="DD-502", donor_id=kalsang.id, target_ngo_id=partners[1].id,
        city="dehradun", pincode="248001", locality="Clock Tower, Dehradun", lat=30.3260, lng=78.0440,
        food_name="Dal Makhani & 50 Rotis", servings=50, dietary_type="veg",
        photo_url="/sample/food-dd502.jpg", exif_gps_verified=True, exif_summary="GPS matched: 248001 Dehradun",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=55), status="available",
    )
    ch201 = FoodListing(
        batch_code="CH-201", donor_id=pal_dhaba.id, target_ngo_id=partners[3].id,
        city="chandigarh", pincode="160017", locality="Sector 17, Chandigarh", lat=30.7420, lng=76.7840,
        food_name="Chole Bhature & Lassi Packs", servings=40, dietary_type="veg",
        photo_url="/sample/food-ch201.jpg", exif_gps_verified=True, exif_summary="GPS matched: 160017 Chandigarh",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=62), status="claimed",
    )
    ch202 = FoodListing(
        batch_code="CH-202", donor_id=sukhna.id, target_ngo_id=partners[5].id,
        city="chandigarh", pincode="160035", locality="Sector 35, Chandigarh", lat=30.7235, lng=76.7620,
        food_name="Rajma Chawal & Mix Veg", servings=60, dietary_type="veg",
        photo_url="/sample/food-ch202.jpg", exif_gps_verified=True, exif_summary="GPS matched: 160035 Chandigarh",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=145), status="available",
    )
    bl801 = FoodListing(
        batch_code="BL-801", donor_id=mtr_hub.id, target_ngo_id=partners[6].id,
        city="bangalore", pincode="560034", locality="Koramangala, Bangalore", lat=12.9365, lng=77.6260,
        food_name="Bisi Bele Bath & Curd Rice", servings=75, dietary_type="veg",
        photo_url="/sample/food-bl801.jpg", exif_gps_verified=True, exif_summary="GPS matched: 560034 Bangalore",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=70), status="claimed",
    )
    bl802 = FoodListing(
        batch_code="BL-802", donor_id=meghana.id, target_ngo_id=partners[7].id,
        city="bangalore", pincode="560038", locality="Indiranagar, Bangalore", lat=12.9795, lng=77.6420,
        food_name="Chicken Donne Biryani Boxes", servings=45, dietary_type="non_veg",
        photo_url="/sample/food-bl802.jpg", exif_gps_verified=True, exif_summary="GPS matched: 560038 Bangalore",
        hygiene_pledged=True, expires_at=now + timedelta(minutes=160), status="available",
    )
    # Seeded historical completed batches today so 3-city metrics start at 148, 194, 312
    hist_ddn = FoodListing(
        batch_code="DD-499", donor_id=kalsang.id, target_ngo_id=partners[0].id,
        city="dehradun", pincode="248001", locality="Rajpur Rd, Dehradun", lat=30.3520, lng=78.0620,
        food_name="Morning Poha & Tea Batch", servings=148, dietary_type="veg",
        photo_url="/sample/food-hist-ddn.jpg", exif_gps_verified=True, exif_summary="GPS matched: 248001 Dehradun",
        hygiene_pledged=True, expires_at=now - timedelta(minutes=30), status="completed",
    )
    hist_chd = FoodListing(
        batch_code="CH-199", donor_id=pal_dhaba.id, target_ngo_id=partners[3].id,
        city="chandigarh", pincode="160017", locality="Sector 17, Chandigarh", lat=30.7400, lng=76.7810,
        food_name="Community Langar Dal Roti", servings=194, dietary_type="veg",
        photo_url="/sample/food-hist-chd.jpg", exif_gps_verified=True, exif_summary="GPS matched: 160017 Chandigarh",
        hygiene_pledged=True, expires_at=now - timedelta(minutes=45), status="completed",
    )
    hist_blr = FoodListing(
        batch_code="BL-799", donor_id=mtr_hub.id, target_ngo_id=partners[6].id,
        city="bangalore", pincode="560034", locality="Koramangala, Bangalore", lat=12.9340, lng=77.6230,
        food_name="Idli Vada Sambar Breakfast", servings=312, dietary_type="veg",
        photo_url="/sample/food-hist-blr.jpg", exif_gps_verified=True, exif_summary="GPS matched: 560034 Bangalore",
        hygiene_pledged=True, expires_at=now - timedelta(minutes=60), status="completed",
    )
    db.add_all([dd501, dd502, ch201, ch202, bl801, bl802, hist_ddn, hist_chd, hist_blr])
    await db.flush()

    # 4. Claims for claimed + historical completed batches
    db.add_all([
        Claim(listing_id=dd501.id, ngo_id=ngo_ddn.id, pickup_pin_hash=pin_4829_hash, claimed_at=now - timedelta(minutes=12)),
        Claim(listing_id=ch201.id, ngo_id=ngo_chd.id, pickup_pin_hash=pin_4829_hash, claimed_at=now - timedelta(minutes=15)),
        Claim(listing_id=bl801.id, ngo_id=ngo_blr.id, pickup_pin_hash=pin_4829_hash, claimed_at=now - timedelta(minutes=20)),
        Claim(
            listing_id=hist_ddn.id, ngo_id=ngo_ddn.id, pickup_pin_hash=pin_4829_hash,
            claimed_at=now - timedelta(hours=3), completed_at=now - timedelta(hours=2, minutes=38),
        ),
        Claim(
            listing_id=hist_chd.id, ngo_id=ngo_chd.id, pickup_pin_hash=pin_4829_hash,
            claimed_at=now - timedelta(hours=4), completed_at=now - timedelta(hours=3, minutes=42),
        ),
        Claim(
            listing_id=hist_blr.id, ngo_id=ngo_blr.id, pickup_pin_hash=pin_4829_hash,
            claimed_at=now - timedelta(hours=5), completed_at=now - timedelta(hours=4, minutes=34),
        ),
    ])

    # 5. Ratings & Abuse Reports
    db.add_all([
        RatingAndReport(
            reporter_id=ngo_ddn.id, target_user_id=aarav.id, stars=5, is_abuse_report=False,
            description="Packed neatly in steel containers, arrived right on time.", resolution="dismissed",
        ),
        RatingAndReport(
            reporter_id=ngo_ddn.id, target_user_id=aarav.id, stars=5, is_abuse_report=False,
            description="Smooth PIN handover and accurate headcount.", resolution="dismissed",
        ),
        RatingAndReport(
            reporter_id=ngo_ddn.id, target_user_id=rohan.id, is_abuse_report=True,
            reason="Wrong quantity / no-show", description="Donor did not respond at pickup gate.",
            resolution="open",
        ),
        RatingAndReport(
            reporter_id=ngo_chd.id, target_user_id=sector9.id, is_abuse_report=True,
            reason="Spoiled or unsafe food", description="Unsealed container reported during pickup.",
            resolution="open",
        ),
    ])

    # 6. Initial Thali Donations (total = 142)
    db.add_all([
        ThaliDonation(
            donor_name="Community Pool", ngo_id=partners[0].id, city="dehradun",
            amount_inr=2500, thali_count=50, upi_ref_id="UPI-SEED-DDN-1", receipt_code="DD-4001",
        ),
        ThaliDonation(
            donor_name="Tricity Supporters", ngo_id=partners[3].id, city="chandigarh",
            amount_inr=2100, thali_count=42, upi_ref_id="UPI-SEED-CHD-1", receipt_code="DD-4002",
        ),
        ThaliDonation(
            donor_name="Indiranagar Donors", ngo_id=partners[6].id, city="bangalore",
            amount_inr=2500, thali_count=50, upi_ref_id="UPI-SEED-BLR-1", receipt_code="DD-4003",
        ),
    ])

    # 7. Initial Audit Logs
    db.add_all([
        AuditLog(
            actor_id=admin.id, action="geofence_initialized", entity_type="system", entity_id="3-city",
            metadata_json=json.dumps({"message": "Geo-fence active for Dehradun (248xxx), Chandigarh (160xxx) & Bangalore (560xxx)."}),
        ),
        AuditLog(
            actor_id=meghana.id, action="partner_submitted", entity_type="partner_organization", entity_id=str(partners[-1].id),
            metadata_json=json.dumps({"message": "Truffles Indiranagar Kitchen submitted FoSCoS FSSAI onboarding application."}),
        ),
    ])

    await db.commit()


async def main() -> None:
    async with AsyncSessionLocal() as db:
        await seed_database(db)
    print("DabbaDrop database seeded successfully.")


if __name__ == "__main__":
    asyncio.run(main())
