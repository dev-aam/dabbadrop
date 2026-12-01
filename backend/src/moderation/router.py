import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import require_roles
from src.core.database import get_db
from src.core.geofence import CITIES
from src.core.ratelimit import limiter
from src.core.security import utc_now
from src.donations.models import ThaliDonation
from src.kyc.models import KycVerification
from src.listings.models import Claim, FoodListing
from src.moderation.models import AuditLog, RatingAndReport
from src.moderation.schemas import (
    AdminModerationActionRequest,
    AdminModerationActionResponse,
    AdminModerationQueueResponse,
    AdminPartnerItem,
    AdminReportItem,
    AnalyticsResponse,
    AuditLogItem,
    CityMetricItem,
    RateOrReportRequest,
    RateOrReportResponse,
)
from src.moderation.service import record_audit_log
from src.partners.models import PartnerOrganization

router = APIRouter(tags=["moderation"])


@router.post("/api/moderation/rate-or-report", response_model=RateOrReportResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def rate_or_report(
    request: Request,
    payload: RateOrReportRequest,
    reporter: User = Depends(require_roles("ngo", "admin")),
    db: AsyncSession = Depends(get_db),
):
    if reporter.role == "ngo" and reporter.kyc_status != "verified":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified NGO KYC required")

    target_user_id = payload.target_user_id
    if target_user_id is None and payload.listing_id is not None:
        listing = await db.get(FoodListing, payload.listing_id)
        if listing:
            target_user_id = listing.donor_id
    if target_user_id is None and payload.claim_id is not None:
        claim = await db.get(Claim, payload.claim_id)
        if claim:
            listing = await db.get(FoodListing, claim.listing_id)
            if listing:
                target_user_id = listing.donor_id

    if target_user_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Target user could not be resolved")

    target_user = await db.get(User, target_user_id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found")

    if not payload.is_abuse_report and payload.stars is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Stars (1-5) required for ratings")
    if payload.is_abuse_report and not payload.reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Reason is required for abuse reports")

    entry = RatingAndReport(
        claim_id=payload.claim_id,
        listing_id=payload.listing_id,
        reporter_id=reporter.id,
        target_user_id=target_user.id,
        stars=payload.stars if not payload.is_abuse_report else None,
        is_abuse_report=payload.is_abuse_report,
        reason=payload.reason,
        description=payload.description,
        resolution="open" if payload.is_abuse_report else "dismissed",
    )
    db.add(entry)
    await db.flush()

    if not payload.is_abuse_report and payload.stars is not None:
        avg_val = await db.scalar(
            select(func.avg(RatingAndReport.stars)).where(
                RatingAndReport.target_user_id == target_user.id,
                RatingAndReport.is_abuse_report.is_(False),
                RatingAndReport.stars.is_not(None),
            )
        )
        if avg_val is not None:
            target_user.trust_rating = Decimal(f"{float(avg_val):.2f}")
        await record_audit_log(
            db,
            actor_id=reporter.id,
            action="donor_rated",
            entity_type="user",
            entity_id=target_user.id,
            message=f"{reporter.full_name} rated {target_user.full_name} {payload.stars}★.",
        )
        msg = "Donor rating recorded!"
    else:
        await record_audit_log(
            db,
            actor_id=reporter.id,
            action="abuse_reported",
            entity_type="rating_and_report",
            entity_id=entry.id,
            message=f"Abuse report filed against {target_user.full_name} ({payload.reason}).",
        )
        msg = "Report sent to Admin & safety queue."

    await db.commit()
    await db.refresh(entry)
    return RateOrReportResponse(
        id=entry.id,
        is_abuse_report=entry.is_abuse_report,
        resolution=entry.resolution,
        target_user_id=target_user.id,
        new_trust_rating=float(target_user.trust_rating),
        message=msg,
    )


@router.get("/api/admin/moderation", response_model=AdminModerationQueueResponse)
async def get_admin_moderation(
    _admin: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    pending_partners_rows = (
        await db.scalars(
            select(PartnerOrganization)
            .where(PartnerOrganization.approval_status == "pending")
            .order_by(PartnerOrganization.created_at.desc())
        )
    ).all()

    pending_partners: list[AdminPartnerItem] = []
    for p in pending_partners_rows:
        badges = []
        if p.partner_type == "ngo":
            badges.append(f"Darpan: {p.darpan_id}")
        else:
            badges.append("FSSAI: FoSCoS Valid")
        badges.extend(["GPS Locked", "e-KYC: [Aadhaar Redacted]"])
        pending_partners.append(
            AdminPartnerItem(
                id=p.id,
                partner_type="NGO" if p.partner_type == "ngo" else "Restaurant",
                name=p.name,
                city=p.city,
                pincode=p.pincode,
                badges=badges,
                certificate_object_key=p.certificate_object_key,
                approval_status=p.approval_status,
                created_at=p.created_at,
            )
        )

    open_report_rows = (
        await db.execute(
            select(RatingAndReport, User)
            .join(User, User.id == RatingAndReport.target_user_id)
            .where(
                RatingAndReport.is_abuse_report.is_(True),
                RatingAndReport.resolution == "open",
            )
            .order_by(RatingAndReport.created_at.desc())
        )
    ).all()

    open_reports = [
        AdminReportItem(
            id=rep.id,
            target_user_id=target.id,
            target_name=target.full_name,
            target_strikes=target.strike_count,
            target_suspended=target.is_suspended,
            city=CITIES[target.city].name,
            reason=rep.reason or "Safety concern",
            description=rep.description or "",
            resolution=rep.resolution,
            created_at=rep.created_at,
        )
        for rep, target in open_report_rows
    ]

    log_rows = (
        await db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(30))
    ).all()
    audit_logs: list[AuditLogItem] = []
    for row in log_rows:
        try:
            meta = json.loads(row.metadata_json)
            message = meta.get("message", row.action)
        except json.JSONDecodeError:
            message = row.action
        audit_logs.append(
            AuditLogItem(
                id=row.id,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                message=message,
                created_at=row.created_at,
            )
        )

    return AdminModerationQueueResponse(
        pending_partners=pending_partners,
        open_reports=open_reports,
        audit_logs=audit_logs,
    )


@router.patch("/api/admin/moderation/{entity_id}", response_model=AdminModerationActionResponse)
async def resolve_moderation_item(
    entity_id: int,
    payload: AdminModerationActionRequest,
    admin: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    if payload.entity_type == "partner":
        partner = await db.get(PartnerOrganization, entity_id)
        if not partner:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partner application not found")
        if payload.action not in ("approve", "reject"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid action for partner")

        partner.approval_status = "approved" if payload.action == "approve" else "rejected"
        city_name = CITIES[partner.city].name
        if payload.action == "approve":
            msg = (
                f"Admin approved NGO {partner.name}. Added live to {city_name} directory."
                if partner.partner_type == "ngo"
                else f"Admin approved Restaurant partner {partner.name} ({city_name})."
            )
        else:
            msg = f"Admin rejected onboarding application for {partner.name}."

        await record_audit_log(
            db,
            actor_id=admin.id,
            action=f"partner_{partner.approval_status}",
            entity_type="partner_organization",
            entity_id=partner.id,
            message=msg,
        )
        await db.commit()
        return AdminModerationActionResponse(
            entity_type="partner",
            entity_id=partner.id,
            action=payload.action,
            message=msg,
        )

    if payload.entity_type == "kyc":
        kyc = await db.get(KycVerification, entity_id)
        if not kyc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KYC verification not found")
        if payload.action not in ("approve", "reject"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid action for KYC")
        user = await db.get(User, kyc.user_id)
        kyc.status = "verified" if payload.action == "approve" else "rejected"
        kyc.verified_by = admin.id
        kyc.verified_at = utc_now()
        if user:
            user.kyc_status = kyc.status
        msg = f"Admin {kyc.status} KYC verification #{kyc.id}."
        await record_audit_log(
            db, actor_id=admin.id, action=f"kyc_{kyc.status}", entity_type="kyc_verification", entity_id=kyc.id, message=msg
        )
        await db.commit()
        return AdminModerationActionResponse(
            entity_type="kyc", entity_id=kyc.id, action=payload.action, message=msg
        )

    # Report resolution & 3-strike engine
    report = await db.get(RatingAndReport, entity_id)
    if not report or not report.is_abuse_report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Abuse report not found")
    if payload.action not in ("dismiss", "strike_issued", "suspended"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid action for report")

    target = await db.get(User, report.target_user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found")

    report.resolved_at = utc_now()
    if payload.action == "dismiss":
        report.resolution = "dismissed"
        msg = f"Admin dismissed report #{report.id} for {target.full_name}."
    elif payload.action == "strike_issued":
        target.strike_count = min(3, target.strike_count + 1)
        if target.strike_count >= 3:
            target.is_suspended = True
            target.token_version += 1
            report.resolution = "suspended"
            msg = f"Strike 3/3 issued to {target.full_name}. Account auto-suspended and JWT sessions revoked."
        else:
            report.resolution = "strike_issued"
            msg = f"Strike {target.strike_count}/3 issued to {target.full_name} on report #{report.id}."
    else:
        target.strike_count = 3
        target.is_suspended = True
        target.token_version += 1
        report.resolution = "suspended"
        msg = f"Admin suspended {target.full_name} immediately and revoked active sessions."

    await record_audit_log(
        db,
        actor_id=admin.id,
        action=f"report_{report.resolution}",
        entity_type="rating_and_report",
        entity_id=report.id,
        message=msg,
    )
    await db.commit()

    return AdminModerationActionResponse(
        entity_type="report",
        entity_id=report.id,
        action=payload.action,
        target_strike_count=target.strike_count,
        target_is_suspended=target.is_suspended,
        message=msg,
    )


@router.get("/api/analytics/cities", response_model=AnalyticsResponse)
async def get_city_analytics(db: AsyncSession = Depends(get_db)):
    city_metrics: dict[str, CityMetricItem] = {}

    for key, cfg in CITIES.items():
        meals = await db.scalar(
            select(func.coalesce(func.sum(FoodListing.servings), 0)).where(
                FoodListing.city == key,
                FoodListing.status == "completed",
            )
        )
        ngos = await db.scalar(
            select(func.count(PartnerOrganization.id)).where(
                PartnerOrganization.city == key,
                PartnerOrganization.partner_type == "ngo",
                PartnerOrganization.approval_status == "approved",
            )
        )
        city_metrics[key] = CityMetricItem(
            city=key,
            name=cfg.name,
            meals_today=int(meals or 0),
            active_ngos=int(ngos or 0),
            avg_pickup_minutes=cfg.avg_pickup_minutes,
        )

    thalis_total = await db.scalar(
        select(func.coalesce(func.sum(ThaliDonation.thali_count), 0)).where(ThaliDonation.status == "paid")
    )
    pending_partners = await db.scalar(
        select(func.count(PartnerOrganization.id)).where(PartnerOrganization.approval_status == "pending")
    )
    open_reports = await db.scalar(
        select(func.count(RatingAndReport.id)).where(
            RatingAndReport.is_abuse_report.is_(True),
            RatingAndReport.resolution == "open",
        )
    )

    return AnalyticsResponse(
        cities=city_metrics,
        thalis_total=int(thalis_total or 0),
        admin_pending_count=int(pending_partners or 0) + int(open_reports or 0),
    )
