import test from 'node:test';
import assert from 'node:assert/strict';
import {createHmac,createHash} from 'node:crypto';
import {createGovernedCandidate} from './governed.mjs';
const companyId='a'.repeat(32), id='b'.repeat(32);
const ctx={tenantId:'tenant-a',actorId:'actor-a',idempotencyKey:'claim-a',signal:new AbortController().signal};
const binding={tenantId:ctx.tenantId,actorId:ctx.actorId,companyId,token:'fixture-token-123456',signingKey:'x'.repeat(32)};
const cap='gestoria.invoice-draft.propose';
function setup(bind=binding, overrides={}){
  const calls=[];
  const pkg=createGovernedCandidate({baseUrl:'https://gestoria.invalid',resolveBinding:async()=>null,
    resolveWriteBinding:async()=>bind,fetchImpl:async(url,opts)=>{
      calls.push({url,opts});
      return new Response(JSON.stringify({id,company_id:companyId,operation:'invoice-draft',status:'pending_human_review',
        preview:{official_filing:false,invoice_issuance:false,journal_posting:false},...overrides}));
    }});
  return {pkg,calls,run:()=>pkg.executors[cap]({customer_name:'Fixture'},ctx)};
}
test('17 contracts, seven approved internal writes',()=>{const {pkg}=setup();assert.equal(pkg.manifest.capabilities.length,17);
  assert.equal(Object.keys(pkg.executors).length,17);assert.ok(pkg.manifest.capabilities.slice(-7).every(c=>c.requiresApproval&&!c.retryable));});
test('signed request binds path, tenant, actor and exact bytes',async()=>{const {run,calls}=setup();assert.equal((await run()).externalRef,id);
  const {url,opts}=calls[0],h=opts.headers;
  const expected=createHmac('sha256',binding.signingKey).update([h['X-Agntia-Timestamp'],'POST',url.pathname,ctx.tenantId,ctx.actorId,createHash('sha256').update(opts.body).digest('hex')].join('\n')).digest('hex');
  assert.equal(h['X-Agntia-Signature'],expected);assert.equal(JSON.parse(opts.body).operation_key,ctx.idempotencyKey);});
test('foreign binding rejected before request',async()=>{const {run,calls}=setup({...binding,tenantId:'other'});await assert.rejects(run(),/SCOPE_DENIED/);assert.equal(calls.length,0);});
test('foreign result and promoted effect rejected',async()=>{for(const o of [{company_id:'c'.repeat(32)},{status:'issued'},{preview:{official_filing:true}}])await assert.rejects(setup(binding,o).run(),/RESPONSE_SCOPE_DENIED/);});

test('Odoo enqueue receipt is pending, scoped and not publication',async()=>{
 const output={company_id:companyId,tenant_id:ctx.tenantId,operation:'odoo-import',job_id:id,state:'pending',official_filing:false,invoice_issuance:false,journal_posting:false};
 const {pkg}=setup(binding,output);
 assert.equal((await pkg.executors['gestoria.odoo.import.enqueue']({staging_ids:[id]},ctx)).externalRef,id);
 const bad=setup(binding,{...output,state:'succeeded'});
 await assert.rejects(bad.pkg.executors['gestoria.odoo.import.enqueue']({staging_ids:[id]},ctx),/RESPONSE_SCOPE_DENIED/);
});
