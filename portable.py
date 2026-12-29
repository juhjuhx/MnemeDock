"""Transfer personal content into a fresh database without copying execution state."""
from contextlib import closing
import os
import continuity
from pathlib import Path
import sqlite3
import tempfile

# Explicit columns and local schemas. Do not import SQL, triggers, credentials or jobs.
TABLES = {
    'conversations': continuity.SCHEMA,
    'turns': 'id TEXT PRIMARY KEY,topic TEXT,question TEXT,result TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP',
    'bindings': 'id TEXT PRIMARY KEY,digest TEXT',
    'media': 'id TEXT PRIMARY KEY,data TEXT',
    'projects': 'topic TEXT PRIMARY KEY,version INTEGER,body TEXT',
    'revisions': 'topic TEXT,version INTEGER,body TEXT,PRIMARY KEY(topic,version)',
}


def transfer(source, destination):
    source=Path(source).expanduser().resolve(strict=True)
    destination=Path(destination).expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Destination must be a new directory')
    if not destination.parent.is_dir():
        raise ValueError('Create the parent directory first')
    counts={}
    # Stage in the same filesystem. Publish only into a newly reserved directory.
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        output=Path(tmp)/'orders.sqlite'
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(output)) as dst:
            src.execute('PRAGMA trusted_schema=OFF')
            src.execute('PRAGMA query_only=ON')
            src.execute('BEGIN')
            tables={row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'turns' not in tables or src.execute('PRAGMA quick_check').fetchone()!=('ok',):
                raise ValueError('Expected a readable MnemeDock database')
            with dst:
                for name,schema in TABLES.items():
                    dst.execute(f'CREATE TABLE {name}({schema})')
                    if name not in tables:
                        continue
                    cols=[r[1] for r in dst.execute(f'PRAGMA table_info({name})')]
                    columns=','.join(cols)
                    marks=','.join('?' for _ in cols)
                    where=' WHERE result IS NOT NULL' if name=='turns' else ''
                    rows=src.execute(f'SELECT {columns} FROM {name}{where} ORDER BY rowid')
                    counts[name]=dst.executemany(f'INSERT INTO {name}({columns}) VALUES({marks})',rows).rowcount
            if dst.execute('PRAGMA integrity_check').fetchone()!=('ok',):
                raise ValueError('Incomplete transfer')
            for name,n in counts.items():
                if dst.execute(f'SELECT count(*) FROM {name}').fetchone()[0]!=n:
                    raise ValueError('Row count mismatch')
        output.chmod(0o600)
        destination.mkdir(mode=0o700)
        try:
            os.replace(output,destination/'orders.sqlite')
        except OSError:
            destination.rmdir()
            raise
    return counts


def main(home,args):
    if len(args)==2 and args[0]=='--export-personal':
        counts=transfer(home/'orders.sqlite',args[1])
    elif len(args)==3 and args[0]=='--import-personal':
        counts=transfer(Path(args[1])/'orders.sqlite',args[2])
    else:
        raise ValueError('--export-personal NEW_DIR or --import-personal SOURCE_DIR NEW_DIR')
    print('私人資料已複製，未加密，不含工作權限。請核對筆數。',counts)
