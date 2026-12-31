import {createHostClient,createFileDeviceKeyStore} from '@getpaseo/client/node'
import assert from 'node:assert/strict'
import {randomBytes} from 'node:crypto'
const client=createHostClient(process.env.HOME+'/d.sock',{
  clientId:'dock-fixture',clientType:'cli',
  deviceKeyStore:createFileDeviceKeyStore({paseoHome:process.env.PASEO_HOME})
})
const rpc=async(name,args={})=>JSON.parse(await client.invokePluginRpc('mnemedock','dock.call',{name,...args}))
try{
  await client.connect()
  assert.equal((await rpc('dock_capabilities')).version,1)
  const operation=randomBytes(16).toString('hex')
  const draft=await rpc('dock_submit_draft',{operation,goal:'Synthetic fixture'})
  assert.equal(draft.state,'DRAFT')
  assert.match(draft.id,/^[0-9a-f]{64}$/)
  const receipt=await rpc('dock_get_receipt',{id:draft.id})
  assert.equal(receipt.job_id,draft.id)
  assert.equal(receipt.phase,'DRAFT')
  assert.deepEqual((await rpc('dock_list_jobs')).items.map(x=>x.operation),[operation])
  console.log('Paseo daemon RPC · capabilities, draft, receipt, scoped list PASS')
}finally{await client.close()}
