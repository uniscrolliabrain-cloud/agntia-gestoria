"""F0-01: assemble a review inventory from supplied evidence, never contact providers."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, model_validator
from .procedural import Ref, Amount, Currency, FiscalBrief, prepare_fiscal_brief

Channel = Literal["email", "whatsapp", "drive", "calendar", "billing", "advisor"]
Requirement = Literal["census", "social_security", "territory", "contract_invoice", "privacy"]
CHANNELS = ("email", "whatsapp", "drive", "calendar", "billing", "advisor")
REQUIREMENTS = ("census", "social_security", "territory", "contract_invoice", "privacy")

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Access(Strict):
    channel: Channel
    account_ref: Ref | None = None
    status: Literal["unknown", "historical", "blocked", "observed"] = "unknown"
    evidence_ref: Ref | None = None
    operation_ref: Ref | None = None
    permission_ref: Ref | None = None
    plan: Ref | None = None
    amount: Amount | None = None
    currency: Currency | None = None
    period: Ref | None = None
    cost_evidence_ref: Ref | None = None

    @model_validator(mode="after")
    def check_evidence(self):
        if self.status == "observed" and not all((self.account_ref, self.evidence_ref, self.operation_ref, self.permission_ref)):
            raise ValueError("ACCESS_EVIDENCE_REQUIRED")
        cost = (self.amount, self.currency, self.period, self.cost_evidence_ref)
        if any(v is not None for v in cost) and not all(v is not None for v in cost):
            raise ValueError("COMPLETE_COST_EVIDENCE_REQUIRED")
        return self

class Review(Strict):
    requirement: Requirement
    status: Literal["unknown", "blocked", "reviewed"] = "unknown"
    evidence_ref: Ref | None = None
    reviewer_ref: Ref | None = None
    @model_validator(mode="after")
    def check_review(self):
        if self.status == "reviewed" and not (self.evidence_ref and self.reviewer_ref):
            raise ValueError("REVIEW_EVIDENCE_REQUIRED")
        return self

class InventoryInput(Strict):
    fiscal: FiscalBrief
    source_refs: list[Ref]
    owner_ref: Ref
    advisor_ref: Ref | None = None
    accesses: list[Access]
    reviews: list[Review]

ACCESS_ACTIONS = {
    "email": "confirm account and authorized own message read",
    "whatsapp": "confirm number and authorized inbound receipt",
    "drive": "confirm own file metadata and revision",
    "calendar": "confirm own calendar event and timezone",
    "billing": "confirm provider, company and authorized read",
    "advisor": "confirm existing advisor relationship and contact channel",
}
REVIEW_ACTIONS = {
    "census": "review census and activity with competent advisor",
    "social_security": "review applicable social security situation",
    "territory": "confirm territory and tax treatment",
    "contract_invoice": "review contracting and invoicing prerequisites",
    "privacy": "review privacy and communication permissions",
}

def prepare_operating_inventory(raw):
    x = InventoryInput.model_validate(raw)
    if not x.source_refs or len(set(x.source_refs)) != len(x.source_refs):
        raise ValueError("UNIQUE_SOURCE_REFS_REQUIRED")
    access = {a.channel: a for a in x.accesses}
    reviews = {v.requirement: v for v in x.reviews}
    if len(access) != len(x.accesses) or len(reviews) != len(x.reviews):
        raise ValueError("DUPLICATE_INVENTORY_ITEM")
    fiscal = prepare_fiscal_brief(x.fiscal.model_dump())
    rows = []
    for channel in CHANNELS:
        a = access.get(channel, Access(channel=channel))
        rows.append(dict(**a.model_dump(), owner_ref=x.owner_ref,
                         next_action=("review cost and plan" if a.status == "observed" and (a.amount is None or not a.plan)
                                      else "review continued access" if a.status == "observed" else ACCESS_ACTIONS[channel]),
                         cost_state="unknown" if a.amount is None else "reported_with_evidence"))
    requirements = []
    for key in REQUIREMENTS:
        v = reviews.get(key, Review(requirement=key))
        requirements.append(dict(**v.model_dump(), owner_ref=x.owner_ref,
                                 advisor_ref=x.advisor_ref, priority="before_relevant_effect",
                                 next_action="revalidate review before effect" if v.status == "reviewed" else REVIEW_ACTIONS[key]))
    missing = [a["channel"] for a in rows if a["status"] != "observed" or a["cost_state"] == "unknown" or not a["plan"]]
    pending = [v["requirement"] for v in requirements if v["status"] != "reviewed"]
    return dict(company_ref=x.fiscal.company_ref, period_ref=x.fiscal.period_ref,
                source_refs=x.source_refs, fiscal=fiscal, accesses=rows, requirements=requirements,
                missing_access_or_cost=missing, pending_reviews=pending,
                state="partial" if missing or pending or fiscal["missing"] else "review_required",
                authorizes_contracting=False, authorizes_filing=False, external_effects=False)
