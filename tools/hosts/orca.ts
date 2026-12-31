import {parsePluginManifest} from './orca/src/shared/plugins/manifest/plugin-manifest'
import {pluginMcpServerTool} from './orca/src/shared/plugins/contributions/plugin-mcp-server-contribution'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
import path from 'node:path'
const result=parsePluginManifest(await Bun.file('plugin/orca-plugin.json').json())
assert(result.ok)
const [entry]=result.manifest.contributes.mcpServers
const server=pluginMcpServerTool(entry)
assert.equal(server.command,'python3')
assert.deepEqual(server.args,['-I',path.resolve('plugin/dock_bridge.py')])
const input=JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/list'})+'\n'
const reply=execFileSync(server.command,server.args,{input,timeout:5000,encoding:'utf8'})
assert.equal(JSON.parse(reply).result.tools.length,5)
console.log('Orca manifest + official MCP contribution + stdio discovery')
function call(name:string, args:Record<string,string>={}) {
  const input=JSON.stringify({jsonrpc:'2.0',id:2,method:'tools/call',params:{name,arguments:args}})+'\n'
  const response=JSON.parse(execFileSync(server.command,server.args,{input,timeout:5000,encoding:'utf8'}))
  assert.ok(!response.error && !response.result.isError)
  return JSON.parse(response.result.content[0].text)
}
assert.equal(call('dock_capabilities').version,1)
const draft=call('dock_submit_draft',{operation:crypto.randomUUID().replaceAll('-',''),goal:'Synthetic fixture'})
assert.equal(call('dock_get_receipt',{id:draft.id}).phase,'DRAFT')
console.log('Orca contribution command · stdio draft/readback PASS')
