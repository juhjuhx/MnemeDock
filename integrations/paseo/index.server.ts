import type { PluginServerContext } from '@getpaseo/plugin/server'
import { spawnSync } from 'node:child_process'
import { dock } from './shared/dock'
export default function contribute(server: PluginServerContext) {
  server.handle(dock,async ({name,...args})=>{
    const input=JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})+'\n'
    const p=spawnSync('python3',['-I',"@ROOT@/dock_bridge.py"],{input,timeout:6000,maxBuffer:65536,encoding:'utf8'})
    if(p.status!==0) throw Error('請查單，不要重送')
    return JSON.parse(p.stdout).result.content[0].text
  })
  return ()=>{}
}
