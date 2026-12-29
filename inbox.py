"""Versioned inbox using only Hub's existing studio read / compare-and-set API."""
import http.client
import json
import re
import secrets
import os
from pathlib import Path
from contextlib import contextmanager
import tempfile


@contextmanager
def exclusive(key):
    checked(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key))
    # Only the Mac adapter can run external work. Never unlink a live lock.
    if os.name!='posix':
        yield
        return
    import fcntl
    root=Path(tempfile.gettempdir())/('mneme-inbox-'+str(os.getuid()))
    root.mkdir(mode=0o700,exist_ok=True)
    checked(not root.is_symlink() and root.stat().st_uid==os.getuid() and not root.stat().st_mode & 0o077)
    fd=os.open(root/key,os.O_NOFOLLOW|os.O_CREAT|os.O_RDWR,0o600)
    try:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('busy') from None
        yield
    finally:
        os.close(fd)


MODEL='openrouter/nvidia/nemotron-3.5-super-vl:free'
KINDS=('note','task','plan','writing','research','review')
ROOT='MnemeDock.QR2/'
INDEX=ROOT+'Inbox'


def reserved(topic):
    """Use the same whitespace normalization as workspace.plan."""
    return isinstance(topic,str) and topic.strip().startswith(ROOT)


def checked(value):
    if not value:
        raise ValueError('Invalid input or stale revision')


def capture_fields(obj):
    checked(isinstance(obj,dict) and isinstance(obj.get('id'),str) and re.fullmatch('[a-f0-9]{32}',obj['id']))
    checked(obj.get('kind') in KINDS and type(obj.get('submit')) is bool)
    for field,limit in [('title',100),('body',12000)]:
        value=obj.get(field)
        checked(isinstance(value,str) and value.strip() and len(value)<=limit and '\0' not in value)
    return {k:obj[k] for k in ('id','title','body','kind','submit')}


def pack(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))


class Inbox:
    def __init__(self,studio):
        self.studio=studio

    def call(self,topic,**args):
        r=self.studio(dict(op='studio',topic=topic,**args))
        if not isinstance(r,dict) or r.get('status') in ('READ_ONLY','DISABLED'):
            raise PermissionError()
        return r

    def pages(self):
        row=self.call(INDEX)
        while True:
            data=json.loads(row['body'] or '[]')
            if isinstance(data,list):  # original flat index
                yield row['version'],data,None
                return
            previous=data['previous']
            checked(type(previous) is int and 0<previous<row['version'])
            yield row['version'],data['keys'],previous
            row=self.call(INDEX,restore=previous)

    def get(self,key,version=None,*,summary=False):
        checked(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key))
        row=self.call(ROOT+key)
        if version is not None and version!=row['version']:
            row=self.call(ROOT+key,restore=version)
        checked('body' in row)
        if not row['body']:
            return None
        item=json.loads(row['body'])
        checked(item['id']==key)
        if summary:
            return dict(version=row['version'], **{k:item[k] for k in ('id','title','status','kind')})
        if 'parts' in item:
            item['result']=''.join(self.call(ROOT+key+'/'+name)['body'] for name in item.pop('parts'))
        return dict(item,version=row['version'])

    def list(self,before=0,*,summary=False):
        checked(type(before) is int and before>=0)
        found=[]
        for _,keys,_ in self.pages():
            found.extend(keys[before:before+20-len(found)])
            if len(found)==20:
                break
            before=max(0,before-len(keys))
        return [self.get(key,summary=summary) for key in found]

    def put(self,item):
        data=dict(item)
        previous=data.pop('version',0)
        if len(pack(data))>29500:
            text=data.pop('result')
            data['parts']=[]
            for pos in range(0,len(text),28000):
                name=secrets.token_hex(8)
                checked(self.call(ROOT+item['id']+'/'+name,body=text[pos:pos+28000],version=0).get('version')==1)
                data['parts'].append(name)
        checked(len(pack(data))<=30000)
        row=self.call(ROOT+item['id'],body=pack(data),version=previous)
        checked(row.get('version')==previous+1)
        return dict(item,version=row['version'])

    def capture(self,obj):
        fields=capture_fields(obj)
        submit=fields.pop('submit')
        key=fields['id']
        for _ in range(4):
            item=self.get(key)
            if item:
                checked(all(item[k]==v for k,v in fields.items()))
                if not submit or item['status']!='DRAFT':
                    break
            try:
                item=self.put(dict(item or fields,status='PENDING' if submit else 'DRAFT',result=''))
                break
            except ValueError:
                if not self.get(key): raise
        else:
            raise ValueError('concurrent updates')
        # Publish only after durable data. A replay also repairs interrupted indexing.
        for _ in range(8):
            pages=self.pages()
            version,keys,previous=next(pages)
            if key in keys or any(key in older for _,older,_ in pages):
                return item
            value=pack([key]+keys if not previous else dict(previous=previous,keys=[key]+keys))
            if len(value)>30000:
                # Pin an immutable revision when this page fills.
                value=pack(dict(previous=version,keys=[key]))
            if self.call(INDEX,body=value,version=version).get('version')==version+1:
                return item
        raise ValueError('busy')

    def admin(self,obj,run):
        with exclusive(obj['id']):
            return self._admin(obj,run)

    def _admin(self,obj,run):
        item=self.get(obj['id'])
        checked(item and item['version']==obj['version'])
        action=obj['action']
        if action=='save':
            checked(isinstance(obj['result'],str) and 0<len(obj['result'])<=200000)
            return self.put(dict(item,result=obj['result'],status='DONE'))
        if obj.get('confirmed') is not True:
            raise PermissionError()
        checked((action=='run' and item['status'] in ('DRAFT','PENDING')) or
                (action=='retry' and item['status'] in ('UNKNOWN','FAILED')))
        # Commit before any external call. A crash is deliberately not replayable.
        claimed=self.put(dict(item,status='UNKNOWN',attempt=secrets.token_hex(16)))
        try:
            output=run(item)
            checked(isinstance(output,str) and output.strip() and len(output)<=200000)
        except (ValueError,RuntimeError) as exc:
            reason=str(exc) if str(exc) in ('401','429','DISABLED','ROUTE_MISMATCH') else '來源不可用或輸出超過限制'
            return self.put(dict(claimed,status='FAILED',error=reason))
        except Exception:
            return claimed
        return self.put(dict(claimed,result=output,status='DONE',error=''))

    def dispatch(self,obj,run=None):
        action=obj['action']
        if action=='list': return self.list(obj.get('before',0))
        if action=='get': return self.get(obj['id'],obj.get('version'))
        if action=='capture': return self.capture(obj)
        if action=='save': return self.admin(obj,None)
        if run is None: raise PermissionError()
        return self.admin(obj,run)


def execute(item):
    if item['kind'] in ('review','research'):
        import research
        return research.report(item['kind'],item['body'].strip())
    if item['kind']=='task':
        return '\n'.join('- [ ] '+s.strip() for s in item['body'].splitlines() if s.strip())
    instruction='產出可直接使用的文件草稿' if item['kind']=='writing' else '整理成目標、步驟、風險、待確認事項'
    prompt=instruction+'。繁體中文 Markdown，不超過 500 字。\n'+item['title']+'\n'+item['body']
    conn=http.client.HTTPConnection('127.0.0.1',3425,timeout=90)
    try:
        conn.request('GET','/v1/models')
        catalog=conn.getresponse()
        if catalog.status in (401,429): raise RuntimeError(str(catalog.status))
        if catalog.status!=200: raise RuntimeError('DISABLED')
        available=json.loads(catalog.read(2000000)).get('data',[])
        if not any(row.get('id')==MODEL for row in available):
            raise RuntimeError('DISABLED')
        req=dict(model=MODEL,messages=[dict(role='user',content=prompt)],max_tokens=1800,stream=False)
        conn.request('POST','/v1/chat/completions',pack(req).encode(),{'Content-Type':'application/json'})
        res=conn.getresponse()
        if res.status in (401,429): raise RuntimeError(str(res.status))
        if res.status!=200: raise OSError()
        data=json.loads(res.read(1000000))
        if data.get('model') not in (MODEL,MODEL.split('/',1)[1]): raise RuntimeError('ROUTE_MISMATCH')
        return data['choices'][0]['message']['content']
    except ConnectionRefusedError:
        raise RuntimeError('DISABLED') from None
    finally:
        conn.close()
