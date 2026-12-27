"""Capture connector evidence references and extracted invoice candidates, never fiscal facts."""
from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import HTTPException
from pydantic import Field, ValidationError
from .models import Model, money
from .auth import company_access, require_role
from .integrations.contracts import HexId
from .storage import digest, uid, now

class ExtractedInvoice(Model):
    supplier: str = Field(min_length=1,max_length=200)
    invoice_number: str = Field(min_length=1,max_length=100)
    operation_date: date
    currency: Literal["EUR"]
    base: Decimal = Field(ge=0,le=1000000000,decimal_places=2)
    tax: Decimal = Field(ge=0,le=1000000000,decimal_places=2)
    withholding: Decimal = Field(default=Decimal("0"),ge=0,le=1000000000,decimal_places=2)
    total: Decimal = Field(ge=0,le=2000000000,decimal_places=2)

class Capture(Model):
    channel: Literal["gmail","whatsapp","drive","manual","odoo"]
    source_ref: str = Field(min_length=1,max_length=300)
    document_id: HexId
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    extracted: ExtractedInvoice | None = None

def capture(db,actor,cid,key,payload):
    company_access(actor,cid)
    require_role(actor,"agent")
    if tuple(actor.companies)!=(cid,):
        raise HTTPException(403,"Single company required")
    try:
        model=Capture.model_validate(payload)
    except ValidationError:
        raise HTTPException(422,"Invalid capture") from None
    data=model.model_dump(mode="json")
    request_hash=digest(data)
    operation_key="document-capture:"+digest({"actor":actor.id,"key":key})
    source_key="document-source:"+digest({"channel":model.channel,"source_ref":model.source_ref})
    with db.transaction() as c:
        db.company(c,cid)
        doc=db.get(c,cid,model.document_id,"document")
        if doc.get("sha256")!=model.expected_sha256:
            raise HTTPException(409,"Document hash mismatch")
        def lookup(k):
            row=c.execute("SELECT id FROM objects WHERE company_id=? AND unique_key=?",(cid,k)).fetchone()
            return db.get(c,cid,row["id"],"capture_receipt") if row else None
        old=lookup(operation_key)
        if old:
            if old["request_hash"]!=request_hash:
                raise HTTPException(409,"Capture key conflict")
            return old
        source=c.execute("SELECT id FROM objects WHERE company_id=? AND unique_key=?",(cid,source_key)).fetchone()
        if source:
            existing=db.get(c,cid,source["id"],"document_source")
            if existing["request_hash"]!=request_hash:
                raise HTTPException(409,"Source changed; review required")
            intake=db.get(c,cid,existing["intake_id"],"document_intake")
        else:
            content_key="document-intake:"+model.expected_sha256
            row=c.execute("SELECT id FROM objects WHERE company_id=? AND unique_key=?",(cid,content_key)).fetchone()
            if row:
                intake=db.get(c,cid,row["id"],"document_intake")
                if intake["extracted"]!=data["extracted"]:
                    raise HTTPException(409,"Duplicate content with different extraction")
            else:
                warnings=[]
                if model.extracted:
                    v=model.extracted
                    if money(v.base+v.tax-v.withholding)!=v.total:
                        warnings.append("amount_mismatch")
                else:
                    warnings.append("extraction_missing")
                intake={"id":uid(),"company_id":cid,"document_id":model.document_id,
                        "sha256":model.expected_sha256,"extracted":data["extracted"],
                        "warnings":warnings,"status":"pending_human_review","created_at":now(),
                        "content_untrusted":True}
                db.put(c,cid,"document_intake",intake,content_key)
                db.audit(c,cid,actor,"document_intake.created",intake["id"],intake)
            link={"id":uid(),"company_id":cid,"intake_id":intake["id"],"request_hash":request_hash,
                  "channel":model.channel,"source_ref":model.source_ref,"document_id":model.document_id}
            db.put(c,cid,"document_source",link,source_key)
        receipt={"id":uid(),"company_id":cid,"operation":"document-capture","intake_id":intake["id"],
                 "request_hash":request_hash,"status":"pending_human_review",
                 "official_filing":False,"invoice_issuance":False,"journal_posting":False}
        db.put(c,cid,"capture_receipt",receipt,operation_key)
        db.audit(c,cid,actor,"document_capture.received",receipt["id"],receipt)
        return receipt
