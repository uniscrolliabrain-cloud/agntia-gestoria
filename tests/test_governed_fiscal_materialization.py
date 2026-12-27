import tempfile
import unittest
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.storage import Database,canonical,digest
from agntia_gestoria.governed_proposals import propose
from agntia_gestoria.governed_materialization import materialize

A,R,D="a"*32,"b"*32,"c"*32
class FiscalMaterialization(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Database(tmp.name)
        self.agent=Actor("agent","agent",(A,))
        self.human=Actor("reviewer","reviewer",(A,))
        with self.db.transaction() as c:
            c.execute("INSERT INTO companies VALUES(?,?)",(A,canonical({"id":A,"revision":0,"legal_form":"sl"})))
            self.db.put(c,A,"document",{"id":D,"company_id":A,"sha256":"e"*64})
            self.db.put(c,A,"tax_record",{"id":R,"company_id":A,"revision":0,"status":"unverified",
                "external_id":"fixture","operation_date":"2026-12-10","kind":"expense","description":"Fixture",
                "tax_kind":"iva","base_amount":"100","tax_amount":"21","withholding_amount":"0","document_ids":[],
                "provenance":{"source_hash":"f"*64,"source_state":"draft"}})
    def approve(self,operation,payload):
        p=propose(self.db,self.agent,A,operation,"claim",payload)
        p={**p,"status":"reviewed_internal","review":{"actor_id":"reviewer","decision":"approve","content_digest":digest(p)}}
        with self.db.transaction() as c:self.db.put(c,A,"governed_proposal",p)
        return p
    def fiscal(self):
        return self.approve("tax-preparation",{"model":"303","year":2026,"period":"4T","administration":"aeat"})
    def apply(self,p):
        return materialize(self.db,self.human,A,p["id"],digest(p))
    def test_preparation_is_arithmetic_only_and_idempotent(self):
        p=self.fiscal();r=self.apply(p);self.assertEqual(r,self.apply(p))
        with self.db.connection() as c:
            d=self.db.get(c,A,r["object_id"],"tax_preparation")
            self.assertEqual(d["arithmetic_summary"]["expense:iva"]["tax_amount"],"21.00")
            self.assertFalse(d["filing_ready"]);self.assertIsNone(d["official_tax_result"])
            self.assertEqual(len(self.db.list(c,A,"tax_preparation")),1)
    def test_changed_book_blocks_materialization(self):
        p=self.fiscal()
        with self.db.transaction() as c:
            r=self.db.get(c,A,R,"tax_record");r["revision"]=1;self.db.put(c,A,"tax_record",r)
        with self.assertRaises(HTTPException):self.apply(p)
    def test_classification_preserves_original(self):
        p=self.approve("record-classification",{"record_id":R,"expected_revision":0,"expected_source_hash":"f"*64,
            "document_ids":[D],"tax_kind":"iva","category":"ordinary","vat_treatment":"domestic_current",
            "deductible_tax_amount":"21","rationale":"Fixture proposal"})
        r=self.apply(p)
        with self.db.connection() as c:
            d=self.db.get(c,A,r["object_id"],"classification_draft")
            self.assertFalse(d["deduction_validated"])
            self.assertEqual(self.db.get(c,A,R,"tax_record")["status"],"unverified")
            self.assertNotIn("deductible_tax_amount",self.db.get(c,A,R,"tax_record"))
