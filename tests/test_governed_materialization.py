import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.storage import Database,canonical,digest
from agntia_gestoria.governed_proposals import propose
from agntia_gestoria.governed_materialization import materialize

A,B,D="a"*32,"b"*32,"d"*32
class Materialization(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Database(tmp.name)
        self.agent=Actor("agent","agent",(A,))
        self.human=Actor("reviewer","reviewer",(A,))
        with self.db.transaction() as c:
            for cid in (A,B):
                c.execute("INSERT INTO companies VALUES(?,?)",(cid,canonical({"id":cid,"revision":0,"legal_form":"sl"})))
            self.db.put(c,A,"document",{"id":D,"company_id":A,"sha256":"e"*64})
    def proposal(self,operation="invoice-draft"):
        payload={"customer_name":"Fixture","operation_date":"2026-12-10","tax_kind":"iva","withholding_rate":"0",
                 "lines":[{"description":"Service","quantity":"1","unit_price":"100","tax_rate":"21"}]}
        if operation=="journal-draft":
            payload={"entry_date":"2026-12-10","concept":"Fixture entry","document_ids":[D],
                     "lines":[{"account":"1","debit":"100","credit":"0"},{"account":"2","debit":"0","credit":"100"}]}
        return propose(self.db,self.agent,A,operation,"claim",payload)
    def approve(self,p):
        p={**p,"status":"reviewed_internal","review":{"actor_id":"reviewer","decision":"approve","content_digest":digest(p)}}
        with self.db.transaction() as c:
            self.db.put(c,A,"governed_proposal",p)
        return p
    def apply(self,p):
        return materialize(self.db,self.human,A,p["id"],digest(p))
    def test_invoice_replay_concurrent_and_restart(self):
        p=self.approve(self.proposal())
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts=list(pool.map(lambda _:self.apply(p),range(2)))
        self.assertEqual(receipts[0],receipts[1])
        self.db=Database(self.db.root)
        self.assertEqual(self.apply(p),receipts[0])
        with self.db.connection() as c:
            drafts=self.db.list(c,A,"invoice_draft")
            self.assertEqual(len(drafts),1)
            self.assertEqual(drafts[0]["status"],"draft_not_issued")
            self.assertEqual(drafts[0]["totals"]["total"],"121.00")
            self.assertEqual(len(self.db.list(c,A,"governed_receipt")),1)
    def test_unreviewed_and_agent_denied(self):
        p=self.proposal()
        with self.assertRaises(HTTPException):self.apply(p)
        p=self.approve(p)
        with self.assertRaises(HTTPException):materialize(self.db,self.agent,A,p["id"],digest(p))
    def test_cross_company_denied(self):
        p=self.approve(self.proposal())
        with self.assertRaises(HTTPException):materialize(self.db,self.human,B,p["id"],digest(p))
    def test_journal_materializes_only_draft(self):
        p=self.approve(self.proposal("journal-draft"))
        r=self.apply(p)
        self.assertFalse(r["journal_posting"])
        with self.db.connection() as c:
            self.assertEqual(self.db.get(c,A,r["object_id"],"journal_draft")["status"],"draft_not_posted")
    def test_changed_evidence_denied_after_approval(self):
        p=self.approve(self.proposal("journal-draft"))
        with self.db.transaction() as c:
            d=self.db.get(c,A,D,"document");d["sha256"]="0"*64;self.db.put(c,A,"document",d)
        with self.assertRaises(HTTPException):self.apply(p)
    def test_forged_review_digest_denied(self):
        p=self.approve(self.proposal())
        p["review"]["content_digest"]="0"*64
        with self.db.transaction() as c:self.db.put(c,A,"governed_proposal",p)
        with self.assertRaises(HTTPException):self.apply(p)
