"""離線測試。真 CLI 另見 tools/verify_paseo.py。"""
import json
import subprocess
import unittest
from unittest.mock import Mock,patch

import operator_paseo as p


class Labels(unittest.TestCase):
    def test_argv(self):
        self.assertEqual(p.lookup_args('a'*32), [
            'ls','--all','--global','--json','--label','mneme_operation='+'a'*32])
        for bad in [None, {}, True, 'A'*32, 'a'*32+'\n', '1'*31, '--host=bad']:
            with self.assertRaises(ValueError):
                p.lookup_args(bad)
            self.assertIsNone(p.matched_session([], bad))

    def test_match_exactly_one(self):
        op = 'a'*32
        uid = '00000000-1111-4222-8333-00000000000a'
        row = dict(id=uid, labels={'mneme_operation':op})
        other = dict(row,labels={})
        self.assertEqual(p.matched_session([other]*999+[row],op),uid)
        for rows in [None, (), [], [row,row], [other], [row]+[other]*1000, [row,{}],
                     [dict(row,id=uid.upper())], [dict(row,labels=None)], [dict(row,id='abcd')]]:
            self.assertIsNone(p.matched_session(rows,op))


class Adapter(unittest.TestCase):
    def setUp(self):
        self.task = p.Task('1'*64,'2'*32,'wks_'+'3'*16)
        self.agent = '00000000-1111-4222-8333-000000000001'
        self.bridge = p.Paseo('/private/tmp/mnp-test/home/paseo','srv_'+'4'*12,
                              '/private/tmp/mnp-test/studio')
        for name,method in [('_check',Mock()),('_cli',Mock(side_effect=self.cli))]:
            replacement = patch.object(p.Paseo,name,method)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.claim = Mock(return_value=True)
        self.row = dict(id=self.agent, labels=dict(dock_job=self.task.job,
                        mneme_operation=self.task.operation), provider='qa/qa-1',
                        cwd=str(self.bridge.cwd), workspaceId=self.task.workspace)
        self.inspect = dict(Id=self.agent,Cwd=self.row['cwd'],Provider='qa',Model='qa-1',Status='idle')
        self.rows = []
        self.sends = 0
        self.log = []
        self.timeout = False

    def cli(self,*args):
        if args[0]=='ls':
            self.assertEqual(list(args),p.lookup_args(self.task.operation))
            return self.rows
        if args[0]=='run':
            self.sends += 1
            self.rows.append(self.row)
            if self.timeout:
                raise subprocess.TimeoutExpired('sensitive',1)
            return self.agent
        if args[0]=='inspect':
            return self.inspect
        if args[0]=='logs':
            return dict(agentId=self.agent,items=self.log)
        self.fail('unexpected command')

    def test_rejected_claim_and_injections(self):
        for claim in [lambda task:False,lambda task:1,lambda task:None]:
            self.assertEqual(self.bridge.dispatch(self.task,claim)['status'],'BLOCKED')
        for key,value in [('provider','codex'),('model','paid'),('workspace','--host'),
                          ('operation','x'),('job','\n')]:
            with self.assertRaises(ValueError):
                p.Task(**dict(vars(self.task), **{key:value}))
        self.assertEqual(self.sends,0)

    def test_timeout_lost_response_is_read_only(self):
        self.timeout = True
        first = self.bridge.dispatch(self.task,self.claim)
        self.assertEqual(first['status'],'UNKNOWN')
        self.assertNotIn('sensitive',json.dumps(first))
        second = self.bridge.dispatch(self.task,self.claim)
        self.assertEqual(second['agent_id'],self.agent)
        self.assertEqual(second['phase'],'idle')
        self.assertIs(second['evidence'],False)
        self.assertEqual(self.bridge.readback(self.task,self.agent),second)
        self.claim.assert_called_once_with(self.task)
        self.assertEqual(self.sends,1)

    def test_no_resend_on_failed_readback(self):
        self.rows = [self.row]
        for field in ['workspaceId','provider','cwd']:
            self.rows = [dict(self.row,**{field:'wrong'})]
            self.assertEqual(self.bridge.dispatch(self.task,self.claim)['status'],'UNKNOWN')
        self.rows = [self.row,self.row]
        self.assertEqual(self.bridge.dispatch(self.task,self.claim)['status'],'UNKNOWN')
        self.rows = [self.row]
        self.assertEqual(self.bridge.readback(self.task,self.agent[:-1]+'3')['status'],'UNKNOWN')
        self.inspect['Model']='wrong'
        self.assertEqual(self.bridge.readback(self.task)['status'],'UNKNOWN')
        self.inspect['Model']='qa-1'
        self.row['labels']['dock_job']='0'*64
        self.assertEqual(self.bridge.dispatch(self.task,self.claim)['status'],'UNKNOWN')
        self.claim.assert_not_called()
        self.assertEqual(self.sends,0)

    def test_no_session_or_wrong_daemon(self):
        self.assertEqual(self.bridge.readback(self.task)['status'],'UNKNOWN')
        self.bridge._check.side_effect=ValueError('secret')
        result=self.bridge.dispatch(self.task,self.claim)
        self.assertEqual(result['status'],'BLOCKED')
        self.assertNotIn('secret',json.dumps(result))
        self.claim.assert_not_called()
        self.assertEqual(self.sends,0)

    def test_after_claim_identity_change_never_runs(self):
        self.bridge._check.side_effect=[None,ValueError('changed')]
        result=self.bridge.dispatch(self.task,self.claim)
        self.assertEqual(result['status'],'UNKNOWN')
        self.claim.assert_called_once_with(self.task)
        self.assertEqual(self.sends,0)

    def test_untrusted_logs_and_unknown_status_not_receipts(self):
        self.rows = [self.row]
        self.log = [dict(type='user_message',text=p._PROMPT),
                    dict(type='assistant_message',text='PRIVATE')]
        result=self.bridge.readback(self.task)
        self.assertIs(result['evidence'],False)
        self.assertNotIn('PRIVATE',json.dumps(result))
        self.log[1]['text']=p._REPLY
        self.assertIs(self.bridge.readback(self.task)['evidence'],True)
        self.inspect['Status']='PRIVATE'
        result=self.bridge.readback(self.task)
        self.assertEqual(result['status'],'UNKNOWN')
        self.assertNotIn('PRIVATE',json.dumps(result))

    def test_fixed_route_and_invocation(self):
        result=self.bridge.dispatch(self.task,self.claim)
        self.assertEqual(result['agent_id'],self.agent)
        run=[call.args for call in self.bridge._cli.call_args_list if call.args[0]=='run']
        self.assertEqual(run,[('run','--workspace',self.task.workspace,'--provider','qa',
                               '--model','qa-1','--no-wait','-q','--label','dock_job='+self.task.job,
                               '--label','mneme_operation='+self.task.operation,'--title',
                               'dock-'+self.task.job[:12],p._PROMPT)])
        self.assertIs(result['evidence'],False)
