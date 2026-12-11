import test from 'node:test';
import assert from 'node:assert/strict';
import { createGestoriaCandidate } from './candidate.mjs';
const companyId = 'a'.repeat(32);
const ctx = { tenantId:'tenant-a', actorId:'actor-a', idempotencyKey:'claim-1', signal:new AbortController().signal };
const binding = { tenantId:ctx.tenantId, actorId:ctx.actorId, companyId, serviceActorId:'viewer-a', token:'synthetic-token-1234' };
function setup({ bind=binding, actor={id:'viewer-a',role:'viewer',companies:[companyId]}, rows=[{company_id:companyId}], status=200 }={}) {
  const calls=[];
  const pkg=createGestoriaCandidate({baseUrl:'https://gestoria.invalid', resolveBinding:async()=>bind,
    fetchImpl:async(url,opts)=>{calls.push({path:url.pathname,opts});return new Response(JSON.stringify(url.pathname==='/api/status'?{actor}:rows),{status});}});
  return {pkg,calls,run:(input={},context=ctx)=>pkg.executors['gestoria.cases.read'](input,context)};
}
test('manifest and executors match exactly',()=>{const {pkg}=setup();assert.deepEqual(pkg.manifest.capabilities.map(x=>x.id),Object.keys(pkg.executors));assert.equal(pkg.manifest.contractVersion,1);});
test('all named operations are scoped GETs',async()=>{const {pkg,calls}=setup();for(const execute of Object.values(pkg.executors))assert.deepEqual(await execute({},ctx),{output:[{company_id:companyId}]});assert.equal(calls.length,6);assert.ok(calls.every(c=>c.opts.method==='GET'&&c.opts.redirect==='error'));});
test('rejects caller-controlled tenant/company input',async()=>{const {run,calls}=setup();await assert.rejects(run({companyId}),/INVALID_INPUT/);assert.equal(calls.length,0);});
test('rejects cross-tenant binding before I/O',async()=>{const {run,calls}=setup({bind:{...binding,tenantId:'tenant-b'}});await assert.rejects(run(),/SCOPE_DENIED/);assert.equal(calls.length,0);});
test('rejects cross-actor binding',async()=>{const {run,calls}=setup({bind:{...binding,actorId:'actor-b'}});await assert.rejects(run(),/SCOPE_DENIED/);assert.equal(calls.length,0);});
test('rejects privileged or wildcard credentials',async()=>{for(const actor of [{id:'viewer-a',role:'owner',companies:[companyId]},{id:'viewer-a',role:'viewer',companies:['*']}]){const {run,calls}=setup({actor});await assert.rejects(run(),/CREDENTIAL_SCOPE_DENIED/);assert.equal(calls.length,1);}});
test('rejects cross-company result',async()=>{const {run}=setup({rows:[{company_id:'b'.repeat(32)}]});await assert.rejects(run(),/RESPONSE_SCOPE_DENIED/);});
test('rejects aborted claim before I/O',async()=>{const c=new AbortController();c.abort();const {run,calls}=setup();await assert.rejects(run({}, {...ctx,signal:c.signal}));assert.equal(calls.length,0);});
test('provider errors are not success',async()=>{const {run}=setup({status:503});await assert.rejects(run(),/HTTP_503/);});
test('rejects insecure remote origin',()=>assert.throws(()=>createGestoriaCandidate({baseUrl:'http://example.org',resolveBinding:async()=>binding}),/INVALID_ORIGIN/));
