import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.governed_proposals import propose
from agntia_gestoria.storage import Database, canonical

A, B = "a"*32, "b"*32
INVOICE = {"customer_name":"Fixture", "operation_date":"2026-12-10",
           "tax_kind":"iva", "withholding_rate":"0",
           "lines":[{"description":"Service","quantity":"1","unit_price":"100","tax_rate":"21"}]}
JOURNAL = {"entry_date":"2026-12-10","concept":"Fixture entry",
           "lines":[{"account":"1","debit":"100","credit":"0"},
                    {"account":"2","debit":"0","credit":"100"}]}

class GovernedProposals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(self.tmp.name)
        self.actor = Actor("agent-a","agent",(A,))
        with self.db.transaction() as c:
            for cid in (A,B):
                c.execute("INSERT INTO companies VALUES(?,?)",
                          (cid,canonical({"id":cid,"revision":0,"legal_form":"sl"})))

    def run_proposal(self, key="key", payload=INVOICE, operation="invoice-draft"):
        return propose(self.db,self.actor,A,operation,key,payload)

    def test_invoice_preview_and_no_domain_effect(self):
        result = self.run_proposal()
        self.assertEqual(result["preview"]["totals"]["total"],"121.00")
        self.assertEqual(result["status"],"pending_human_review")
        with self.db.connection() as c:
            self.assertEqual(self.db.list(c,A,"invoice_draft"),[])
            self.assertEqual(len(self.db.audit_log(c,A)),1)

    def test_replay_survives_reopen(self):
        first = self.run_proposal()
        self.db = Database(self.tmp.name)
        self.assertEqual(first,self.run_proposal())
        with self.db.connection() as c:
            self.assertEqual(len(self.db.audit_log(c,A)),1)

    def test_concurrent_replay(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.run_proposal(),range(2)))
        self.assertEqual(results[0],results[1])

    def test_changed_input_conflicts(self):
        self.run_proposal()
        with self.assertRaises(HTTPException) as e:
            self.run_proposal(payload={**INVOICE,"customer_name":"Changed"})
        self.assertEqual(e.exception.status_code,409)

    def test_cross_company_and_wildcard_denied(self):
        for actor,cid,status in [(self.actor,B,404),(Actor("wild","agent",("*",)),A,403),
                                 (Actor("viewer","viewer",(A,)),A,403)]:
            with self.assertRaises(HTTPException) as e:
                propose(self.db,actor,cid,"invoice-draft","key",INVOICE)
            self.assertEqual(e.exception.status_code,status)

    def test_journal_requires_balance(self):
        result=self.run_proposal(operation="journal-draft",payload=JOURNAL)
        self.assertTrue(result["preview"]["balanced"])
        with self.assertRaises(HTTPException):
            self.run_proposal(key="bad",operation="journal-draft",
                payload={**JOURNAL,"lines":[JOURNAL["lines"][0],{**JOURNAL["lines"][1],"credit":"99"}]})

    def test_foreign_document_rejected(self):
        did="c"*32
        with self.db.transaction() as c:
            self.db.put(c,B,"document",{"id":did,"company_id":B})
        with self.assertRaises(FileNotFoundError):
            self.run_proposal(operation="journal-draft",payload={**JOURNAL,"document_ids":[did]})

    def test_tax_preparation_is_not_liquidation(self):
        payload={"model":"303","year":2026,"period":"4T","administration":"aeat"}
        result=self.run_proposal(operation="tax-preparation",payload=payload)
        self.assertFalse(result["preview"]["official_filing"])
        with self.db.connection() as c:
            self.assertEqual(self.db.list(c,A,"tax_preparation"),[])
        with self.assertRaises(HTTPException):
            self.run_proposal(key="renta",operation="tax-preparation",
                              payload={**payload,"model":"100","period":"annual"})

    def test_operation_key_cannot_change_operation(self):
        self.run_proposal()
        with self.assertRaises(HTTPException) as e:
            self.run_proposal(operation="journal-draft",payload=JOURNAL)
        self.assertEqual(e.exception.status_code,409)
