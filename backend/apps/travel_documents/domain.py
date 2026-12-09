"""Travel-document checks (pure Python).

IMPORTANT: results are INFORMATIONAL ONLY. They are produced from a SIMULATED
requirements dataset and are not an official government decision. Every
result carries both statements so the UI cannot omit them.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional, Sequence

INFORMATIONAL_DISCLAIMER = (
    "This check is informational only and is not an official government decision. "
    "Always confirm entry requirements with the relevant embassy or authority."
)
SIMULATED_DATASET_LABEL = "Simulated requirements dataset - not real visa or entry rules."


class DocumentType(str, Enum):
    PASSPORT = "PASSPORT"
    VISA = "VISA"
    NATIONAL_ID = "NATIONAL_ID"
    RESIDENCE_PERMIT = "RESIDENCE_PERMIT"
    VACCINATION_CERTIFICATE = "VACCINATION_CERTIFICATE"


class VerificationStatus(str, Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class FindingStatus(str, Enum):
    OK = "OK"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    EXPIRES_TOO_SOON = "EXPIRES_TOO_SOON"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    MISSING = "MISSING"


_RANK = {FindingStatus.OK: 0, FindingStatus.PENDING_VERIFICATION: 1, FindingStatus.EXPIRES_TOO_SOON: 2,
         FindingStatus.EXPIRED: 3, FindingStatus.REJECTED: 4, FindingStatus.MISSING: 5}
_ISSUES = {FindingStatus.EXPIRES_TOO_SOON, FindingStatus.EXPIRED, FindingStatus.REJECTED, FindingStatus.MISSING}


@dataclass(frozen=True)
class Requirement:
    document_type: DocumentType
    min_validity_months_after_travel: int = 0
    how_to_obtain: str = ""


@dataclass(frozen=True)
class HeldDocument:
    document_type: DocumentType
    expiry_date: date
    verification_status: VerificationStatus


@dataclass(frozen=True)
class Finding:
    requirement: Requirement
    status: FindingStatus
    message: str
    document_expiry: Optional[date] = None
    required_valid_until: Optional[date] = None


@dataclass(frozen=True)
class CheckResult:
    findings: tuple
    disclaimer: str = INFORMATIONAL_DISCLAIMER
    dataset_label: str = SIMULATED_DATASET_LABEL

    @property
    def issues(self) -> tuple:
        return tuple(f for f in self.findings if f.status in _ISSUES)

    @property
    def has_issues(self) -> bool:
        return bool(self.issues)


def add_months(value: date, months: int) -> date:
    year_offset, month_index = divmod(value.month - 1 + months, 12)
    year, month = value.year + year_offset, month_index + 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def _label(document_type: DocumentType) -> str:
    return document_type.value.replace("_", " ").lower()


def _evaluate_one(requirement: Requirement, held: HeldDocument, today: date, required_until: date) -> Finding:
    label = _label(requirement.document_type)
    if held.expiry_date < today:
        return Finding(requirement, FindingStatus.EXPIRED,
                       f"Your {label} expired on {held.expiry_date.isoformat()}. {requirement.how_to_obtain}".strip(),
                       held.expiry_date, required_until)
    if held.expiry_date < required_until:
        return Finding(requirement, FindingStatus.EXPIRES_TOO_SOON,
                       f"Your {label} expires on {held.expiry_date.isoformat()} but this trip needs it valid "
                       f"until {required_until.isoformat()}. {requirement.how_to_obtain}".strip(),
                       held.expiry_date, required_until)
    if held.verification_status is not VerificationStatus.VERIFIED:
        return Finding(requirement, FindingStatus.PENDING_VERIFICATION,
                       f"Your {label} is uploaded and waiting for manual verification.",
                       held.expiry_date, required_until)
    return Finding(requirement, FindingStatus.OK, f"Your {label} looks valid for this trip.",
                   held.expiry_date, required_until)


def evaluate_documents(requirements: Sequence[Requirement], held_documents: Sequence[HeldDocument], *,
                       last_travel_date: date, today: date) -> CheckResult:
    findings = []
    for requirement in requirements:
        required_until = add_months(last_travel_date, requirement.min_validity_months_after_travel)
        candidates = [d for d in held_documents if d.document_type is requirement.document_type]
        usable = [d for d in candidates if d.verification_status is not VerificationStatus.REJECTED]
        if usable:
            best = min((_evaluate_one(requirement, d, today, required_until) for d in usable),
                       key=lambda f: _RANK[f.status])
            findings.append(best)
        elif candidates:
            findings.append(Finding(requirement, FindingStatus.REJECTED,
                                    f"Your uploaded {_label(requirement.document_type)} was rejected. "
                                    f"Upload a corrected copy. {requirement.how_to_obtain}".strip(),
                                    required_valid_until=required_until))
        else:
            findings.append(Finding(requirement, FindingStatus.MISSING,
                                    f"A {_label(requirement.document_type)} is required for this trip. "
                                    f"{requirement.how_to_obtain}".strip(),
                                    required_valid_until=required_until))
    return CheckResult(findings=tuple(findings))
