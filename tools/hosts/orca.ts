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
