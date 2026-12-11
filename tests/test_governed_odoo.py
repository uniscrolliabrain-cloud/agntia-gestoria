import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException
from agntia_gestoria.auth import Actor
from agntia_gestoria import governed_odoo
A="a"*32
B="b"*32

class GovernedOdoo(unittest.TestCase):
    def setUp(self):
        self.app=SimpleNamespace(state=SimpleNamespace(db=object()))
        self.actor=Actor("agent","agent",(A,))
    @patch("agntia_gestoria.governed_odoo.Adapter")
    @patch("agntia_gestoria.governed_odoo.policy.tenant_for",return_value="tenant")
    def test_enqueue_import_preserves_pending(self,tenant,adapter):
        adapter.return_value.enqueue.return_value={"job_id":B,"state":"pending"}
        result=governed_odoo.enqueue(self.app,self.actor,A,"tenant","odoo-import","claim",{"staging_ids":[B]})
        self.assertEqual(result["state"],"pending")
        self.assertFalse(result["official_filing"])
        self.assertEqual(adapter.return_value.enqueue.call_args.args[2:5],("import",{"staging_ids":[B]},"claim"))
    @patch("agntia_gestoria.governed_odoo.policy.tenant_for",return_value="other")
    def test_wrong_tenant_denied(self,tenant):
        with self.assertRaises(HTTPException):
            governed_odoo.enqueue(self.app,self.actor,A,"tenant","odoo-import","claim",{"staging_ids":[B]})
    @patch("agntia_gestoria.governed_odoo.policy.tenant_for",return_value="tenant")
    def test_caller_cannot_supply_key(self,tenant):
        with self.assertRaises(HTTPException):
            governed_odoo.enqueue(self.app,self.actor,A,"tenant","odoo-import","claim",{"staging_ids":[B],"idempotency_key":"other"})
    @patch("agntia_gestoria.governed_odoo.Adapter")
    @patch("agntia_gestoria.governed_odoo.policy.tenant_for",return_value="tenant")
    def test_job_uncertainty_preserved(self,tenant,adapter):
        job={"id":B,"company_id":A,"tenant_id":"tenant","state":"reconciliation_required"}
        adapter.return_value.job.return_value=job
        self.assertEqual(governed_odoo.read_job(self.app,self.actor,A,"tenant",B),job)
