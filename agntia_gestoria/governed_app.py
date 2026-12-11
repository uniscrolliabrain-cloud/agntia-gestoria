"""Opt-in governed HTTP boundary; existing application and fiscal baseline unchanged."""
import hashlib
import hmac
import json
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from .app import create_app
from .auth import Actor, actors, authenticate, company_access, require_role
from .governed_proposals import propose
from . import governed_odoo, governed_classification, governed_materialization, governed_capture, governed_intake
from .storage import digest, identifier, now

def denied():
    raise HTTPException(403, "Governed authority required")

def create_governed_app(data_dir=None):
    app = create_app(data_dir)
    if os.getenv("GESTORIA_GOVERNED_ENABLED") != "true":
        return app
    db = app.state.db
    router = APIRouter(prefix="/api/companies/{cid}/governed")
    def configured_actor(actor):
        matches = [a for _, a in actors() if a.id == actor.id]
        if len(matches) != 1 or matches[0] != actor:
            denied()

    @router.post("/proposals/{operation}")
    async def create(cid: str, operation: str, request: Request, actor: Actor = Depends(authenticate)):
        identifier(cid)
        company_access(actor, cid)
        require_role(actor, "agent")
        configured_actor(actor)
        if tuple(actor.companies) != (cid,) or not request.headers.get("authorization", "").startswith("Bearer "):
            denied()
        raw = await request.body()
        if len(raw) > 1024 * 1024:
            raise HTTPException(413, "Request too large")
        timestamp = request.headers.get("x-agntia-timestamp", "")
        signature = request.headers.get("x-agntia-signature", "")
        try:
            if abs(time.time() - int(timestamp)) > 60:
                denied()
            scope = json.loads(os.getenv("GESTORIA_GOVERNED_BINDINGS_JSON", "{}"))[actor.id]
            secret = scope["signing_key"]
            tenant = request.headers.get("x-agntia-tenant", "")
            host_actor = request.headers.get("x-agntia-actor", "")
            if (not isinstance(secret, str) or len(secret) < 32 or scope["tenant_id"] != tenant
                or scope["company_id"] != cid or host_actor not in scope["actor_ids"]
                or operation not in scope["operations"]):
                denied()
            message = "\n".join([timestamp, "POST", request.url.path, tenant, host_actor,
                                 hashlib.sha256(raw).hexdigest()])
            expected = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature):
                denied()
            body = json.loads(raw)
            if not isinstance(body, dict) or set(body) != {"operation_key", "input"}:
                raise HTTPException(422, "Invalid proposal envelope")
            key = body["operation_key"]
            if not isinstance(key, str) or not 1 <= len(key) <= 200 or not key.strip():
                raise HTTPException(422, "Invalid operation key")
        except (ValueError, KeyError, TypeError):
            denied()
        # Namespace the durable key by host actor, even if a technical credential is shared.
        scoped_key=digest({"tenant":tenant,"actor":host_actor,"key":key})
        if operation == 'document-capture':
            return governed_capture.capture(db,actor,cid,scoped_key,body['input'])
        if operation in governed_odoo.OPERATIONS:
            return governed_odoo.enqueue(app,actor,cid,tenant,operation,scoped_key,body["input"])
        return propose(db, actor, cid, operation, scoped_key, body["input"])

    @router.get("/odoo/jobs/{job_id}")
    def job(cid: str, job_id: str, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"viewer")
        if tuple(actor.companies)!=(cid,):
            denied()
        from .integrations import policy
        return governed_odoo.read_job(app,actor,cid,policy.tenant_for(actor,cid),job_id)

    @router.get("/odoo/classification-queue")
    def classification_queue(cid: str, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"viewer")
        if tuple(actor.companies)!=(cid,):
            denied()
        from .integrations import policy
        return governed_odoo.classification_queue(app,actor,cid,policy.tenant_for(actor,cid))

    @router.get("/proposals")
    def queue(cid: str, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"owner","reviewer")
        with db.connection() as c:
            company = db.company(c,cid)
            return [{**p,"content_digest":digest(p),"stale":p["company_revision"]!=company["revision"] or not governed_classification.current(db,c,cid,p) or not governed_materialization.evidence_current(db,c,cid,p)}
                    for p in db.list(c,cid,"governed_proposal")]

    @router.post("/proposals/{oid}/review")
    async def review(cid: str, oid: str, request: Request, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"owner","reviewer")
        body = await request.json()
        if not isinstance(body,dict) or set(body)!={"content_digest","decision","notes"}:
            raise HTTPException(422,"Invalid review")
        if body["decision"] not in ("approve","reject") or not isinstance(body["notes"],str) or not 1<=len(body["notes"].strip())<=3000:
            raise HTTPException(422,"Invalid review")
        with db.transaction() as c:
            company=db.company(c,cid)
            p=db.get(c,cid,oid,"governed_proposal")
            if p["status"]!="pending_human_review" or digest(p)!=body["content_digest"] or p["company_revision"]!=company["revision"] or not governed_classification.current(db,c,cid,p) or not governed_materialization.evidence_current(db,c,cid,p):
                raise HTTPException(409,"Proposal changed, reviewed or stale")
            p["status"]="reviewed_internal" if body["decision"]=="approve" else "rejected"
            p["review"]={"actor_id":actor.id,"at":now(),"content_digest":body["content_digest"],
                         "decision":body["decision"],"notes":body["notes"]}
            db.put(c,cid,"governed_proposal",p)
            db.audit(c,cid,actor,"governed_proposal.reviewed",oid,p)
            return p

    @router.post("/proposals/{oid}/materialize")
    async def materialize(cid: str, oid: str, request: Request, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"owner","reviewer")
        body=await request.json()
        if not isinstance(body,dict) or set(body)!={"reviewed_digest"} or not isinstance(body["reviewed_digest"],str):
            raise HTTPException(422,"Invalid materialization request")
        return governed_materialization.materialize(db,actor,cid,oid,body["reviewed_digest"])

    @router.get("/document-intake")
    def intake_queue(cid: str, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        return governed_intake.queue(db,actor,cid)

    @router.post("/document-intake/{oid}/resolve")
    async def intake_resolve(cid: str, oid: str, request: Request, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        return governed_intake.resolve(db,actor,cid,oid,await request.json())

    @router.get("/receipts")
    def receipts(cid: str, actor: Actor = Depends(authenticate)):
        configured_actor(actor)
        company_access(actor,cid)
        require_role(actor,"owner","reviewer","viewer")
        with db.connection() as c:
            db.company(c,cid)
            return db.list(c,cid,"governed_receipt")

    # Insert before the existing catch-all static mount, retaining app middleware.
    before=len(app.router.routes)
    app.include_router(router)
    added=app.router.routes[before:]
    del app.router.routes[before:]
    index=next(i for i,r in enumerate(app.router.routes) if getattr(r,"name",None)=="workspace")
    app.router.routes[index:index]=added
    return app
