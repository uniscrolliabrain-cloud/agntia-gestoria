import pytest
from agntia_gestoria.operating_inventory import prepare_operating_inventory

def fixture():
    return dict(fiscal=dict(company_ref="synthetic-company",period_ref="period",territory="unknown",document_refs=[]),
                source_refs=["manual-v1"],owner_ref="owner",accesses=[],reviews=[])

def test_missing_is_explicit():
    result=prepare_operating_inventory(fixture())
    assert len(result["accesses"])==6 and len(result["requirements"])==5
    assert len(result["missing_access_or_cost"])==6 and len(result["pending_reviews"])==5
    assert result["state"]=="partial" and not result["authorizes_contracting"]
    assert all(r["owner_ref"] and r["next_action"] for r in result["requirements"]+result["accesses"])

def test_historical_is_not_observed():
    x=fixture(); x["accesses"]=[dict(channel="email",status="historical",evidence_ref="old")]
    assert "email" in prepare_operating_inventory(x)["missing_access_or_cost"]

def test_observation_and_zero_cost_require_evidence():
    x=fixture(); x["accesses"]=[dict(channel="email",status="observed")]
    with pytest.raises(ValueError): prepare_operating_inventory(x)
    x["accesses"]=[dict(channel="email",amount="0")]
    with pytest.raises(ValueError): prepare_operating_inventory(x)
    x["accesses"]=[dict(channel="email",status="observed",account_ref="a",evidence_ref="e",operation_ref="op",permission_ref="p",plan="free",amount="0",currency="EUR",period="month",cost_evidence_ref="cost")]
    r=prepare_operating_inventory(x)
    assert "email" not in r["missing_access_or_cost"] and r["accesses"][0]["amount"]=="0"

def test_duplicate_and_review_without_evidence_rejected():
    x=fixture(); x["accesses"]=[dict(channel="email")]*2
    with pytest.raises(ValueError): prepare_operating_inventory(x)
    x=fixture(); x["reviews"]=[dict(requirement="census",status="reviewed")]
    with pytest.raises(ValueError): prepare_operating_inventory(x)

def test_no_authority_injection_and_deterministic():
    x=fixture()
    assert prepare_operating_inventory(x)==prepare_operating_inventory(x)
    x["authorizes_filing"]=True
    with pytest.raises(ValueError): prepare_operating_inventory(x)
