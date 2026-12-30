"""主機明確選用的本機技能清單。只公開摘要，不自動探索。

移植自 #14 d780ae2 的 catalog_io / skill_catalog。僅傳摘要與相對參考，
不安裝或執行技能。主機負責目錄授權、工作區與路由核對、批准和唯一派工。
"""
import hashlib
import json
import os
import re
import stat
from pathlib import Path


def read_bytes(root, relative, limit):
    if (os.name != 'posix' or not isinstance(root, Path) or not root.is_absolute()
            or not isinstance(relative, str) or len(relative) > 512
            or any(c in relative for c in ('\\', ':', '\0'))
            or type(limit) is not int or not 0 < limit <= 524288):
        raise ValueError
    parts = relative.split('/')
    if any(p in ('', '.', '..') for p in parts) or '..' in root.parts:
        raise ValueError
    directory = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = None
    try:
        fd = os.open('/', directory)
        for part in (*root.parts[1:], *parts[:-1]):
            child = os.open(part, directory, dir_fd=fd)
            os.close(fd)
            fd = child
        file = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file, 'rb') as stream:
            info = os.fstat(file)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError
            data = stream.read(limit+1)
            if len(data) > limit or len(data) != info.st_size:
                raise ValueError
            return data
    except OSError:
        raise ValueError('無法核對技能檔案') from None
    finally:
        if fd is not None:
            os.close(fd)


ROUTES = {'github.read':'gh', 'research.public':'public_search',
          'media.local':'local_editor', 'text.local':'builtin'}
REF = ('skill_id', 'version', 'source_sha256', 'wrapper_sha256')
FIELDS = {*REF, 'display_name', 'required_capabilities', 'origin', 'status',
          'source_relative_path', 'wrapper_relative_path'}


def route(required, verified):
    if type(required) is not list or len(required) > len(ROUTES):
        raise ValueError
    result = {}
    for name in required:
        if (type(name) is not str or name not in ROUTES or name in result
                or (name, ROUTES[name]) not in verified):
            raise ValueError
        result[name] = ROUTES[name]
    return dict(sorted(result.items()))


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


class Catalog:
    def __init__(self, root, verified=(('text.local','builtin'),)):
        self.root = root
        self.verified = frozenset(verified)

    def _entries(self):
        raw = read_bytes(self.root, 'catalog.json', 524288)
        try:
            rows = json.loads(raw.decode(), object_pairs_hook=unique)
        except RecursionError:
            raise ValueError from None
        if type(rows) is not list or len(rows) > 256:
            raise ValueError
        result = {}
        for row in rows:
            if (type(row) is not dict or set(row) != FIELDS or row['status'] != 'enabled'
                    or not all(type(row[k]) is str for k in FIELDS-{'required_capabilities'})
                    or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}', row['skill_id'])
                    or not re.fullmatch('[0-9A-Za-z][0-9A-Za-z._+-]{0,47}', row['version'])
                    or not re.fullmatch('[a-zA-Z0-9_-]{1,48}', row['origin'])
                    or not 1 <= len(row['display_name'].strip()) <= 80
                    or len(row['display_name']) > 80 or not row['display_name'].isprintable()
                    or row['wrapper_relative_path'] != f".agents/skills/{row['skill_id']}/SKILL.md"
                    or row['skill_id'] in result):
                raise ValueError
            routes = route(row['required_capabilities'], self.verified)
            for kind in ('source','wrapper'):
                name = row[kind+'_relative_path']
                if not name.lower().endswith(('.md', '.txt')) or not name.isprintable():
                    raise ValueError
                content = read_bytes(self.root, name, 32768)
                if not content.decode().strip() or b'\0' in content:
                    raise ValueError
                if hashlib.sha256(content).hexdigest() != row[kind+'_sha256']:
                    raise ValueError
            result[row['skill_id']] = row, routes
        return result

    @staticmethod
    def _summary(row):
        # 摘要綁核准時的來源與路徑，但不顯示路徑或私人原文。
        return dict({k:row[k] for k in (*REF, 'display_name','required_capabilities')},
                    digest=_digest(row))

    def list(self, query='', limit=10, cursor=0):
        if (type(query) is not str or len(query)>80 or type(limit) is not int
                or not 1 <= limit <= 20 or type(cursor) is not int or not 0 <= cursor <= 256):
            raise ValueError
        items = [self._summary(r) for _, (r, _) in sorted(self._entries().items())
                 if any(query.casefold() in s.casefold() for s in
                        (r['skill_id'], r['display_name'], *r['required_capabilities']))]
        end = cursor+limit
        return dict(items=items[cursor:end], next=end if end<len(items) else None)

    def resolve(self, skill_id, version):
        entry = self._entries().get(skill_id) if type(skill_id) is str else None
        if not entry or entry[0]['version'] != version:
            raise ValueError
        return self._summary(entry[0])

    def freeze(self, picks):
        if type(picks) is not list or not 1 <= len(picks) <= 4:
            raise ValueError
        entries = self._entries()
        selected = {}
        for pair in picks:
            if type(pair) not in (list,tuple) or len(pair)!=2 or not all(type(x) is str for x in pair):
                raise ValueError
            ident, version = pair
            if ident in selected or ident not in entries:
                raise ValueError
            row, routes = entries[ident]
            if row['version'] != version:
                raise ValueError
            selected[ident] = dict({k:row[k] for k in REF}, routes=routes, digest=_digest(row))
        return [selected[k] for k in sorted(selected)]

    @staticmethod
    def tools():
        """只提供給已核對範圍的本機呼叫者，不註冊全域工具或開啟連接埠。"""
        def tool(name, properties, required=()):
            return dict(name=name, inputSchema=dict(type='object', properties=properties,
                        required=list(required), additionalProperties=False))
        return [tool('skill_list', dict(query=dict(type='string', maxLength=80),
                                       limit=dict(type='integer', minimum=1, maximum=20),
                                       cursor=dict(type='integer', minimum=0, maximum=256))),
                tool('skill_resolve', dict(skill_id=dict(type='string', maxLength=64),
                                           version=dict(type='string', maxLength=48)),
                     ('skill_id','version'))]

    def call(self, name, args):
        if type(args) is dict:
            if name == 'skill_list' and set(args) <= {'query', 'limit', 'cursor'}:
                return self.list(**args)
            if name == 'skill_resolve' and set(args) == {'skill_id', 'version'}:
                return self.resolve(**args)
        raise ValueError('不支援的技能查詢')


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def from_env():
    """主機明確啟用後只用當前專案的 catalog.json。環境值不可指定任意路徑。"""
    if os.getenv('DOCK_SKILL_CATALOG') != 'yes':
        return None
    root = Path.cwd()
    git = root/'.git'
    if (os.name != 'posix' or root == Path.home() or root == root.parent
            or git.is_symlink() or not (git.is_file() or git.is_dir())):
        raise ValueError('請在已授權的專案根目錄啟用技能')
    return Catalog(root)


def bind(job, catalog, skills):
    """由主機在計算 payload 與工單 ID 前呼叫，只允許現有 build 路由。"""
    model = job.get('build_route')
    if (not isinstance(catalog, Catalog) or catalog.root != Path.cwd()
            or job.get('role', 'build') != 'build' or job.get('worker') != 'opencode'
            or job.get('provider') != 'magpie' or not isinstance(model, str)
            or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}', model)
            or not job.get('conversation') or not job.get('operation')):
        raise ValueError('技能需要已核對的工作區、對話與建置路由')
    refs = catalog.freeze(skills)
    tools = {k:v for ref in refs for k,v in ref['routes'].items()}
    mcp = []
    if os.getenv('DOCK_MCP') == 'yes':
        mcp.append('guide')
        if os.getenv('DOCK_MCP_SEARCH') == 'yes':
            mcp.append('public_search')
    endpoint = os.getenv('DOCK_API_BASE', 'http://127.0.0.1:3425/v1').rstrip('/')
    scope = dict(workspace=_digest(str(catalog.root)), role='build', provider='magpie',
                 worker='opencode', model=model, tools=tools, mcp=mcp, gateway=_digest(endpoint))
    return dict(selected_skill_refs=refs, skill_scope=scope)


def check(job, catalog, *, model, provider, direct=True, armed=False):
    """批准前後與另開前都重新核對。原工單未選技能時不碰目錄。"""
    if 'selected_skill_refs' not in job and 'skill_scope' not in job:
        return []
    refs = job.get('selected_skill_refs')
    if (type(refs) is not list or not 1 <= len(refs) <= 4
            or not all(isinstance(r, dict) for r in refs)
            or direct is not True or armed is not False
            or provider != job.get('provider') or model != job.get('build_route')):
        raise ValueError('技能僅允許已核對的主機直接批准')
    pairs = [(r.get('skill_id'), r.get('version')) for r in refs]
    binding = bind(job, catalog, pairs)
    if any(job.get(k) != v for k,v in binding.items()):
        raise ValueError('技能或執行範圍已改變，請重建草稿')
    return ['.agents/skills/'+r['skill_id']+'/SKILL.md' for r in refs]
