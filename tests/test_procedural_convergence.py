import pytest
from agntia_gestoria.procedural import prepare_reconciliation, prepare_fiscal_brief

a = dict(ref="invoice", amount="100.10", currency="EUR", direction="receipt", evidence_ref="invoice-doc")
b = dict(a, ref="bank", evidence_ref="bank-doc")

def test_match_is_only_candidate():
    r = prepare_reconciliation(dict(expected=a, observed=b))
    assert r["state"] == "amount_match_candidate"
    assert not r["external_effects"]

def test_difference():
    assert prepare_reconciliation(dict(expected=a, observed=dict(b, amount="100.09")))["difference"] == "-0.01"

def test_incompatible():
    for patch in [dict(currency="USD"), dict(direction="payment"), dict(evidence_ref="invoice-doc"), dict(amount=100.1)]:
        with pytest.raises(ValueError):
            prepare_reconciliation(dict(expected=a, observed=dict(b, **patch)))

def test_territory_not_authority():
    r = prepare_fiscal_brief(dict(company_ref="c", period_ref="p", territory="canarias", profile_ref="profile", document_refs=["d"]))
    assert r["state"] == "review_required"
    assert not r["authorizes_filing"]
