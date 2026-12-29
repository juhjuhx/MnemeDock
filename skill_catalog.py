"""主機明確選用的本機技能清單。只公開摘要，不讀取家目錄或自動探索。"""
import hashlib
import json
import re

from catalog_io import read_bytes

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
    def __init__(self, root, verified):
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
                    or row['skill_id'] in result):
                raise ValueError
            routes = route(row['required_capabilities'], self.verified)
            for kind in ('source','wrapper'):
                content = read_bytes(self.root, row[kind+'_relative_path'], 32768)
                if hashlib.sha256(content).hexdigest() != row[kind+'_sha256']:
                    raise ValueError
            result[row['skill_id']] = row, routes
        return result

    @staticmethod
    def _summary(row):
        return {k:row[k] for k in (*REF, 'display_name','required_capabilities')}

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
            if (row['version'] != version or
                    row['wrapper_relative_path'] != f'.agents/skills/{ident}/SKILL.md'):
                raise ValueError
            selected[ident] = dict({k:row[k] for k in REF}, routes=routes)
        return [selected[k] for k in sorted(selected)]
