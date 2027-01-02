"""Two-person/device confirmation for a single host-selected job. No network listener here."""
from dataclasses import asdict, dataclass
import math
import re
from types import MappingProxyType
import hashlib
import json
import os
import signal
import secrets
import subprocess
import time


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS gates(
        job TEXT PRIMARY KEY, ticket TEXT UNIQUE, spec TEXT, code_hash TEXT,
        expires INTEGER, failures INTEGER DEFAULT 0, phase TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS timeline(
        seq INTEGER PRIMARY KEY, job TEXT, phase TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS patches(
        job TEXT PRIMARY KEY, digest TEXT, diff TEXT, extra TEXT)""")


def record(db,key,phase):
    db.execute('INSERT INTO timeline(job,phase) VALUES(?,?)',(key,phase))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def intact(db,key):
    row=db.execute('SELECT payload FROM jobs WHERE id=?',(key,)).fetchone()
    return bool(row and digest(row[0])==key)


def gate(db,key,spec):
    db.execute('BEGIN IMMEDIATE')
    row=db.execute('SELECT state FROM jobs WHERE id=?',(key,)).fetchone()
    if not row or row[0]!='REQUESTED' or not intact(db,key):
        raise ValueError('Request withdrawn')
    now=int(time.time())
    active=db.execute("SELECT 1 FROM gates WHERE expires>? AND phase IN ('WAITING','APPROVED')",(now,)).fetchone()
    if active:
        raise ValueError('A confirmation is already active')
    ticket=secrets.token_hex(16)
    code=secrets.token_hex(6)
    db.execute("INSERT OR REPLACE INTO gates VALUES(?,?,?,?,?,0,'WAITING')",
               (key,ticket,json.dumps(spec,ensure_ascii=False),digest(ticket+code),now+300))
    record(db,key,'WAITING')
    return ticket,code


@dataclass(frozen=True)
class ReceiptView:
    """Public execution facts. Approval and replay are never inferred from output."""
    job_id: str
    worker: str
    phase: str
    exit_code: int | None
    duration_s: float | None

    @classmethod
    def project(cls, job, gate_phase):
        def mapping(raw):
            try:
                data = json.loads(raw or '{}')
            except (TypeError, ValueError, RecursionError):
                return {}
            return data if isinstance(data, dict) else {}

        phase = job['state']
        if phase == 'REQUESTED' and gate_phase in ('WAITING','APPROVED','CANCELLED','EXPIRED'):
            phase = gate_phase
        elif phase not in ('DRAFT','REQUESTED','LAUNCH_REPORTED','WORKING','RUNNING','TURN_ENDED',
                           'CANCELLED','FAILED','REVIEW_PENDING','COMPLETED','UNKNOWN_EXTERNAL_STATE'):
            phase = 'UNKNOWN_EXTERNAL_STATE'
        worker = mapping(job['payload']).get('worker')
        if worker not in ('opencode','codex','orca','mira','paseo'):
            worker = 'unknown'
        receipt = mapping(job['receipt'])
        code, seconds = receipt.get('exit_code'), receipt.get('duration_s')
        if type(code) is not int or not -(2**31) <= code < 2**31:
            code = None
        if type(seconds) not in (float, int) or not 0 <= seconds <= 2**53 or not math.isfinite(seconds):
            seconds = None
        return cls(job['id'], worker, phase, code, seconds)


def inspect(db,key,after_seq=0):
    row=db.execute("SELECT ticket,spec,expires,phase FROM gates WHERE job=?",(key,)).fetchone()
    history=db.execute("SELECT phase,stamp FROM timeline WHERE job=? ORDER BY seq DESC LIMIT 25",(key,)).fetchall()
    patch=db.execute("SELECT digest,diff,extra FROM patches WHERE job=?",(key,)).fetchone()
    result=dict(events=[list(r) for r in history],patch=dict(patch) if patch else None)
    result['timeline']=[dict(r) for r in db.execute(
        'SELECT seq,phase,stamp FROM timeline WHERE job=? AND seq>? ORDER BY seq LIMIT 100',(key,int(after_seq)))]
    job=db.execute('SELECT * FROM jobs WHERE id=?',(key,)).fetchone()
    result['job']=dict(job) if job else None
    if row:
        result['phase']='EXPIRED' if row[3] in ('WAITING','APPROVED') and row[2]<=time.time() else row[3]
    if row and row[3] in ('WAITING','APPROVED') and row[2]>time.time():
        result.update(ticket=row[0],spec=json.loads(row[1]),expiry=row[2],phase=row[3])
    if job:
        result['execution']=asdict(ReceiptView.project(job,result.get('phase')))
    return result


def decide(db,key,ticket,code):
    db.execute('BEGIN IMMEDIATE')
    row=db.execute("""SELECT code_hash,failures FROM gates JOIN jobs ON gates.job=jobs.id
        WHERE job=? AND ticket=? AND phase='WAITING' AND expires>? AND jobs.state='REQUESTED'""",
        (key,ticket,time.time())).fetchone()
    if not row or not intact(db,key):
        return 'STALE'
    if not secrets.compare_digest(digest(ticket+code.strip()),row[0]):
        phase='CANCELLED' if row[1]>=2 else 'WAITING'
        db.execute("UPDATE gates SET phase=?,failures=failures+1 WHERE job=?",(phase,key))
        record(db,key,'CODE_REJECTED')
        return 'BAD_CODE'
    db.execute("UPDATE gates SET phase='APPROVED',code_hash='' WHERE job=?",(key,))
    record(db,key,'APPROVED')
    return 'APPROVED'


def host_approve(db,key,spec):
    """Record a Hub-admin-confirmed approval in the existing one-job gate.

    The caller must already hold BEGIN IMMEDIATE and enforce the authenticated
    Hub-admin confirmation. This keeps adapter approval in the existing gate
    table while binding it to a canonical, immutable execution spec.
    """
    if not db.in_transaction:
        raise RuntimeError('host approval requires an active transaction')
    row=db.execute('SELECT state FROM jobs WHERE id=?',(key,)).fetchone()
    if not row or row[0]!='REQUESTED' or not intact(db,key):
        raise ValueError('Request withdrawn')
    encoded=json.dumps(spec,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    now=int(time.time())
    active=db.execute("SELECT job,ticket,spec,phase FROM gates WHERE expires>? AND phase IN ('WAITING','APPROVED')",
                      (now,)).fetchone()
    if active:
        if active[0]==key and active[3]=='APPROVED' and active[2]==encoded:
            return active[1]
        raise ValueError('A different confirmation is active')
    ticket=secrets.token_hex(16)
    db.execute("INSERT OR REPLACE INTO gates VALUES(?,?,?,?,?,0,'APPROVED')",
               (key,ticket,encoded,'',now+300))
    record(db,key,'WAITING')
    record(db,key,'APPROVED')
    return ticket


def stop(db,key):
    if db.execute("UPDATE gates SET phase='CANCELLED' WHERE job=? AND phase IN ('WAITING','APPROVED')",(key,)).rowcount:
        record(db,key,'CANCELLED')


def invalidate_pending(db):
    """A new login session must never inherit phone approvals."""
    db.execute('BEGIN IMMEDIATE')
    for row in db.execute("SELECT job FROM gates WHERE phase IN ('WAITING','APPROVED')").fetchall():
        stop(db,row[0])


# Only host-selected direct adapters. No discovery or automatic fallback.
_WORKERS = MappingProxyType({
    'codex': ('codex','exec','--sandbox','workspace-write'),
    'opencode': ('opencode','run'),
})


def agent_options(configured, provider, model, requests=()):
    """A request is not permission to execute. Never expose route credentials."""
    out=[]
    for worker in _WORKERS:
        if worker!=configured and worker not in requests:
            continue
        free_label=(worker==configured=='opencode' and provider=='magpie'
                    and isinstance(model,str) and model.endswith(':free'))
        out.append(dict(worker=worker,configured=worker==configured,
                        budget='provider_free_label' if free_label else 'unknown',
                        requires_approval=True))
    return sorted(out,key=lambda option:not option['configured'])


@dataclass(frozen=True)
class DirectRequest:
    worker: str
    provider: str
    model: str
    prompt: str

    def argv(self) -> list[str]:
        base = _WORKERS.get(self.worker)
        if base is None:
            raise ValueError('Unknown agent or provider')
        if not self.model or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}',self.model):
            raise ValueError('Set MAGPIE_BUILD_MODEL to a gateway model ID')
        target = self.model
        if self.worker == 'opencode':
            if not re.fullmatch(r'[a-zA-Z0-9_-]+',self.provider):
                raise ValueError('Unknown agent or provider')
            target = self.provider+'/'+self.model
        return [*base,'--model',target,self.prompt]


class DirectRunner:
    """Run the direct CLI in its own POSIX session, retaining the run interface."""

    @staticmethod
    def run(argv, *, env, timeout, check=False, cwd=None):
        if os.name!='posix':
            return subprocess.run(argv,env=env,timeout=timeout,check=check,cwd=cwd)
        with subprocess.Popen(argv,env=env,start_new_session=True,cwd=cwd) as proc:
            try:
                code=proc.wait(timeout=timeout)
            except BaseException:
                try:
                    os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise
            result=subprocess.CompletedProcess(argv,code)
            if check:
                result.check_returncode()
            return result


def consume(db,key,ticket,spec):
    db.execute('BEGIN IMMEDIATE')
    row=db.execute("SELECT spec FROM gates WHERE job=? AND ticket=? AND phase='APPROVED' AND expires>?",
                   (key,ticket,time.time())).fetchone()
    if not row or json.loads(row[0])!=spec or not intact(db,key):
        return False
    if db.execute("""UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE',receipt=?
            WHERE id=? AND state='REQUESTED' AND receipt IS NULL""",
            (json.dumps({'adapter':'direct'}),key)).rowcount!=1:
        return False
    db.execute("UPDATE gates SET phase='CONSUMED' WHERE job=?",(key,))
    record(db,key,'LAUNCH_INTENT')
    return True


def wait(ledger,key,spec,recheck):
    with ledger() as db:
        ticket,code=gate(db,key,spec)
    print('單次批准碼（五分鐘）',code,flush=True)
    try:
        for _ in range(300):
            with ledger() as db:
                row=db.execute("SELECT phase FROM gates WHERE job=? AND ticket=? AND expires>?",
                               (key,ticket,time.time())).fetchone()
            if not row or row[0]=='CANCELLED':
                return False
            if row[0]=='APPROVED':
                if not recheck():
                    return False
                with ledger() as db:
                    return consume(db,key,ticket,spec)
            time.sleep(1)
        return False
    finally:
        with ledger() as db:
            if db.execute("UPDATE gates SET phase='CANCELLED' WHERE ticket=? AND phase IN ('WAITING','APPROVED')",(ticket,)).rowcount:
                record(db,key,'CANCELLED')


def capture(job):
    # Only tracked changes. New files are listed but their contents are never copied.
    def git(*args):
        return subprocess.check_output(['git',*args],timeout=15,stderr=subprocess.PIPE)
    raw=git('diff','--no-ext-diff','--no-textconv',job['base'],'--')
    names=git('ls-files','--others','--exclude-standard','-z')
    extra=[x.decode('utf8','replace') for x in names.split(b'\0') if x]
    if len(raw)>128000 or len(names)>8000:
        raise ValueError('Patch too large')
    return hashlib.sha256(raw).hexdigest(),raw.decode('utf8','replace'),json.dumps(extra,ensure_ascii=False)
