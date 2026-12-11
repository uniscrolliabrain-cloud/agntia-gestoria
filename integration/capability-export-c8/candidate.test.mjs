import test from 'node:test';
import assert from 'node:assert/strict';
import { createGestoriaCandidate } from './candidate.mjs';
const companyId = 'a'.repeat(32);
const ctx = { tenantId:'tenant-a', actorId:'actor-a', idempotencyKey:'claim-1', signal:new AbortController().signal };
const binding = { tenantId:ctx.tenantId, actorId:ctx.actorId, companyId, serviceActorId:'viewer-a', token:'synthetic-token-1234' };
function setup({ bind=binding, actor={id:'viewer-a',role:'viewer',companies:[companyId]}, rows=[{company_id:companyId}], responseFor, status=200 }={}) {
  const calls=[];
  const pkg=createGestoriaCandidate({baseUrl:'https://gestoria.invalid', resolveBinding:async()=>bind,
    fetchImpl:async(url,opts)=>{calls.push({path:url.pathname,opts});return new Response(JSON.stringify(url.pathname==='/api/status'?{actor}:responseFor ? responseFor(url.pathname) : rows),{status});}});
  return {pkg,calls,run:(input={},context=ctx)=>pkg.executors['gestoria.cases.read'](input,context)};
}
test('manifest and executors match exactly',()=>{const {pkg}=setup();assert.deepEqual(pkg.manifest.capabilities.map(x=>x.id),Object.keys(pkg.executors));assert.equal(pkg.manifest.contractVersion,1);});
const connection = {gestoria_company_id:companyId,tenant_id:ctx.tenantId,provider:'odoo_community'};
const sample = path => path.endsWith('/obligations') ? {company_id:companyId,obligations:[]}
  : path.endsWith('/health') ? connection
  : path.endsWith('/briefing') ? {company_id:companyId,connection}
  : [{company_id:companyId}];
test('all ten named operations are scoped GETs',async()=>{
  const {pkg,calls}=setup({responseFor:sample});
  assert.equal(Object.keys(pkg.executors).length,10);
  for(const execute of Object.values(pkg.executors)){
    const result=await execute({},ctx);
    assert.deepEqual(result,{output:sample(calls.at(-1).path)});
  }
  assert.equal(calls.length,20);
  assert.ok(calls.every(c=>c.opts.method==='GET'&&c.opts.redirect==='error'));
});
test('rejects caller-controlled tenant/company input',async()=>{const {run,calls}=setup();await assert.rejects(run({companyId}),/INVALID_INPUT/);assert.equal(calls.length,0);});
test('rejects cross-tenant binding before I/O',async()=>{const {run,calls}=setup({bind:{...binding,tenantId:'tenant-b'}});await assert.rejects(run(),/SCOPE_DENIED/);assert.equal(calls.length,0);});
test('rejects cross-actor binding',async()=>{const {run,calls}=setup({bind:{...binding,actorId:'actor-b'}});await assert.rejects(run(),/SCOPE_DENIED/);assert.equal(calls.length,0);});
test('rejects privileged or wildcard credentials',async()=>{for(const actor of [{id:'viewer-a',role:'owner',companies:[companyId]},{id:'viewer-a',role:'viewer',companies:['*']}]){const {run,calls}=setup({actor});await assert.rejects(run(),/CREDENTIAL_SCOPE_DENIED/);assert.equal(calls.length,1);}});
test('rejects cross-company result',async()=>{const {run}=setup({rows:[{company_id:'b'.repeat(32)}]});await assert.rejects(run(),/RESPONSE_SCOPE_DENIED/);});
test('rejects aborted claim before I/O',async()=>{const c=new AbortController();c.abort();const {run,calls}=setup();await assert.rejects(run({}, {...ctx,signal:c.signal}));assert.equal(calls.length,0);});
test('provider errors are not success',async()=>{const {run}=setup({status:503});await assert.rejects(run(),/HTTP_503/);});
test('rejects insecure remote origin',()=>assert.throws(()=>createGestoriaCandidate({baseUrl:'http://example.org',resolveBinding:async()=>binding}),/INVALID_ORIGIN/));

test('obligations reject a foreign company and malformed array',async()=>{
  for(const rows of [{company_id:'b'.repeat(32),obligations:[]},{company_id:companyId,obligations:null},[]]){
    const {pkg}=setup({rows});
    await assert.rejects(pkg.executors['gestoria.obligations.read']({},ctx),/RESPONSE_SCOPE_DENIED/);
  }
});
test('Odoo health rejects cross-tenant and standalone bindings',async()=>{
  for(const tenant_id of ['tenant-b','standalone:'+companyId]){
    const {pkg}=setup({rows:{...connection,tenant_id}});
    await assert.rejects(pkg.executors['gestoria.odoo.health.read']({},ctx),/RESPONSE_SCOPE_DENIED/);
  }
});
test('Odoo briefing rejects nested connection mismatch',async()=>{
  const {pkg}=setup({rows:{company_id:companyId,connection:{...connection,gestoria_company_id:'b'.repeat(32)}}});
  await assert.rejects(pkg.executors['gestoria.odoo.briefing.read']({},ctx),/RESPONSE_SCOPE_DENIED/);
});
test('Odoo disabled response is not a successful reading',async()=>{
  const {pkg}=setup({status:424});
  await assert.rejects(pkg.executors['gestoria.odoo.health.read']({},ctx),/HTTP_424/);
});
test('draft and preparation status is preserved without promotion',async()=>{
  const rows=[{company_id:companyId,status:'preparation_only',filing_ready:false,official_tax_result:null}];
  const {pkg}=setup({rows});
  assert.deepEqual(await pkg.executors['gestoria.tax-preparations.read']({},ctx),{output:rows});
});
