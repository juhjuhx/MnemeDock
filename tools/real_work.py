"""Explicit live check with public inputs only. Never opens the production ledger."""
import argparse
from pathlib import Path
import sqlite3
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import inbox
import workspace


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',required=True,action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    failed=[]
    with tempfile.TemporaryDirectory() as root:
        db=sqlite3.connect(Path(root)/'trial.sqlite')
        try:
            store=inbox.Inbox(lambda obj:workspace.plan(db,obj))
            for n,(kind,body) in enumerate([
                    ('research','ddgs'),
                    ('review','https://github.com/juhjuhx/MnemeDock/pull/8'),
                    ('writing','依據週末社區換書活動計畫，擬一份徵求志工的通知及待確認事項。')]):
                item=store.capture(dict(id=str(n)*32,title=kind,body=body,kind=kind,submit=True))
                calls=[]
                def run(row):
                    calls.append(row['id'])
                    return inbox.execute(row)
                doc=store.admin(dict(id=item['id'],action='run',version=1,confirmed=True),run)
                db.commit()
                assert store.get(item['id'])==doc and len(calls)==1
                print(kind,doc['status'],len(doc['result']),doc.get('error',''),flush=True)
                if doc['status']!='DONE':
                    failed.append(kind)
                else:
                    (args.output/(kind+'.md')).write_text(doc['result'],encoding='utf8')
        finally:
            db.close()
    if failed:
        raise SystemExit('未完成 '+','.join(failed))


if __name__=='__main__':
    main()
