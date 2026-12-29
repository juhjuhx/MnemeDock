// R09 r3 pure reference decision contract; no real executor calls.
// Caller MUST derive these facts from actual epoch, host, thread, ledger and receipts.
const sha = v => typeof v === 'string' && /^[a-f0-9]{40}$/.test(v);
const nonempty = v => typeof v === 'string' && v.length > 0;
const when = v => typeof v === 'number' && Number.isFinite(v);
export function windowDecision(x) {
  if (!when(x.now) || !when(x.scheduled)) return 'INSPECT_TIME';
  if (x.now < x.scheduled) return 'WAIT_SCHEDULE';
  if (x.alreadyAdmitted) return 'OBSERVE_EXISTING';
  if (x.threadStatus === 'ACTIVE' || x.writerActive) return 'WAIT_ACTIVE';
  if (!['IDLE','FAILED','COMPLETE'].includes(x.threadStatus)) return 'INSPECT_THREAD';
  if (x.quotaLimited) {
    if (!when(x.resetAt)) return 'INSPECT_RESET';
    if (x.now <= x.resetAt) return 'WAIT_RESET';
  }
  if (!x.actualThreadRead || !x.currentSourceRead || !x.exclusiveSender) return 'INSPECT_FIRST';
  return 'SEND_ONCE';
}
export function receiptValid(t) {
  const p=t.proof || {}, tests=p.tests || {};
  return nonempty(t.operationId) && p.operationId===t.operationId &&
    nonempty(p.runId) && nonempty(p.sessionId) && nonempty(p.receiptRef) &&
    p.exitCode===0 && sha(p.sourceSha) &&
    (sha(p.patchSha) || (p.noChange===true && nonempty(p.noChangeEvidence))) &&
    p.independentReview===true && p.scopeChecked===true &&
    Number.isInteger(tests.executed) && tests.executed>0 && tests.failed===0 &&
    nonempty(tests.receipt) && (!t.requiresCI || (p.ci?.headSha===p.sourceSha &&
      p.ci?.conclusion==='success' && nonempty(p.ci?.runId)));
}
export function ticketDecision(t, byId, lease) {
  switch(t.status) {
    case 'VERIFIED': return receiptValid(t) ? 'SKIP_VERIFIED' : 'RECONCILE';
    case 'UNKNOWN': return 'RECONCILE';
    case 'RUNNING': return 'OBSERVE_EXISTING';
    case 'WORKER_DONE': return 'REVIEW';
    case 'BLOCKED': case 'NOT_RUN': return 'HOLD';
    case 'READY': break;
    default: return 'RECONCILE';
  }
  if (t.externalAttempted) return 'RECONCILE';
  if (!Array.isArray(t.depends) || t.depends.some(id=>byId[id]?.status!=='VERIFIED' || !receiptValid(byId[id]))) return 'WAIT_DEPENDENCY';
  if (lease?.active || lease?.scopeConflict) return 'WAIT_LEASE';
  if (!nonempty(t.operationId) || !nonempty(t.approvedDigest) || t.approvedDigest!==t.intentDigest || !sha(t.baseSha)) return 'APPROVAL_REQUIRED';
  if (t.adapterReady!==true) return 'BLOCKED_ADAPTER';
  return 'CLAIM_ONCE';
}
