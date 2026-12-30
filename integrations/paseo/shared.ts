import { defineRpc } from '@getpaseo/plugin'
import { z } from 'zod'
export const dock = defineRpc({
  name: 'dock.call', permissions: ['workspace.write'],
  input: z.discriminatedUnion('name',[
    z.object({name:z.literal('dock_capabilities')}).strict(),
    z.object({name:z.literal('dock_list_jobs')}).strict(),
    z.object({name:z.literal('dock_get_receipt'),id:z.string().regex(/^[a-f0-9]{64}$/)}).strict(),
    z.object({name:z.literal('dock_submit_draft'),goal:z.string().min(1).max(2000),operation:z.string().regex(/^[0-9a-f]{32}$/)}).strict()
  ]),
  output:z.string()
})
