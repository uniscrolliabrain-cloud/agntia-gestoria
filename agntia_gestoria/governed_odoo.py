"""Nominated Odoo jobs and scoped evidence. No remote publication or classification approval."""
import uuid
from fastapi import HTTPException
from pydantic import ValidationError
from .integrations import policy
from .integrations.contracts import PreviewRequest, ImportRequest
from .integrations.odoo.adapter import Adapter
from .storage import digest, identifier

OPERATIONS = ("odoo-import-preview", "odoo-import")

def enqueue(app, actor, cid, tenant, operation, key, payload):
    if policy.tenant_for(actor,cid)!=tenant or operation not in OPERATIONS:
        raise HTTPException(403,"Governed Odoo scope required")
    if not isinstance(payload,dict) or "idempotency_key" in payload:
        raise HTTPException(422,"Invalid import payload")
    try:
        if operation=="odoo-import-preview":
            model=PreviewRequest.model_validate(payload)
            op="preview"
        else:
            model=ImportRequest.model_validate({**payload,"idempotency_key":key})
            op="import"
    except ValidationError:
        raise HTTPException(422,"Invalid import payload") from None
    adapter=Adapter(app.state.db,getattr(app.state,"odoo_client_factory",None))
    result=adapter.enqueue(actor,cid,op,model.model_dump(mode="json",exclude={"idempotency_key"}),key,str(uuid.uuid4()))
    return {"company_id":cid,"tenant_id":tenant,"operation":operation,
            "job_id":result["job_id"],"state":result["state"],
            "official_filing":False,"journal_posting":False,"invoice_issuance":False}

def read_job(app,actor,cid,tenant,job_id):
    identifier(job_id)
    if policy.tenant_for(actor,cid)!=tenant:
        raise HTTPException(404,"Job not found")
    adapter=Adapter(app.state.db,getattr(app.state,"odoo_client_factory",None))
    job=adapter.job(actor,cid,job_id)
    if job["company_id"]!=cid or job["tenant_id"]!=tenant or job["id"]!=job_id:
        raise HTTPException(502,"Job scope mismatch")
    return job

def classification_queue(app,actor,cid,tenant):
    if policy.tenant_for(actor,cid)!=tenant:
        raise HTTPException(404,"Company not found")
    adapter=Adapter(app.state.db,getattr(app.state,"odoo_client_factory",None))
    connection,_=adapter.scope(actor,cid,"conflicts.read",ready=False)
    with app.state.db.connection() as c:
        records=app.state.db.list(c,cid,"tax_record")
    return {"company_id":cid,"tenant_id":tenant,"connection_id":connection["id"],
            "records":[{"id":r["id"],"revision":r["revision"],"document_ids":r.get("document_ids",[]),
                        "source_hash":r["provenance"].get("source_hash"),
                        "source_state":r["provenance"].get("source_state"),
                        "review_required":True}
                       for r in records if r.get("status")=="unverified"
                       and r.get("provenance",{}).get("connection_id")==connection["id"]]}
