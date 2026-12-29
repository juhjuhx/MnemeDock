import {test} from 'node:test';
import assert from 'node:assert/strict';
import {windowDecision,ticketDecision,receiptValid} from '../payload/resume-contract.mjs';
const w={now:11,scheduled:10,threadStatus:'FAILED',quotaLimited:true,resetAt:9,actualThreadRead:true,currentSourceRead:true,exclusiveSender:true};
const verified={id:'one',operationId:'op1',status:'VERIFIED',requiresCI:true,proof:{operationId:'op1',runId:'run',sessionId:'ses',receiptRef:'receipt',exitCode:0,sourceSha:'a'.repeat(40),patchSha:'b'.repeat(40),scopeChecked:true,independentReview:true,tests:{executed:1,failed:0,receipt:'test'},ci:{headSha:'a'.repeat(40),conclusion:'success',runId:'ci'}}};
const ready={id:'two',status:'READY',depends:['one'],operationId:'op2',approvedDigest:'d',intentDigest:'d',baseSha:'a'.repeat(40),adapterReady:true};
const cases=[
['scheduled window honoured',()=>windowDecision({...w,now:8}),'WAIT_SCHEDULE'],
['already admitted not dispatched twice',()=>windowDecision({...w,alreadyAdmitted:true}),'OBSERVE_EXISTING'],
['active thread no interrupt',()=>windowDecision({...w,threadStatus:'ACTIVE'}),'WAIT_ACTIVE'],
['another writer active wait',()=>windowDecision({...w,writerActive:true}),'WAIT_ACTIVE'],
['later quota reset wait',()=>windowDecision({...w,resetAt:12}),'WAIT_RESET'],
['unknown quota reset inspect',()=>windowDecision({...w,resetAt:null}),'INSPECT_RESET'],
['no source read no send',()=>windowDecision({...w,currentSourceRead:false}),'INSPECT_FIRST'],
['exclusive sender only',()=>windowDecision({...w,exclusiveSender:false}),'INSPECT_FIRST'],
['window 05:15 after actual reset sends',()=>windowDecision(w),'SEND_ONCE'],
['unknown thread not sent',()=>windowDecision({...w,threadStatus:'UNKNOWN'}),'INSPECT_THREAD'],
['verified proof valid',()=>receiptValid(verified),true],
['skip verified dependency',()=>ticketDecision(verified,{},{}),'SKIP_VERIFIED'],
['exit0 alone insufficient',()=>ticketDecision({...verified,proof:{exitCode:0}}, {},{}),'RECONCILE'],
['stale CI invalid',()=>receiptValid({...verified,proof:{...verified.proof,ci:{headSha:'c'.repeat(40),conclusion:'success',runId:'ci'}}}),false],
['no runId cannot pass',()=>receiptValid({...verified,proof:{...verified.proof,runId:null}}),false],
['work done review not launch',()=>ticketDecision({...ready,status:'WORKER_DONE'}, {}, {}),'REVIEW'],
['unknown no replay',()=>ticketDecision({...ready,status:'UNKNOWN'}, {}, {}),'RECONCILE'],
['running observe',()=>ticketDecision({...ready,status:'RUNNING'}, {}, {}),'OBSERVE_EXISTING'],
['ready previous attempt reconcile',()=>ticketDecision({...ready,externalAttempted:true},{one:verified},{}),'RECONCILE'],
['dependency not accepted waits',()=>ticketDecision(ready,{},{}),'WAIT_DEPENDENCY'],
['scope conflicting writer waits',()=>ticketDecision(ready,{one:verified},{scopeConflict:true}),'WAIT_LEASE'],
['scope drift reapprove',()=>ticketDecision({...ready,intentDigest:'changed'},{one:verified},{}),'APPROVAL_REQUIRED'],
['not installed adapter blocked',()=>ticketDecision({...ready,adapterReady:false},{one:verified},{}),'BLOCKED_ADAPTER'],
['actual approved ready claim once',()=>ticketDecision(ready,{one:verified},{}),'CLAIM_ONCE']
];
for (const [name,run,expected] of cases) test(name,()=>assert.equal(run(),expected));
