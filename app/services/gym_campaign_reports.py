"""Aggregate gym campaign and referral results without member-level output."""
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.financials import Payment
from app.models.gyms import Gym
from app.models.offers import GymCampaign, GymOffer, GymOfferRedemption
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    PaymentRefund,
)


def build_campaign_report(db: Session, gym_ids: list[str]) -> dict:
    if not gym_ids:
        return {
            "campaigns": [],
            "referrals": {
                "attributions": 0,
                "qualified_referrals": 0,
                "referred_payments": 0,
                "invitee_discount_paise": 0,
                "earned_credit_paise": 0,
                "reversed_credit_paise": 0,
                "credit_balance_paise": 0,
                "refunds_paise": 0,
            },
        }

    gyms = db.query(Gym.gym_id, Gym.name).filter(Gym.gym_id.in_(gym_ids)).all()
    gym_names = {gym_id: name for gym_id, name in gyms}
    campaigns = (
        db.query(GymCampaign)
        .filter(GymCampaign.gym_id.in_(gym_ids))
        .order_by(GymCampaign.created_at.desc())
        .all()
    )
    campaign_ids = [campaign.campaign_id for campaign in campaigns]
    offers = (
        db.query(GymOffer)
        .filter(GymOffer.campaign_id.in_(campaign_ids))
        .all()
        if campaign_ids
        else []
    )
    offer_to_campaign = {offer.offer_id: offer.campaign_id for offer in offers}
    offer_ids = list(offer_to_campaign)
    metrics: dict[str, dict[str, int]] = {
        campaign_id: {
            "offers": 0,
            "redeemed_offers": 0,
            "captured_payments": 0,
            "gross_collected_paise": 0,
            "discount_paise": 0,
            "refunds_paise": 0,
        }
        for campaign_id in campaign_ids
    }
    for offer in offers:
        metrics[offer.campaign_id]["offers"] += 1
    redemption_rows = (
        db.query(GymOfferRedemption.offer_id, GymOfferRedemption.status)
        .filter(GymOfferRedemption.offer_id.in_(offer_ids))
        .all()
        if offer_ids
        else []
    )
    for offer_id, status in redemption_rows:
        if status == "redeemed":
            metrics[offer_to_campaign[offer_id]]["redeemed_offers"] += 1

    payment_rows = (
        db.query(Payment)
        .filter(
            Payment.gym_id.in_(gym_ids),
            Payment.provider == "razorpay",
            Payment.status.in_(("succeeded", "refunded")),
        )
        .all()
    )
    payment_ids = [cast(str, payment.payment_id) for payment in payment_rows]
    refund_rows = (
        db.query(PaymentRefund.payment_id, func.sum(PaymentRefund.amount_paise))
        .filter(
            PaymentRefund.payment_id.in_(payment_ids),
            PaymentRefund.status == "processed",
        )
        .group_by(PaymentRefund.payment_id)
        .all()
        if payment_ids
        else []
    )
    refunds_by_payment = {payment_id: int(amount or 0) for payment_id, amount in refund_rows}

    referred_payment_ids: set[str] = set()
    referral_discount_paise = 0
    referral_refunds_paise = 0
    for payment in payment_rows:
        metadata: dict[str, Any] = (
            payment.payment_metadata
            if isinstance(payment.payment_metadata, dict)
            else {}
        )
        offer_id = metadata.get("offer_id")
        campaign_id = offer_to_campaign.get(offer_id)
        payment_id = cast(str, payment.payment_id)
        amount_paise = int(Decimal(cast(Decimal, payment.amount)) * 100)
        refunded_paise = refunds_by_payment.get(payment_id, 0)
        if campaign_id:
            row = metrics[campaign_id]
            row["captured_payments"] += 1
            row["gross_collected_paise"] += amount_paise
            row["discount_paise"] += int(metadata.get("discount_paise") or 0)
            row["refunds_paise"] += refunded_paise
        if metadata.get("referral_attribution_id"):
            referred_payment_ids.add(payment_id)
            referral_discount_paise += int(metadata.get("referral_discount_paise") or 0)
            referral_refunds_paise += refunded_paise

    referrals = (
        db.query(GymReferralAttribution)
        .filter(GymReferralAttribution.gym_id.in_(gym_ids))
        .all()
    )
    ledger_totals = (
        db.query(
            GymReferralCreditLedger.entry_type,
            func.sum(GymReferralCreditLedger.amount_delta_paise),
        )
        .filter(GymReferralCreditLedger.gym_id.in_(gym_ids))
        .group_by(GymReferralCreditLedger.entry_type)
        .all()
    )
    ledger_by_type = {entry_type: int(amount or 0) for entry_type, amount in ledger_totals}
    referrals_summary = {
        "attributions": len(referrals),
        "qualified_referrals": sum(bool(item.qualified_payment_id) for item in referrals),
        "referred_payments": len(referred_payment_ids),
        "invitee_discount_paise": referral_discount_paise,
        "earned_credit_paise": max(0, ledger_by_type.get("earned", 0)),
        "reversed_credit_paise": abs(min(0, ledger_by_type.get("earned_reversed", 0))),
        "credit_balance_paise": sum(ledger_by_type.values()),
        "refunds_paise": referral_refunds_paise,
    }
    campaign_rows = []
    for campaign in campaigns:
        row = metrics[campaign.campaign_id]
        campaign_rows.append(
            {
                "campaign_id": campaign.campaign_id,
                "campaign_name": campaign.name,
                "gym_id": campaign.gym_id,
                "gym_name": gym_names.get(campaign.gym_id),
                "offers": row["offers"],
                "redeemed_offers": row["redeemed_offers"],
                "captured_payments": row["captured_payments"],
                "gross_collected_paise": row["gross_collected_paise"],
                "discount_paise": row["discount_paise"],
                "refunds_paise": row["refunds_paise"],
                "net_collected_paise": row["gross_collected_paise"] - row["refunds_paise"],
            }
        )
    return {"campaigns": campaign_rows, "referrals": referrals_summary}
