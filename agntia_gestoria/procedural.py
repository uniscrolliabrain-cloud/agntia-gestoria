"""Offline reconciliation proposals, never accounting postings."""
from decimal import Decimal
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, StringConstraints

Ref = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
Amount = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,15})(\.[0-9]{1,2})?$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]

class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ref: Ref
    amount: Amount
    currency: Currency
    direction: Literal["receipt", "payment"]
    evidence_ref: Ref

class ReconciliationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected: Entry
    observed: Entry

def prepare_reconciliation(raw):
    x = ReconciliationInput.model_validate(raw)
    a, b = x.expected, x.observed
    if a.currency != b.currency or a.direction != b.direction:
        raise ValueError("INCOMPATIBLE_ENTRIES")
    if a.ref == b.ref or a.evidence_ref == b.evidence_ref:
        raise ValueError("INDEPENDENT_EVIDENCE_REQUIRED")
    delta = Decimal(b.amount) - Decimal(a.amount)
    return {"expected_ref": a.ref, "observed_ref": b.ref,
            "currency": a.currency, "difference": str(delta),
            "state": "amount_match_candidate" if delta == 0 else "difference_review",
            "phase": "recommendation" if delta == 0 else "blocked_explanation",
            "external_effects": False}

class FiscalBrief(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    company_ref: Ref
    period_ref: Ref
    territory: Literal["common", "canarias", "foral", "other", "unknown"]
    profile_ref: Ref | None = None
    document_refs: list[Ref]

def prepare_fiscal_brief(raw):
    x = FiscalBrief.model_validate(raw)
    missing = []
    if x.territory == "unknown": missing.append("territory")
    if not x.profile_ref: missing.append("profile")
    if not x.document_refs: missing.append("documents")
    if len(set(x.document_refs)) != len(x.document_refs):
        raise ValueError("DUPLICATE_DOCUMENT")
    return {"company_ref": x.company_ref, "period_ref": x.period_ref,
            "territory": x.territory, "missing": missing,
            "state": "incomplete" if missing else "review_required",
            "phase": "parameter_request" if missing else "recommendation",
            "authorizes_filing": False}
