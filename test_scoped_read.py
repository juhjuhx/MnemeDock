"""Synthetic host, one grant, no agent login or daemon."""
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import continuity
import dock_mcp
import hub
from scoped_read import Session


class ReadScopeTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        env=patch.dict(os.environ,DOCK_HOME=root.name,DOCK_AGENT='opencode')
        env.start()
        self.addCleanup(env.stop)
        with hub.ledger() as db:
            host=db.execute('SELECT host FROM identity WHERE slot=1').fetchone()[0]
            cid=continuity.create(db,'同名','c'*32)
            continuity.create(db,'同名','d'*32)
        key=hub.prepare('qa/repo','a'*40,'hidden',cid,'b'*32)['id']
        self.active='session'
        self.scope=dict(host=host,session=self.active,repo='qa/repo',conversation=cid,
                        job=key,current_session=lambda:self.active)
        self.bind=Session(hub.ledger,**self.scope)
        self.key=key

    def rpc(self, name='ticket.status',args=None,seq=1):
        return dict(jsonrpc='2.0',id=seq,method='tools/call',
                    params=dict(name=name,arguments={} if args is None else args))

    def test_pipe(self):
        with hub.ledger() as db:
            db.execute('UPDATE jobs SET state=?,receipt=?',('TURN_ENDED',
                       json.dumps(dict(exit_code=0,duration_s=7,summary='hidden'))))
        requests=[dict(method='tools/list',id=0),self.rpc(),self.rpc('receipt.read',seq=2)]
        out=io.StringIO()
        read,write=os.pipe()
        with os.fdopen(write,'w') as stream:
            for m in requests:
                print(json.dumps(m),file=stream)
        with os.fdopen(read) as stream:
            dock_mcp.serve(stream,out,self.bind)
        self.assertTrue(dock_mcp.handle(self.rpc(seq=3),self.bind)['result']['isError'])
        tools,status,receipt=map(json.loads,out.getvalue().splitlines())
        self.assertEqual([x['name'] for x in tools['result']['tools']],['ticket.status','receipt.read'])
        self.assertNotIn('hidden',out.getvalue())
        self.assertIn(self.key,str(status))
        self.assertIn('TURN_ENDED',str(status))
        self.assertEqual(json.loads(receipt['result']['content'][0]['text'])['duration_s'],7)
        with hub.ledger() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],1)
            self.assertFalse(db.execute('SELECT * FROM gates').fetchall())

    def test_fail_closed(self):
        def denied(m,session):
            self.assertTrue(dock_mcp.handle(m,session)['result']['isError'])
        for values in [dict(host='other'),dict(repo='qa/else'),dict(conversation='d'*32)]:
            with self.assertRaises(PermissionError):
                Session(hub.ledger,**dict(self.scope,**values))
        for m in [self.rpc('approve'),self.rpc(args={'job':'x'}),self.rpc('public_search')]:
            denied(m,self.bind)
        self.assertNotIn('isError',dock_mcp.handle(self.rpc(),self.bind)['result'])
        denied(self.rpc(),self.bind)
        self.bind.revoke()
        denied(self.rpc(seq=2),self.bind)
        with patch('scoped_read.time.monotonic',return_value=10):
            bound=Session(hub.ledger,**self.scope)
        with patch('scoped_read.time.monotonic',return_value=311):
            denied(self.rpc(),bound)

    def test_binding_checked_on_every_read(self):
        self.active='other'
        self.assertTrue(dock_mcp.handle(self.rpc(),self.bind)['result']['isError'])
        self.active='session'
        with hub.ledger() as db:
            db.execute('UPDATE job_links SET conversation=?',('d'*32,))
        self.assertTrue(dock_mcp.handle(self.rpc(seq=2),self.bind)['result']['isError'])
        self.assertTrue(dock_mcp.handle(self.rpc())['result']['isError'])
