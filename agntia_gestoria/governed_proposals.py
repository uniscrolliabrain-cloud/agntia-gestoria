"""Durable internal proposals; no publication, filing, posting or approval authority."""
from fastapi import HTTPException
from pydantic import ValidationError

from .auth import company_access, require_role
from .models import InvoiceDraft, JournalDraft, invoice_totals
from .tax import Preparation
from . import governed_classification, governed_materialization, governed_fiscal_snapshot
from .storage import digest, identifier, now, uid

OPERATIONS = {
    "invoice-draft": InvoiceDraft,
    "journal-draft": JournalDraft,
    "tax-preparation": Preparation,
    "record-classification": governed_classification.ClassificationProposal,
}


def propose(db, actor, company_id, operation, operation_key, payload):
    """Called by a trusted service boundary only; not an HTTP endpoint.

    One immutable proposal per company, actor and operation key.
    A proposal does not create an invoice, journal entry or fiscal calculation.
    """
    identifier(company_id)
    company_access(actor, company_id)
    require_role(actor, "agent")
    if tuple(actor.companies) != (company_id,):
        raise HTTPException(403, "Single-company agent credential required")
    if operation not in OPERATIONS:
        raise HTTPException(422, "Unknown proposal operation")
    if not isinstance(operation_key, str) or not 1 <= len(operation_key) <= 200 or not operation_key.strip():
        raise HTTPException(422, "Invalid operation key")
    try:
        model = OPERATIONS[operation].model_validate(payload)
    except ValidationError:
        raise HTTPException(422, "Invalid proposal input") from None
    normalized = model.model_dump(mode="json")
    request_hash = digest({"operation": operation, "input": normalized})
    key = "governed-proposal:" + digest({"actor": actor.id, "key": operation_key})
    with db.transaction() as connection:
        company = db.company(connection, company_id)
        row = connection.execute(
            "SELECT id,kind FROM objects WHERE company_id=? AND unique_key=?",
            (company_id, key),
        ).fetchone()
        if row:
            if row["kind"] != "governed_proposal":
                raise HTTPException(409, "Operation key conflict")
            existing = db.get(connection, company_id, row["id"], "governed_proposal")
            if existing["request_hash"] != request_hash:
                raise HTTPException(409, "Operation key reused with different input")
            return existing
        if operation == "journal-draft":
            for did in model.document_ids:
                db.get(connection, company_id, did, "document")
        if operation == "tax-preparation" and model.model == "100" and company["legal_form"] != "autonomo":
            raise HTTPException(422, "Personal income tax requires an individual profile")
        preview = {"review_required": True, "official_filing": False,
                   "invoice_issuance": False, "journal_posting": False}
        if operation == "invoice-draft":
            preview["totals"] = invoice_totals(model)
            preview["notice"] = "Arithmetic preview; tax rates are not legally validated."
        elif operation == "journal-draft":
            preview["documents"] = governed_materialization.document_evidence(db,connection,company_id,model.document_ids)
            preview["balanced"] = True
            preview["notice"] = "Balanced proposal; account classification is not validated."
        elif operation == "record-classification":
            preview["evidence"] = governed_classification.snapshot(db,connection,company_id,model)
            preview["notice"] = "Suggested classification only; no deduction, posting or record mutation authorized."
        else:
            preview["snapshot"] = governed_fiscal_snapshot.snapshot(db,connection,company_id,model)
            preview["notice"] = "Preparation request only; no official boxes or tax result."
        proposal = {
            "id": uid(), "company_id": company_id, "operation": operation,
            "created_by": actor.id, "created_at": now(),
            "company_revision": company["revision"], "request_hash": request_hash,
            "input": normalized, "preview": preview, "status": "pending_human_review",
        }
        db.put(connection, company_id, "governed_proposal", proposal, key)
        db.audit(connection, company_id, actor, "governed_proposal.created", proposal["id"], proposal)
        return proposal
