"""Fiscal preparation snapshots, never an official calculation or filing."""
from datetime import date
from decimal import Decimal
from .tax import Preparation, bounds
from .rules import catalogue
from .storage import digest

def snapshot(db,c,cid,body):
    company=db.company(c,cid)
    records=sorted(db.list(c,cid,"tax_record"),key=lambda r:r["id"])
    pack=catalogue()
    start,end=bounds(body.year,body.period)
    selected=[r for r in records if r["status"]!="void" and start<=date.fromisoformat(r["operation_date"])<end]
    groups={}
    for r in selected:
        group=groups.setdefault(r["kind"]+":"+r["tax_kind"],{"count":0,"base_amount":Decimal("0"),
                              "tax_amount":Decimal("0"),"withholding_amount":Decimal("0")})
        group["count"]+=1
        for key in ("base_amount","tax_amount","withholding_amount"):
            group[key]+=Decimal(r[key])
    groups={k:{n:str(v.quantize(Decimal(".01"))) if isinstance(v,Decimal) else v for n,v in g.items()} for k,g in groups.items()}
    return {"source_pack_id":pack["pack_id"],"source_pack_digest":pack["digest"],
            "data_fingerprint":digest({"company":company,"records":records}),
            "period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
            "record_ids":[r["id"] for r in selected],"arithmetic_summary":groups}

def current(db,c,cid,p):
    if p["operation"]!="tax-preparation":
        return True
    try:
        return p["preview"]["snapshot"]==snapshot(db,c,cid,Preparation.model_validate(p["input"]))
    except (ValueError,KeyError,FileNotFoundError):
        return False

def draft(db,c,cid,p,common):
    body=Preparation.model_validate(p["input"])
    company=db.company(c,cid)
    if body.model=="100" and company["legal_form"]!="autonomo":
        raise ValueError("Personal income tax requires an individual profile")
    evidence=snapshot(db,c,cid,body)
    blockers=["No official calculation or filing authorized.","Records and fiscal treatment require professional verification."]
    if not evidence["record_ids"]:
        blockers.append("No records does not establish absence of activity.")
    if body.model=="200":
        blockers.append("Confirm actual corporate fiscal period.")
    if body.model=="100":
        blockers.append("Personal and household data and other income required.")
    if body.model in ("130","131"):
        blockers.append("Applicable regime, cumulative amounts and exceptions require validation.")
    return {**body.model_dump(mode="json"),**common,**evidence,
            "company_revision":company["revision"],"status":"preparation_only",
            "selection_basis":"operation_date_calendar_period_not_a_legal_tax_allocation",
            "blockers":blockers,"filing_ready":False,"official_tax_result":None,
            "notice":"Arithmetic snapshot only; not official boxes, calculation or submission."}
