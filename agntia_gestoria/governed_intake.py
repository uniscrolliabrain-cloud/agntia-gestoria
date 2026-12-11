"""Professional resolution of document intake. Creates unverified economic records only."""
from typing import Literal
from fastapi import HTTPException
from pydantic import Field, ValidationError
from .auth import company_access, require_role
from .models import Model, money
from .governed_capture import ExtractedInvoice
from .tax import TaxRecord
from .storage import digest, now, uid, identifier

class Resolution(Model):
    content_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["accept","reject"]
    notes: str = Field(min_length=5,max_length=3000)
    corrected: ExtractedInvoice | None = None

def queue(db,actor,cid):
    company_access(actor,cid)
    require_role(actor,"owner","reviewer")
    with db.connection() as c:
        db.company(c,cid)
        return [{**item,"content_digest":digest(item)} for item in db.list(c,cid,"document_intake")]

def resolve(db,actor,cid,oid,payload):
    identifier(cid);identifier(oid)
    company_access(actor,cid)
    require_role(actor,"owner","reviewer")
    try:
        body=Resolution.model_validate(payload)
    except ValidationError:
        raise HTTPException(422,"Invalid intake resolution") from None
    if not body.notes.strip() or (body.decision=="reject" and body.corrected is not None):
        raise HTTPException(422,"Invalid resolution")
    request_hash=digest(body.model_dump(mode="json"))
    key="intake-resolution:"+oid
    with db.transaction() as c:
        db.company(c,cid)
        item=db.get(c,cid,oid,"document_intake")
        old=c.execute("SELECT id FROM objects WHERE company_id=? AND unique_key=?",(cid,key)).fetchone()
        if old:
            receipt=db.get(c,cid,old["id"],"intake_resolution")
            if receipt["request_hash"]!=request_hash:
                raise HTTPException(409,"Intake already resolved")
            return receipt
        if item["status"]!="pending_human_review" or digest(item)!=body.content_digest:
            raise HTTPException(409,"Intake changed")
        doc=db.get(c,cid,item["document_id"],"document")
        if doc.get("sha256")!=item["sha256"]:
            raise HTTPException(409,"Document evidence changed")
        record_id=None
        if body.decision=="accept":
            extracted=body.corrected or (ExtractedInvoice.model_validate(item["extracted"]) if item["extracted"] else None)
            if extracted is None or money(extracted.base+extracted.tax-extracted.withholding)!=extracted.total:
                raise HTTPException(422,"Resolve missing extraction or arithmetic mismatch")
            # Deliberately do not infer VAT regime, rates, deductibility or supplier identity.
            # A matching supplier name and invoice number is only a duplicate warning.
            identity=digest({"supplier":extracted.supplier.strip().casefold(),
                             "number":extracted.invoice_number.strip().casefold()})
            if c.execute("SELECT 1 FROM objects WHERE company_id=? AND unique_key=?",(cid,"intake-invoice:"+identity)).fetchone():
                raise HTTPException(409,"Possible duplicate invoice; reconcile manually")
            record=TaxRecord(external_id="intake:"+oid,operation_date=extracted.operation_date,
                kind="expense",description="Factura recibida "+extracted.invoice_number,
                tax_kind="other",base_amount=extracted.base,tax_amount=extracted.tax,
                withholding_amount=extracted.withholding,document_ids=[doc["id"]],
                counterparty=extracted.supplier,classification_notes="Pending fiscal classification")
            record_id=uid()
            stored={**record.model_dump(mode="json"),"id":record_id,"company_id":cid,
                    "revision":0,"status":"unverified","created_at":now(),"created_by":actor.id,
                    "provenance":{"intake_id":oid,"source_hash":item["sha256"],"source_state":"document_unverified"}}
            db.put(c,cid,"tax_record",stored,"tax-record:"+record.external_id)
            db.put(c,cid,"intake_invoice_identity",{"id":uid(),"company_id":cid,"record_id":record_id},"intake-invoice:"+identity)
            db.audit(c,cid,actor,"tax_record.created_from_intake",record_id,stored)
        receipt={"id":uid(),"company_id":cid,"intake_id":oid,"record_id":record_id,
                 "request_hash":request_hash,"reviewed_digest":body.content_digest,"reviewer_id":actor.id,
                 "decision":body.decision,"notes":body.notes,"created_at":now(),
                 "official_filing":False,"deduction_validated":False}
        item={**item,"status":"accepted_unverified" if record_id else "rejected","resolution_id":receipt["id"]}
        db.put(c,cid,"document_intake",item)
        db.put(c,cid,"intake_resolution",receipt,key)
        db.audit(c,cid,actor,"document_intake.resolved",oid,receipt)
        return receipt
