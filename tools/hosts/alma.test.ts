import {mock,test,expect} from 'bun:test'
import path from 'node:path'
const root=path.resolve('almah/electron')
mock.module(root+'/headless/electron-shim',()=>({
 app:{getPath:()=>process.env.HOME,getVersion:()=>'0.1.0',on(){}},
 ipcMain:{handle(){},on(){}}, BrowserWindow:{getFocusedWindow:()=>null,getAllWindows:()=>[]},
 shell:{},safeStorage:{isEncryptionAvailable:()=>false},keychainSafeStorage:{isEncryptionAvailable:()=>false},nativeTheme:{on(){}}
}))
mock.module(root+'/tools/webGuard',()=>({isPublicPage:()=>false,webToolFetch:()=>{throw Error()}}))
mock.module(root+'/network',()=>({networkFetch:()=>{throw Error()}}))
mock.module(root+'/bunPath',()=>({resolveBunPath:()=>'bun'}))
test('official Alma manager activation and disposal',async()=>{
 const {pluginManager:m}=await import('./almah/electron/plugins/pluginManager')
 const {executeCommand}=await import('./almah/electron/plugins/context')
 const p=await m.installPlugin(path.resolve('plugin'))
 expect(p.id).toBe('mnemedock')
 if(!p.enabled)await m.enablePlugin(p.id)
 await executeCommand('mnemedock.guide')
 expect(await m.uninstallPlugin(p.id)).toBe(true)
})
