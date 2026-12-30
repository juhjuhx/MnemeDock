"""明確指定 --approve-once 才能在獨立帳本呼叫一次固定診斷。"""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hub
import operator_check as check


def main():
    if sys.argv[1:]==['--review'] and os.getenv('DOCK_HOME'):
        key=input('測試單 ID ').strip()
        def approve(k,spec):
            print('固定合成提示，無工具，模型',spec['build_route'],'最多一次，費用以供應商為準。')
            return input('輸入完整單號確認 ').strip()==k
        job=check.run_approved(hub,key,approve)
        print(job['state'])
        return
    if sys.argv[1:]!=['--approve-once'] or os.getenv('DOCK_CHECK_MODEL')!=check.MODEL:
        raise SystemExit('需要主機明確核准固定免費測試模型與一次工單。')
    with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,DOCK_HOME=root):
        with hub.ledger() as db:
            cid=hub.continuity.create(db,'QA',secrets.token_hex(16))
        op=secrets.token_hex(16)
        key=check.submit(hub,cid,op)['id']
        with patch.object(check,'invoke',wraps=check.invoke) as count:
            assert check.run_approved(hub,key,lambda *_:False)['state']=='DRAFT'
            assert count.call_count==0
            job=check.run_approved(hub,key,lambda k,s:k==key and s==check.envelope(cid,op))
            if check.run_approved(hub,key,lambda *_:True)!=job or count.call_count!=1:
                raise RuntimeError('重送或回讀失敗')
            with hub.ledger() as db:
                if hub.dispatch.inspect(db,key)['job']!=job:
                    raise RuntimeError('回執不一致')
            summary=dict(conversation=cid,operation=op,job=key,receipt=json.loads(job['receipt']),
                         before=0,after=count.call_count,duplicate=0,reconnect=0)
            print(json.dumps(summary))
            if job['state']!='TURN_ENDED':
                raise SystemExit('UNKNOWN · 不重送')


if __name__=='__main__':
    main()
