"""Materialize reviewed internal drafts atomically; never post or issue."""
from fastapi import HTTPException
from .auth import company_access, require_role
from .models import InvoiceDraft, JournalDraft, invoice_totals
from .storage import digest, identifier, now, uid
from . import governed_classification, governed_fiscal_snapshot

SUPPORTED={"invoice-draft","journal-draft","tax-preparation","record-classification"}

def document_evidence(db,c,cid,ids):
    return [{"id":did,"digest":digest(db.get(c,cid,did,"document"))} for did in ids]

def evidence_current(db,c,cid,p):
    if not governed_fiscal_snapshot.current(db,c,cid,p) or not governed_classification.current(db,c,cid,p):
        return False
    if p["operation"]!="journal-draft":
        return True
    try:
        return p["preview"]["documents"]==document_evidence(db,c,cid,p["input"]["document_ids"])
    except (KeyError,FileNotFoundError,ValueError):
        return False

def materialize(db,actor,cid,oid,reviewed_digest):
    identifier(cid);identifier(oid)
    company_access(actor,cid)
    require_role(actor,"owner","reviewer")
    with db.transaction() as c:
        company=db.company(c,cid)
        p=db.get(c,cid,oid,"governed_proposal")
        key="governed-materialization:"+oid
        old=c.execute("SELECT id,kind FROM objects WHERE company_id=? AND unique_key=?",(cid,key)).fetchone()
        if old:
            if old["kind"]!="governed_receipt":
                raise HTTPException(409,"Receipt key conflict")
            receipt=db.get(c,cid,old["id"],"governed_receipt")
            if receipt["reviewed_digest"]!=reviewed_digest:
                raise HTTPException(409,"Reviewed content mismatch")
            return receipt
        if p["operation"] not in SUPPORTED:
            raise HTTPException(422,"Operation not supported for materialization")
        review=p.get("review",{})
        if p["status"]!="reviewed_internal" or review.get("decision")!="approve" or not review.get("actor_id"):
            raise HTTPException(409,"Approved proposal required")
        if digest(p)!=reviewed_digest or company["revision"]!=p["company_revision"] or not evidence_current(db,c,cid,p):
            raise HTTPException(409,"Proposal or evidence changed")
        original={k:v for k,v in p.items() if k!="review"}
        original["status"]="pending_human_review"
        if digest(original)!=review.get("content_digest"):
            raise HTTPException(409,"Review evidence mismatch")
        if digest({"operation":p["operation"],"input":p["input"]})!=p["request_hash"]:
            raise HTTPException(409,"Request evidence mismatch")
        common={"id":uid(),"company_id":cid,"created_at":now(),"created_by":actor.id,
                "governed_proposal_id":oid,"reviewed_digest":reviewed_digest}
        if p["operation"]=="invoice-draft":
            body=InvoiceDraft.model_validate(p["input"])
            kind="invoice_draft"
            warnings=["Los tipos y retenciones introducidos requieren validación jurídica."]
            if not company.get("nif") or not company.get("address") or not body.customer_nif or not body.customer_address:
                warnings.append("Faltan datos identificativos.")
            if (company.get("tax_territory")=="canarias" and body.tax_kind=="iva") or (company.get("tax_territory")=="common" and body.tax_kind=="igic"):
                warnings.append("Impuesto y territorio requieren revisión por operación.")
            draft={**body.model_dump(mode="json"),**common,"status":"draft_not_issued",
                   "totals":invoice_totals(body),"source_ids":["invoicing","vat","irpf"],
                   "warnings":warnings,"notice":"BORRADOR ECONÓMICO. No emitido, sin número fiscal ni registro SIF."}
        elif p["operation"]=="journal-draft":
            body=JournalDraft.model_validate(p["input"])
            kind="journal_draft"
            draft={**body.model_dump(mode="json"),**common,"status":"draft_not_posted",
                   "source_ids":["pgc","pgc-pymes"],"notice":"Borrador cuadrado; no asiento publicado ni libro oficial."}
        elif p["operation"]=="tax-preparation":
            kind="tax_preparation"
            draft=governed_fiscal_snapshot.draft(db,c,cid,p,common)
        else:
            # Preserve the reviewed classification separately from the fiscal book.
            # Existing professional classification/review workflow remains authoritative.
            kind="classification_draft"
            draft={**common,"status":"classification_not_applied","input":p["input"],
                   "evidence":p["preview"]["evidence"],"reviewer_id":review["actor_id"],
                   "deduction_validated":False,"notice":"Reviewed suggestion; original record unchanged."}
        db.put(c,cid,kind,draft)
        db.audit(c,cid,actor,kind+".created",draft["id"],draft)
        receipt={"id":uid(),"company_id":cid,"proposal_id":oid,"object_id":draft["id"],
                 "object_kind":kind,"object_digest":digest(draft),"reviewed_digest":reviewed_digest,
                 "reviewer_id":review["actor_id"],"materialized_by":actor.id,"created_at":now(),
                 "status":"materialized_internal","official_filing":False,"invoice_issuance":False,"journal_posting":False}
        db.put(c,cid,"governed_receipt",receipt,key)
        db.audit(c,cid,actor,"governed_proposal.materialized",oid,receipt)
        return receipt
