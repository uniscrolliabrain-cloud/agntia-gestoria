import { createHash, createHmac } from 'node:crypto';
import { createGestoriaCandidate } from './candidate.mjs';
const definitions = [
  ['gestoria.invoice-draft.propose','invoice-draft'],
  ['gestoria.journal-draft.propose','journal-draft'],
  ['gestoria.tax-preparation.propose','tax-preparation'],
  ['gestoria.record-classification.propose','record-classification'],
  ['gestoria.documents.capture','document-capture'],
  ['gestoria.odoo.import-preview.enqueue','odoo-import-preview'],
  ['gestoria.odoo.import.enqueue','odoo-import'],
];
const nonempty = s => typeof s === 'string' && s.trim().length > 0;
const fail = code => { throw new Error(code); };
export function createGovernedCandidate({baseUrl,resolveBinding,resolveWriteBinding,fetchImpl=fetch}) {
  const pkg=createGestoriaCandidate({baseUrl,resolveBinding,fetchImpl});
  const origin=new URL(baseUrl);
  if(typeof resolveWriteBinding!=='function') fail('GESTORIA_WRITE_BINDING_REQUIRED');
  for(const [id,operation] of definitions){
    pkg.manifest.capabilities.push({
      id,version:'1.0.0',name:id,description:operation.startsWith('odoo-')?'Enqueue scoped Odoo import job; not completed work':'Persist internal proposal only; requires separate human review',
      kind:'tool',inputs:{type:'object'},outputs:{type:'object'},
      preconditions:['Host governed claim','Scoped signed service binding'],
      sideEffects:[{kind:'external_write',target:operation.startsWith('odoo-')?'gestoria:sync_job':'gestoria:governed_proposal',reversible:false}],
      permissions:[id],risk:'high',idempotency:'idempotent',retryable:false,
      compensatable:false,requiresApproval:true,tags:['gestoria','source-candidate'],
    });
    pkg.executors[id]=async(input,ctx)=>{
      if(!input || Object.getPrototypeOf(input)!==Object.prototype) fail('GESTORIA_INVALID_INPUT');
      if(!ctx || !nonempty(ctx.tenantId)||!nonempty(ctx.actorId)||!nonempty(ctx.idempotencyKey)
         ||ctx.idempotencyKey.length>200||!(ctx.signal instanceof AbortSignal)) fail('GESTORIA_INVALID_CONTEXT');
      ctx.signal.throwIfAborted();
      const b=await resolveWriteBinding({tenantId:ctx.tenantId,actorId:ctx.actorId,capabilityId:id,
        idempotencyKey:ctx.idempotencyKey,signal:ctx.signal});
      if(!b||b.tenantId!==ctx.tenantId||b.actorId!==ctx.actorId||!/^[a-f0-9]{32}$/.test(b.companyId)
         ||typeof b.token!=='string'||b.token.length<16||typeof b.signingKey!=='string'||b.signingKey.length<32)
        fail('GESTORIA_SCOPE_DENIED');
      const path='/api/companies/'+b.companyId+'/governed/proposals/'+operation;
      const body=JSON.stringify({operation_key:ctx.idempotencyKey,input});
      const timestamp=String(Math.floor(Date.now()/1000));
      const hash=createHash('sha256').update(body).digest('hex');
      const signature=createHmac('sha256',b.signingKey)
        .update([timestamp,'POST',path,ctx.tenantId,ctx.actorId,hash].join('\n')).digest('hex');
      const signal=AbortSignal.any([ctx.signal,AbortSignal.timeout(30000)]);
      signal.throwIfAborted();
      const response=await fetchImpl(new URL(path,origin),{method:'POST',redirect:'error',signal,body,
        headers:{Authorization:'Bearer '+b.token,'Content-Type':'application/json',
          'X-Agntia-Timestamp':timestamp,'X-Agntia-Tenant':ctx.tenantId,
          'X-Agntia-Actor':ctx.actorId,'X-Agntia-Signature':signature}});
      if(!response.ok) fail('GESTORIA_HTTP_'+response.status);
      const output=await response.json();
      if(operation==='document-capture'){
        if(output?.company_id!==b.companyId||output.operation!==operation||typeof output.id!=='string'
          ||!/^[a-f0-9]{32}$/.test(output.id)||typeof output.intake_id!=='string'||!/^[a-f0-9]{32}$/.test(output.intake_id)
          ||output.status!=='pending_human_review'||output.official_filing!==false
          ||output.invoice_issuance!==false||output.journal_posting!==false)fail('GESTORIA_RESPONSE_SCOPE_DENIED');
        return {output,externalRef:output.id};
      }
      if(operation.startsWith('odoo-')){
        if(output?.company_id!==b.companyId||output.tenant_id!==ctx.tenantId||output.operation!==operation
          ||typeof output.job_id!=='string'||!/^[a-f0-9]{32}$/.test(output.job_id)||output.state!=='pending'
          ||output.official_filing!==false||output.invoice_issuance!==false||output.journal_posting!==false)
          fail('GESTORIA_RESPONSE_SCOPE_DENIED');
        return {output,externalRef:output.job_id};
      }
      if(output?.company_id!==b.companyId||output.operation!==operation||!/^[a-f0-9]{32}$/.test(output.id)
        ||!['pending_human_review','reviewed_internal','rejected'].includes(output.status)
        ||output.preview?.official_filing!==false||output.preview?.invoice_issuance!==false
        ||output.preview?.journal_posting!==false) fail('GESTORIA_RESPONSE_SCOPE_DENIED');
      return {output,externalRef:output.id};
    };
  }
  return pkg;
}
