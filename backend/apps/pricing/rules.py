"""Reads platform fee configuration from settings and returns domain FeeRule objects."""
from typing import Optional

from django.conf import settings

from apps.common.fees import FeeKind, FeeRule


def service_fee_rule() -> Optional[FeeRule]:
    config = getattr(settings, "TRAVIO_FEES", {}).get("SERVICE_FEE")
    if not config:
        return None
    return FeeRule("service-fee", FeeKind(config["kind"]), config["value"])


def payment_fee_rule(method: Optional[str]) -> Optional[FeeRule]:
    """Fee for a payment method (e.g. "CARD"), configured as TRAVIO_FEES["PAYMENT_FEE_CARD"]."""
    if not method:
        return None
    config = getattr(settings, "TRAVIO_FEES", {}).get(f"PAYMENT_FEE_{method}")
    if not config:
        return None
    return FeeRule(f"payment-fee-{method.lower()}", FeeKind(config["kind"]), config["value"])
