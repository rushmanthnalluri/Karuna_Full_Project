"""Status machines ported 1:1 from the Spring Boot backend.

Java sources:
  com.karuna.service.RescueCaseStatusMachine
  com.karuna.service.AdoptionStatusMachine
  com.karuna.service.DonationStatusMachine

Statuses are stored lowercase in this backend but the transition graph is
identical to the Java enums. Helpers accept any case.
"""

from typing import Dict, FrozenSet, List

CASE_TRANSITIONS: Dict[str, List[str]] = {
    "reported": ["assigned", "cancelled"],
    "assigned": ["collected", "cancelled"],
    "collected": ["at_clinic", "cancelled"],
    "at_clinic": ["in_treatment", "cancelled"],
    "in_treatment": ["discharged", "cancelled"],
    "discharged": ["adopted", "released", "cancelled"],
    "adopted": [],
    "released": [],
    "cancelled": [],
}

ADOPTION_TRANSITIONS: Dict[str, List[str]] = {
    "submitted": ["under_review", "withdrawn"],
    "under_review": ["approved", "rejected", "withdrawn"],
    "approved": ["completed"],
    "rejected": [],
    "completed": [],
    "withdrawn": [],
}

DONATION_TRANSITIONS: Dict[str, List[str]] = {
    "pending": ["processing", "failed", "cancelled"],
    "processing": ["completed", "failed", "cancelled"],
    "completed": [],
    "failed": ["processing"],
    "cancelled": [],
}


def _norm(value: str) -> str:
    return (value or "").strip().lower()


def can_transition(table: Dict[str, List[str]], frm: str, to: str) -> bool:
    if not frm or not to:
        return False
    return _norm(to) in table.get(_norm(frm), [])


def validate(table: Dict[str, List[str]], entity: str, frm: str, to: str) -> None:
    if not can_transition(table, frm, to):
        raise ValueError(
            f"Cannot transition {entity} from {(frm or '?').upper()} to {(to or '?').upper()}"
        )


def allowed_targets(table: Dict[str, List[str]], frm: str) -> FrozenSet[str]:
    return frozenset(table.get(_norm(frm), []))


# Entity-specific helpers -----------------------------------------------------

def case_can_transition(frm: str, to: str) -> bool:
    return can_transition(CASE_TRANSITIONS, frm, to)


def validate_case_transition(frm: str, to: str) -> None:
    validate(CASE_TRANSITIONS, "rescue case", frm, to)


def adoption_can_transition(frm: str, to: str) -> bool:
    return can_transition(ADOPTION_TRANSITIONS, frm, to)


def validate_adoption_transition(frm: str, to: str) -> None:
    validate(ADOPTION_TRANSITIONS, "adoption application", frm, to)


def donation_can_transition(frm: str, to: str) -> bool:
    return can_transition(DONATION_TRANSITIONS, frm, to)


def validate_donation_transition(frm: str, to: str) -> None:
    validate(DONATION_TRANSITIONS, "donation", frm, to)
