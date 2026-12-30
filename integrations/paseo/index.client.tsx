import { useRpc, type PluginClientContext } from '@getpaseo/plugin/client'
import { useState } from 'react'
import { View, Button, Text, TextInput } from 'react-native'
import { dock } from './shared/dock'
function Panel(){
  const rpc=useRpc(dock)
  const [goal,edit]=useState(''),[id,select]=useState(''),[result,show]=useState('')
  const [operation,setOp]=useState('')
  const run=(request:Parameters<typeof rpc>[0])=>rpc(request).then(show).catch(()=>show('未確認，請查單'))
  return <View>
    <Button title="測試連線" onPress={()=>run({name:'dock_capabilities'})}/>
    <Button title="工單" onPress={()=>run({name:'dock_list_jobs'})}/>
    <TextInput placeholder="工單 ID" value={id} onChangeText={select}/>
    <Button title="回執" onPress={()=>run({name:'dock_get_receipt',id})}/>
    <TextInput placeholder="任務" value={goal} onChangeText={edit}/>
    <TextInput placeholder="操作 ID（32 位小寫十六進位）" value={operation} onChangeText={setOp}/>
    <Button title="送交主機待批准" onPress={()=>run({name:'dock_submit_draft',goal,operation})}/>
    <Text selectable>{result}</Text>
  </View>
}
export default function contribute(client:PluginClientContext){
  client.addScreen({id:'main',title:'MnemeDock',Component:Panel})
  return ()=>{}
}
