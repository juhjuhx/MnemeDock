import json
import os
import tempfile
import unittest
from unittest.mock import patch
import hub, continuity


class Operator(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env=patch.dict(os.environ, DOCK_HOME=home.name, MAGPIE_MODEL='a/chat',
            DOCK_MODELS='a/new,b/new,group/pick', DOCK_OPERATOR_ADMIN='yes')
        env.start()
        self.addCleanup(env.stop)
        self.cid='a'*32
        with hub.ledger() as db:
            for c in (self.cid,'b'*32):
                continuity.create(db,'同名',c)
            self.topic=continuity.storage(db,self.cid)

    def edit(self, revision, **changes):
        with hub.ledger() as db:
            return continuity.edit(db,self.cid,revision,changes)

    def test_edit(self):
        self.assertEqual(self.edit(0, name='更名',pinned=True)['revision'],1)
        self.assertEqual(self.edit(0,name='stale')['status'],'CONFLICT')
        self.edit(1,archived=True)
        with hub.ledger() as db:
            items={r['id']:r for r in continuity.directory(db)}
            self.assertEqual(items['b'*32]['name'],'同名')
            self.assertTrue(items[self.cid]['archived'])
            self.assertEqual(continuity.storage(db,self.cid),self.topic)
        with self.assertRaises(ValueError):
            self.edit(2,storage='wrong')

    def test_trust(self):
        for model in ('bad\n','a//b','a/../b','http://invalid',9):
            with self.assertRaises(ValueError):
                continuity.trust(model)
        self.assertEqual(continuity.trust('a/foo:free'),('provider','a'))
        self.assertNotEqual(continuity.trust('group/a'),continuity.trust('group/b'))

    @patch('hub.chat',return_value={'answer':'yes','model':'actual'})
    def test_route_scope(self, call):
        def ask(n,**kw):
            return hub.ask(self.topic,str(n)*32,'QA',cid=self.cid,**kw)
        ask(1)
        self.edit(0,model='a/new')
        self.assertEqual(ask(2,revision=0)['status'],'CONFLICT')
        self.assertEqual(call.call_count,1)
        ask(2,revision=1)
        self.assertEqual(len(call.call_args.args[0]),3)
        self.edit(1,model='b/new')
        ask(3,revision=2)
        self.assertEqual(len(call.call_args.args[0]),1)
        with hub.ledger() as db:
            peek=hub.preview_context(db,self.cid,'b/new')
        self.assertEqual(ask(4,context='bad',revision=2)['status'],'CONTEXT_CHANGED')
        self.assertEqual(ask(4,context=peek['digest'],revision=2)['model'],'actual')
        self.assertIn(peek['text'],call.call_args.args[0][-1]['content'])
        self.assertEqual(call.call_count,4)
        with hub.ledger() as db:
            self.assertEqual(db.execute('select count(*) from jobs').fetchone()[0],0)

    def test_executor_preference_and_block(self):
        with patch.dict(os.environ, DOCK_DRAFT_WORKERS='codex'), patch('operator_probe.installed',return_value=[dict(id='codex',installed=True)]):
            def change(action):
                with hub.ledger() as db:
                    return hub.operator_probe.handle(db,dict(worker='codex',action=action,confirmed=True),hub.builder_options(True))
            change('select')
            self.assertEqual(hub.builder_options()[0]['worker'],'codex')
            change('disable')
            self.assertNotIn('codex',[x['worker'] for x in hub.builder_options()])
            with self.assertRaises(ValueError):
                hub.prepare('a/b','a'*40,'new',self.cid,'c'*32,worker='codex')

    def test_model_change_after_preview_fails_closed(self):
        with patch('hub.chat') as model:
            result=hub.ask(self.topic,'f'*32,'確認此路由',cid=self.cid,expected_route='b/new')
            self.assertEqual(result['status'],'CONFLICT')
            model.assert_not_called()
