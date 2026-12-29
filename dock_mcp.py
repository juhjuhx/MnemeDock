"""JSON-RPC stdio. No access to jobs, home directory contents or API credentials."""
import json
import os
from pathlib import Path
import sys

import capabilities

ROOT=Path(__file__).resolve().parent/'.opencode'/'skills'


def search_allowed():
    return os.getenv('DOCK_MCP')=='yes' and os.getenv('DOCK_MCP_SEARCH')=='yes'


def handle(message,scope=None):
    method=message.get('method')
    if 'id' not in message:
        return
    envelope={'jsonrpc':'2.0','id':message['id']}
    if method=='initialize':
        data=dict(protocolVersion='2025-06-18',capabilities={'tools':{}},
                  serverInfo={'name':'mnemedock','version':'1.0'})
    elif method=='ping':
        data={}
    elif scope is not None and method in ('tools/list','tools/call'):
        try:
            if method=='tools/list':
                data=dict(tools=scope.tools())
            else:
                result=scope.call(message['id'],message.get('params',{}))
                data=dict(content=[dict(type='text',text=json.dumps(result))])
        except Exception:
            data=dict(tools=[]) if method=='tools/list' else dict(
                isError=True,content=[dict(type='text',text='Unavailable')])
    elif method=='tools/list':
        data={'tools':[dict(name='guide',description='Read a MnemeDock task guide',
               inputSchema=dict(type='object',properties={'name':{'type':'string','enum':['review','video','delivery','design','research']}},required=['name']))]}
        if search_allowed():
            data['tools'].append(dict(name='public_search',description='Search public terms only. Never submit private code or credentials.',
                inputSchema=dict(type='object',properties={'query':{'type':'string','maxLength':300}},required=['query'])))
    elif method=='tools/call':
        p=message.get('params',{})
        args=p.get('arguments',{})
        try:
            if p.get('name')=='guide' and args['name'] in ['review','video','delivery','design','research']:
                text=(ROOT/('dock-'+args['name'])/'SKILL.md').read_text(encoding='utf8')
            elif (p.get('name')=='public_search' and search_allowed()
                  and isinstance(args.get('query'),str) and args['query'].strip() and len(args['query'])<=300):
                text=json.dumps(capabilities.federated(args['query'],'free'),ensure_ascii=False)
            else:
                raise ValueError
            data={'content':[{'type':'text','text':text}]}
        except Exception:
            data={'content':[{'type':'text','text':'Unavailable tool or invalid input'}],'isError':True}
    else:
        return dict(envelope,error={'code':-32601,'message':'Method not found'})
    return dict(envelope,result=data)


def serve(reader,writer,scope=None):
    try:
        for line in reader:
            try:
                result=handle(json.loads(line),scope)
            except Exception:
                result={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Invalid request'}}
            if result:
                print(json.dumps(result),file=writer,flush=True)
    finally:
        if scope is not None:
            scope.revoke()


if __name__=='__main__':
    serve(sys.stdin.buffer,sys.stdout)
