import tempfile
import unittest
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.storage import Database,canonical
from agntia_gestoria.governed_proposals import propose
from agntia_gestoria.governed_classification import current

A,B,R,D="a"*32,"b"*32,"c"*32,"d"*32
class Classification(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Database(tmp.name)
        self.actor=Actor("agent","agent",(A,))
        with self.db.transaction() as c:
            for cid in (A,B):
                c.execute("INSERT INTO companies VALUES(?,?)",(cid,canonical({"id":cid,"revision":0,"legal_form":"sl"})))
            self.db.put(c,A,"document",{"id":D,"company_id":A,"sha256":"e"*64})
            self.db.put(c,A,"tax_record",{"id":R,"company_id":A,"revision":0,"status":"unverified",
                "external_id":"fixture","operation_date":"2026-12-10","kind":"expense","description":"Fixture",
                "tax_kind":"iva","base_amount":"100","tax_amount":"21","document_ids":[],
                "provenance":{"source_hash":"f"*64,"source_state":"draft"}})
        self.payload={"record_id":R,"expected_revision":0,"expected_source_hash":"f"*64,"document_ids":[D],
            "tax_kind":"iva","category":"ordinary","vat_treatment":"domestic_current",
            "tax_rate":"21","deductible_tax_amount":"21","suggested_account":"600","rationale":"Fixture proposal"}
    def run_proposal(self,**changes):
        return propose(self.db,self.actor,A,"record-classification","claim",{**self.payload,**changes})
    def test_proposal_does_not_change_record(self):
        p=self.run_proposal()
        self.assertEqual(p["status"],"pending_human_review")
        self.assertEqual(p,self.run_proposal())
        with self.db.connection() as c:
            self.assertTrue(current(self.db,c,A,p))
            r=self.db.get(c,A,R,"tax_record")
            self.assertEqual(r["status"],"unverified")
            self.assertNotIn("deductible_tax_amount",r)
    def test_stale_record_blocks_review(self):
        p=self.run_proposal()
        with self.db.transaction() as c:
            r=self.db.get(c,A,R,"tax_record");r["revision"]=1;self.db.put(c,A,"tax_record",r)
            self.assertFalse(current(self.db,c,A,p))
    def test_changed_evidence_blocks_review(self):
        p=self.run_proposal()
        with self.db.transaction() as c:
            d=self.db.get(c,A,D,"document");d["sha256"]="0"*64;self.db.put(c,A,"document",d)
            self.assertFalse(current(self.db,c,A,p))
    def test_bad_source_hash_denied(self):
        with self.assertRaises(HTTPException) as e:
            self.run_proposal(expected_source_hash="0"*64)
        self.assertEqual(e.exception.status_code,409)
    def test_foreign_document_denied(self):
        with self.db.transaction() as c:
            self.db.put(c,B,"document",{"id":"1"*32,"company_id":B,"sha256":"e"*64})
        with self.assertRaises(FileNotFoundError):
            self.run_proposal(document_ids=["1"*32])
    def test_excess_deduction_denied(self):
        with self.assertRaises(HTTPException) as e:
            self.run_proposal(deductible_tax_amount="22")
        self.assertEqual(e.exception.status_code,422)
