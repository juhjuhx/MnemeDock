"""以固定 R8 Git 物件與合成帳本演練升級及回退，不接受外部 DB 路徑。"""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

R8 = '104757caa266d0d66f6473255d2b14a2b5ee9858'
ROOT = Path(__file__).resolve().parents[1]


def copy_ledger(src, dst):
    dst.mkdir()
    with closing(sqlite3.connect((src/'orders.sqlite').as_uri()+'?mode=ro', uri=True)) as source, \
            closing(sqlite3.connect(dst/'orders.sqlite')) as target:
        source.backup(target)
        assert target.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


def run(source, home, program):
    env = dict(PATH=os.defpath, HOME=str(home), DOCK_HOME=str(home), MAGPIE_MODEL='qa/offline')
    result = subprocess.run([sys.executable, '-IB', '-c',
        'import sys;sys.path.insert(0,sys.argv[1]);import hub,json,dispatch\n'+program, str(source)],
        cwd=source, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=30)
    return json.loads(result.stdout)


SEED = """
from unittest.mock import patch
with patch.object(hub,'chat',return_value=dict(answer='合成結果',model='qa/offline')) as provider:
    assert hub.ask('測試','a'*32,'測試')['answer']=='合成結果' and provider.call_count==1
job=hub.prepare('example/demo','b'*40,'唯讀測試')['id']
hub.request_work(job)
with hub.ledger() as db:
    ticket,code=dispatch.gate(db,job,dict(id=job))
with hub.ledger() as db:
    assert dispatch.decide(db,job,ticket,code)=='APPROVED'
with hub.ledger() as db:
    assert dispatch.consume(db,job,ticket,dict(id=job))
    db.execute("UPDATE jobs SET state='COMPLETED',receipt=? WHERE id=?",
               (json.dumps(dict(result='fixture')),job))
    dispatch.record(db,job,'COMPLETED')
"""

READ = """
with hub.ledger() as db:
    print(json.dumps([list(map(tuple,db.execute('select '+query))) for query in (
        'id,topic,question,result from turns','id,payload,state,receipt from jobs',
        'job,phase from gates','job,phase from timeline order by seq')]))
"""

UPGRADE = """
import continuity,personal_memory
with hub.ledger() as db:
    thread,=continuity.directory(db)
    assert thread['name']=='測試'
    cid=thread['id']
    assert continuity.storage(db,cid)=='測試'
    assert not continuity.page(db,'jobs',cid)['items']
    assert len(continuity.page(db,'jobs',None)['items'])==1
    personal_memory.migrate(db)
    def memory(action,**kw):
        return personal_memory.handle(db,dict(action=action,conversation=cid,**kw))
    item=memory('propose',subject='語言',value='繁體中文')['item']
    assert not memory('recall')['items']
    memory('approve',id=item['id'],revision=item['revision'])
    assert memory('recall')['items'][0]['value']=='繁體中文'
"""


def main():
    if not __debug__:
        raise SystemExit('請勿使用 -O')
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        legacy = root/'source'
        legacy.mkdir()
        files = subprocess.check_output(['git','ls-tree','--name-only',R8],cwd=ROOT,text=True)
        for name in files.splitlines():
            if name.endswith('.py') and Path(name).name==name and not name.startswith('test_'):
                (legacy/name).write_bytes(subprocess.check_output(['git','show',R8+':'+name],cwd=ROOT))
        old, backup, trial, rollback = (root/n for n in ('old','snapshot','trial','rollback'))
        old.mkdir()
        expected = run(legacy,old,SEED+READ)
        assert expected[2][0][1]=='CONSUMED'
        copy_ledger(old,backup)
        copy_ledger(backup,trial)
        assert run(ROOT,trial,UPGRADE+READ)==expected
        assert run(ROOT,trial,READ)==expected
        copy_ledger(backup,rollback)
        assert run(legacy,rollback,READ)==expected
        print('PASS R8 → candidate → reopen / R8 rollback, original turn, unbound job, '
              'consumed gate, timeline, fixture receipt, scoped memory approval, no external calls')


if __name__=='__main__':
    main()
