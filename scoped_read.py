"""Opt-in, host-owned receipt reader. One capability per dedicated MCP stream.

No RPC creates a grant. The host owns the object and must close/revoke on
disconnect. No files, sockets, environment variables or tokens for the client.
"""
import json
import threading
import time

import dispatch


class Session:
    names=('ticket.status','receipt.read')

    def __init__(self,ledger,*,host,session,repo,conversation,job,current_session,catalog=None):
        if not all(isinstance(v,str) and v for v in (host,session,repo,conversation,job)):
            raise PermissionError
        self._scope=(host,session,repo,conversation,job)
        self._current=current_session
        self._catalog=catalog
        self._ledger=ledger
        self._seen=set()
        self._lock=threading.Lock()
        self._expires=time.monotonic()+300
        self._snapshot()

    def revoke(self):
        with self._lock:
            self._expires=0

    def _snapshot(self):
        host,session,repo,cid,key=self._scope
        if self._current()!=session or time.monotonic()>=self._expires:
            raise PermissionError
        with self._ledger() as db:
            db.execute('BEGIN')
            row=db.execute("""SELECT j.payload,l.operation FROM jobs j
                JOIN job_links l ON l.job=j.id JOIN identity i ON i.slot=1
                WHERE i.host=? AND l.conversation=? AND j.id=?""",(host,cid,key)).fetchone()
            if not row or not dispatch.intact(db,key):
                raise PermissionError
            job=json.loads(row[0])
            if (job.get('repo'),job.get('conversation'),job.get('operation'))!=(repo,cid,row[1]):
                raise PermissionError
            # Never expose the approval ticket, model, prompt, events, raw patch or stdout.
            return dispatch.inspect(db,key)['execution']

    def tools(self):
        with self._lock:
            self._snapshot()
            def tool(name, properties, required=()):
                return dict(name=name,inputSchema=dict(type='object',properties=properties,
                            required=list(required),additionalProperties=False))
            tools=[tool(name,{}) for name in self.names]
            if self._catalog is not None:
                tools.append(tool('skill_list',dict(query=dict(type='string',maxLength=80),
                        limit=dict(type='integer',minimum=1,maximum=20),
                        cursor=dict(type='integer',minimum=0,maximum=256))))
                tools.append(tool('skill_resolve',dict(skill_id=dict(type='string',maxLength=64),
                        version=dict(type='string',maxLength=48)),('skill_id','version')))
            return tools

    def call(self,request_id,params):
        with self._lock:
            if type(request_id) not in (int,str) or len(str(request_id))>128:
                raise PermissionError
            if request_id in self._seen or len(self._seen)>=256:
                raise PermissionError
            args=params.get('arguments',{})
            if set(params)-{'name','arguments'} or type(args) is not dict:
                raise PermissionError
            if self._catalog is None or params.get('name') not in ('skill_list','skill_resolve'):
                if params.get('name') not in self.names or args:
                    raise PermissionError
            self._seen.add(request_id)
            view=self._snapshot()
            if self._catalog is not None:
                if params.get('name')=='skill_list':
                    return self._catalog.list(**args)
                if params.get('name')=='skill_resolve':
                    return self._catalog.resolve(**args)
            if params['name']=='ticket.status':
                return {k:view[k] for k in ('job_id','phase','worker')}
            return view
