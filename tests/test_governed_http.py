import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from agntia_gestoria.governed_app import create_governed_app
from agntia_gestoria.storage import canonical

class GovernedHttp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cid="a"*32
        self.secret="x"*32
        self.agent="agent-fixture-token-12345"
        self.owner="owner-fixture-token-12345"
        env={"GESTORIA_GOVERNED_ENABLED":"true","GESTORIA_OWNER_TOKEN":self.owner,
             "GESTORIA_ACTORS_JSON":json.dumps({self.agent:{"id":"svc","role":"agent","companies":[self.cid]}}),
             "GESTORIA_GOVERNED_BINDINGS_JSON":json.dumps({"svc":{"tenant_id":"t","company_id":self.cid,
                 "actor_ids":["a"],"operations":["tax-preparation"],"signing_key":self.secret}})}
        p=patch.dict(os.environ,env);p.start();self.addCleanup(p.stop)
        self.app=create_governed_app(self.tmp.name)
        self.client=TestClient(self.app);self.addCleanup(self.client.close)
        with self.app.state.db.transaction() as c:
            c.execute("INSERT INTO companies VALUES(?,?)",(self.cid,canonical({"id":self.cid,"revision":0,"legal_form":"sl"})))
        self.root="/api/companies/"+self.cid+"/governed/proposals"
        self.path=self.root+"/tax-preparation"
        self.body=json.dumps({"operation_key":"claim","input":{"model":"303","year":2026,"period":"4T","administration":"aeat"}})
    def headers(self,body=None):
        ts=str(int(time.time()))
        message="\n".join([ts,"POST",self.path,"t","a",hashlib.sha256((body or self.body).encode()).hexdigest()])
        return {"Authorization":"Bearer "+self.agent,"Content-Type":"application/json","X-Agntia-Timestamp":ts,
                "X-Agntia-Tenant":"t","X-Agntia-Actor":"a","X-Agntia-Signature":hmac.new(self.secret.encode(),message.encode(),hashlib.sha256).hexdigest()}
    def test_signed_replay_and_review(self):
        r=self.client.post(self.path,content=self.body,headers=self.headers());self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.client.post(self.path,content=self.body,headers=self.headers()).json(),r.json())
        owner={"Authorization":"Bearer "+self.owner}
        q=self.client.get(self.root,headers=owner);self.assertEqual(q.status_code,200,q.text)
        item=q.json()[0];payload={"content_digest":item["content_digest"],"decision":"approve","notes":"Reviewed internally"}
        path=self.root+"/"+item["id"]+"/review"
        self.assertEqual(self.client.post(path,json=payload,headers=self.headers()).status_code,403)
        reviewed=self.client.post(path,json=payload,headers=owner);self.assertEqual(reviewed.status_code,200,reviewed.text)
        self.assertEqual(reviewed.json()["status"],"reviewed_internal")
        self.assertEqual(self.client.post(path,json=payload,headers=owner).status_code,409)
    def test_tampering_and_missing_signature(self):
        self.assertEqual(self.client.post(self.path,content=self.body+" ",headers=self.headers()).status_code,403)
        self.assertEqual(self.client.post(self.path,content=self.body,headers={"Authorization":"Bearer "+self.agent}).status_code,403)
    def test_disabled_default(self):
        with patch.dict(os.environ,{"GESTORIA_GOVERNED_ENABLED":"false"}):
            with TestClient(create_governed_app(self.tmp.name)) as c:
                self.assertIn(c.post(self.path,content=self.body,headers=self.headers()).status_code,(404,405))
