import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.storage import Database,canonical
from agntia_gestoria.governed_capture import capture
from agntia_gestoria.governed_intake import queue,resolve
A,B,D="a"*32,"b"*32,"d"*32
class IntakeResolution(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Database(tmp.name)
        self.agent=Actor("agent","agent",(A,))
        self.human=Actor("reviewer","reviewer",(A,))
        with self.db.transaction() as c:
            for cid in (A,B):
                c.execute("INSERT INTO companies VALUES(?,?)",(cid,canonical({"id":cid,"revision":0})))
            self.db.put(c,A,"document",{"id":D,"company_id":A,"sha256":"e"*64})
        self.invoice={"supplier":"Fixture","invoice_number":"1","operation_date":"2026-12-10","currency":"EUR","base":"100","tax":"21","total":"121"}
    def intake(self,extracted):
        r=capture(self.db,self.agent,A,"claim",{"channel":"gmail","source_ref":"fixture","document_id":D,"expected_sha256":"e"*64,"extracted":extracted})
        item=queue(self.db,self.human,A)[0]
        self.assertEqual(item["id"],r["intake_id"])
        return item
    def apply(self,item,**changes):
        return resolve(self.db,self.human,A,item["id"],{"content_digest":item["content_digest"],"decision":"accept","notes":"Original reviewed",**changes})
    def test_concurrent_replay_creates_one_unverified_record(self):
        item=self.intake(self.invoice)
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts=list(pool.map(lambda _:self.apply(item),range(2)))
        self.assertEqual(receipts[0],receipts[1])
        with self.db.connection() as c:
            records=self.db.list(c,A,"tax_record")
            self.assertEqual(len(records),1)
            self.assertEqual(records[0]["status"],"unverified")
            self.assertEqual(records[0]["tax_kind"],"other")
            self.assertIsNone(records[0]["deductible_tax_amount"])
    def test_mismatch_requires_correction(self):
        item=self.intake({**self.invoice,"total":"120"})
        with self.assertRaises(HTTPException):self.apply(item)
        self.assertIsNotNone(self.apply(item,corrected=self.invoice)["record_id"])
    def test_missing_extraction_requires_correction(self):
        item=self.intake(None)
        with self.assertRaises(HTTPException):self.apply(item)
        self.assertIsNotNone(self.apply(item,corrected=self.invoice)["record_id"])
    def test_reject_does_not_create_record(self):
        item=self.intake(self.invoice)
        self.assertIsNone(self.apply(item,decision="reject")["record_id"])
        with self.db.connection() as c:self.assertEqual(self.db.list(c,A,"tax_record"),[])
    def test_agent_and_cross_company_denied(self):
        item=self.intake(self.invoice)
        with self.assertRaises(HTTPException):queue(self.db,self.agent,A)
        with self.assertRaises(HTTPException):resolve(self.db,self.human,B,item["id"],{})
    def test_stale_digest_denied(self):
        item=self.intake(self.invoice)
        with self.assertRaises(HTTPException):self.apply(item,content_digest="0"*64)
    def test_changed_document_denied(self):
        item=self.intake(self.invoice)
        with self.db.transaction() as c:
            d=self.db.get(c,A,D,"document");d["sha256"]="0"*64;self.db.put(c,A,"document",d)
        with self.assertRaises(HTTPException):self.apply(item)
