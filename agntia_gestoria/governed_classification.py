"""Deterministic evidence checks for human-reviewed classification proposals."""
from decimal import Decimal
from typing import Literal
from fastapi import HTTPException
from pydantic import Field
from .models import Model
from .tax import TaxRecord
from .storage import digest
from .integrations.contracts import HexId

class ClassificationProposal(Model):
    record_id: HexId
    expected_revision: int = Field(ge=0)
    expected_source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    document_ids: list[HexId] = Field(min_length=1,max_length=100)
    tax_kind: Literal["iva","igic","ipsi","none","other"]
    category: Literal["ordinary","asset","payroll","rent","agricultural","other"]
    vat_treatment: Literal["domestic_current","investment","intra_eu","import","cash","exempt","other"]
    tax_rate: Decimal | None = None
    deductible_tax_amount: Decimal | None = None
    deductible_irpf_amount: Decimal | None = None
    suggested_account: str = Field(default="",max_length=32)
    rationale: str = Field(min_length=5,max_length=3000)

def snapshot(db,c,cid,model):
    record=db.get(c,cid,model.record_id,"tax_record")
    provenance=record.get("provenance",{})
    if record.get("status")!="unverified" or record.get("revision")!=model.expected_revision or provenance.get("source_hash")!=model.expected_source_hash:
        raise HTTPException(409,"Record changed or not eligible for proposal")
    if len(set(model.document_ids))!=len(model.document_ids):
        raise HTTPException(422,"Duplicate evidence")
    documents=[]
    for did in model.document_ids:
        doc=db.get(c,cid,did,"document")
        if not doc.get("sha256"):
            raise HTTPException(422,"Original document hash required")
        documents.append({"id":did,"digest":digest(doc)})
    # Check proposed values against the existing tax-record model, not an LLM.
    candidate={k:record[k] for k in TaxRecord.model_fields if k in record}
    for key in ("tax_kind","category","vat_treatment","tax_rate","deductible_tax_amount","deductible_irpf_amount","document_ids"):
        candidate[key]=getattr(model,key)
    from pydantic import ValidationError
    try:
        TaxRecord.model_validate(candidate)
    except ValidationError:
        raise HTTPException(422,"Invalid proposed fiscal classification") from None
    return {"record_id":model.record_id,"record_digest":digest(record),
            "documents":documents,"source_state":provenance.get("source_state"),
            "source_hash":model.expected_source_hash}

def current(db,c,cid,proposal):
    if proposal.get("operation")!="record-classification":
        return True
    try:
        model=ClassificationProposal.model_validate(proposal["input"])
        return snapshot(db,c,cid,model)==proposal["preview"]["evidence"]
    except (HTTPException,FileNotFoundError,ValueError,KeyError):
        return False
