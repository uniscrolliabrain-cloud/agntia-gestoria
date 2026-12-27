import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria.storage import Database,canonical
from agntia_gestoria.governed_capture import capture
A,B,D="a"*32,"b"*32,"d"*32
class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Database(tmp.name)
        self.actor=Actor("agent","agent",(A,))
        with self.db.transaction() as c:
            for cid in (A,B):
                c.execute("INSERT INTO companies VALUES(?,?)",(cid,canonical({"id":cid,"revision":0})))
            self.db.put(c,A,"document",{"id":D,"company_id":A,"sha256":"e"*64})
            self.db.put(c,B,"document",{"id":"f"*32,"company_id":B,"sha256":"e"*64})
        self.payload={"channel":"gmail","source_ref":"fixture-1","document_id":D,"expected_sha256":"e"*64,
            "extracted":{"supplier":"Fixture","invoice_number":"1","operation_date":"2026-12-10","currency":"EUR","base":"100","tax":"21","total":"121"}}
    def run_capture(self,key="claim",**changes):
        return capture(self.db,self.actor,A,key,{**self.payload,**changes})
    def test_concurrent_replay_and_no_fiscal_record(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts=list(pool.map(lambda _:self.run_capture(),range(2)))
        self.assertEqual(receipts[0],receipts[1])
        with self.db.connection() as c:
            self.assertEqual(len(self.db.list(c,A,"document_intake")),1)
            self.assertEqual(self.db.list(c,A,"tax_record"),[])
    def test_cross_channel_content_dedup(self):
        first=self.run_capture()
        second=self.run_capture("other",channel="whatsapp",source_ref="fixture-2")
        self.assertEqual(first["intake_id"],second["intake_id"])
    def test_changed_source_conflict(self):
        self.run_capture()
        with self.assertRaises(HTTPException):self.run_capture("other",extracted=None)
    def test_foreign_document_rejected(self):
        with self.assertRaises(FileNotFoundError):self.run_capture(document_id="f"*32)
    def test_hash_mismatch(self):
        with self.assertRaises(HTTPException):self.run_capture(expected_sha256="0"*64)
    def test_amount_mismatch_stays_unverified(self):
        r=self.run_capture(extracted={**self.payload["extracted"],"total":"120"})
        with self.db.connection() as c:
            d=self.db.get(c,A,r["intake_id"],"document_intake")
            self.assertIn("amount_mismatch",d["warnings"])
            self.assertTrue(d["content_untrusted"])
