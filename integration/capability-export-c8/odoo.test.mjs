import test from 'node:test';
import assert from 'node:assert/strict';
import {createOdooCandidate} from './odoo.mjs';
const companyId='a'.repeat(32),jobId='b'.repeat(32);
const ctx={tenantId:'tenant',actorId:'actor',idempotencyKey:'claim',signal:new AbortController().signal};
function setup(output){
 const pkg=createOdooCandidate({baseUrl:'https://gestoria.invalid',resolveWriteBinding:async()=>null,
 resolveBinding:async()=>({...ctx,companyId,serviceActorId:'viewer',token:'synthetic-token-1234'}),
 fetchImpl:async(url)=>new Response(JSON.stringify(url.pathname==='/api/status'?{actor:{id:'viewer',role:'viewer',companies:[companyId]}}:output))});
 return pkg;
}
test('19 nominated capabilities',()=>assert.equal(setup({}).manifest.capabilities.length,19));
test('uncertain job remains uncertain',async()=>{const output={id:jobId,company_id:companyId,tenant_id:ctx.tenantId,state:'reconciliation_required'};assert.deepEqual(await setup(output).executors['gestoria.odoo.jobs.read']({jobId},ctx),{output});});
test('job identity mismatch rejected',async()=>{await assert.rejects(setup({id:companyId,company_id:companyId,tenant_id:ctx.tenantId,state:'succeeded'}).executors['gestoria.odoo.jobs.read']({jobId},ctx),/RESPONSE_SCOPE_DENIED/);});
test('queue does not promote classifications',async()=>{const output={company_id:companyId,tenant_id:ctx.tenantId,connection_id:jobId,records:[{id:jobId,review_required:true}]};assert.deepEqual(await setup(output).executors['gestoria.odoo.classification-queue.read']({},ctx),{output});});
