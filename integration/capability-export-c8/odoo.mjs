import {createGovernedCandidate} from './governed.mjs';
const definitions=[['gestoria.odoo.jobs.read','jobs'],['gestoria.odoo.classification-queue.read','classification-queue']];
const validId=s=>typeof s==='string'&&/^[a-f0-9]{32}$/.test(s);
const nonempty=s=>typeof s==='string'&&s.trim().length>0;
const fail=code=>{throw new Error(code);};
export function createOdooCandidate(options){
 const pkg=createGovernedCandidate(options);
 const fetchImpl=options.fetchImpl||fetch;
 for(const [id,path] of definitions){
  pkg.manifest.capabilities.push({id,version:'1.0.0',name:id,description:'Read scoped persisted Odoo evidence',
   kind:'tool',inputs:path==='jobs'?{type:'object',properties:{jobId:{type:'string',pattern:'^[a-f0-9]{32}$'}},required:['jobId'],additionalProperties:false}:{type:'object',additionalProperties:false},
   outputs:{type:'object'},preconditions:['Host-authorized tenant and actor binding','Single-company viewer credential'],
   sideEffects:[{kind:'read',target:'gestoria:odoo:'+path,reversible:false}],permissions:[id],
   risk:'high',idempotency:'idempotent',retryable:false,compensatable:false,requiresApproval:false,tags:['gestoria','source-candidate']});
  pkg.executors[id]=async(input,ctx)=>{
   if(!input||Object.getPrototypeOf(input)!==Object.prototype||Reflect.ownKeys(input).length!==(path==='jobs'?1:0)
     ||(path==='jobs'&&!validId(input.jobId)))fail('GESTORIA_INVALID_INPUT');
   if(!ctx||!nonempty(ctx.tenantId)||!nonempty(ctx.actorId)||!nonempty(ctx.idempotencyKey)||!(ctx.signal instanceof AbortSignal))fail('GESTORIA_INVALID_CONTEXT');
   ctx.signal.throwIfAborted();
   const b=await options.resolveBinding({tenantId:ctx.tenantId,actorId:ctx.actorId,capabilityId:id,idempotencyKey:ctx.idempotencyKey,signal:ctx.signal});
   if(!b||b.tenantId!==ctx.tenantId||b.actorId!==ctx.actorId||!validId(b.companyId)||!nonempty(b.serviceActorId)||typeof b.token!=='string'||b.token.length<16)fail('GESTORIA_SCOPE_DENIED');
   const signal=AbortSignal.any([ctx.signal,AbortSignal.timeout(30000)]);
   const read=async p=>{signal.throwIfAborted();const r=await fetchImpl(new URL(p,options.baseUrl),{method:'GET',redirect:'error',signal,headers:{Authorization:'Bearer '+b.token}});if(!r.ok)fail('GESTORIA_HTTP_'+r.status);return r.json();};
   const a=(await read('/api/status'))?.actor;
   if(a?.id!==b.serviceActorId||a.role!=='viewer'||!Array.isArray(a.companies)||a.companies.length!==1||a.companies[0]!==b.companyId)fail('GESTORIA_CREDENTIAL_SCOPE_DENIED');
   const output=await read('/api/companies/'+b.companyId+'/governed/odoo/'+path+(path==='jobs'?'/'+input.jobId:''));
   if(output?.company_id!==b.companyId||output.tenant_id!==ctx.tenantId
      ||(path==='jobs'?(output.id!==input.jobId||!['pending','running','succeeded','failed','blocked','reconciliation_required'].includes(output.state))
         :(!validId(output.connection_id)||!Array.isArray(output.records)||!output.records.every(r=>validId(r.id)&&r.review_required===true))))fail('GESTORIA_RESPONSE_SCOPE_DENIED');
   signal.throwIfAborted();return {output};
  };
 }
 return pkg;
}
