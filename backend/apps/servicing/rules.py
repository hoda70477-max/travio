"""Cancellation policy and fee configuration (SIMULATED policies, read from settings)."""
from typing import Optional

from django.conf import settings

from apps.common.fees import FeeKind, FeeRule

from .domain import CancellationPolicy, PenaltyKind, PenaltyTier


def cancellation_policy(*, refundable: bool) -> CancellationPolicy:
    config = settings.TRAVIO_CANCELLATION_POLICY
    tiers = tuple(PenaltyTier(t["min_hours"], PenaltyKind(t["kind"]), t["value"]) for t in config["tiers"])
    return CancellationPolicy(tiers=tiers, refundable=refundable, is_simulated=config.get("is_simulated", True))


def platform_fee_rule() -> Optional[FeeRule]:
    config = getattr(settings, "TRAVIO_FEES", {}).get("PLATFORM_CANCELLATION_FEE")
    return FeeRule("platform-cancellation-fee", FeeKind(config["kind"]), config["value"]) if config else None
