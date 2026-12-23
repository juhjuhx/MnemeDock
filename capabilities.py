"""Explicit query only. Search never receives topic history or repo content."""
from dataclasses import dataclass
import html
import json
import os
import urllib.parse
import urllib.request


@dataclass(frozen=True)
class Capability:
    name: str
    enabled: bool
    reason: str | None = None


def search_enabled():
    provider=os.getenv('DOCK_SEARCH','wiki')
    enabled=os.getenv('WEB_SEARCH_ENABLED')=='1' and (provider=='wiki' or
        (provider=='brave' and bool(os.getenv('BRAVE_SEARCH_KEY'))))
    return Capability(provider,bool(enabled),None if enabled else '請在 Setup 開啟搜尋並檢查金鑰')


def image_enabled():
    return Capability('image',False,'未授權圖片生成後端')


def image_generate(prompt):
    return dict(status='CAPABILITY_DISABLED',reason=image_enabled().reason)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def search_once(query):
    cap=search_enabled()
    if not cap.enabled:
        return dict(status='DISABLED',results=[],reason=cap.reason)
    if not isinstance(query,str) or not 1<=len(query.strip())<=300:
        raise ValueError
    headers={'User-Agent':'MnemeDock/0.3 (https://github.com/juhjuhx/MnemeDock)'}
    if cap.name=='wiki':
        url='https://zh.wikipedia.org/w/api.php?'+urllib.parse.urlencode(
            dict(action='query',format='json',generator='search',gsrsearch=query,
                 gsrlimit=5,prop='extracts',exintro=1,explaintext=1,exchars=400,exlimit=5))
    else:
        headers['X-Subscription-Token']=os.environ['BRAVE_SEARCH_KEY']
        url='https://api.search.brave.com/res/v1/web/search?'+urllib.parse.urlencode(dict(q=query,count=5))
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
    with client.open(urllib.request.Request(url,headers=headers),timeout=15) as r:
        data=json.loads(r.read(1000000))
    if 'error' in data:
        raise ValueError
    if cap.name=='wiki':
        rows=sorted(data.get('query',{}).get('pages',{}).values(),key=lambda x:x.get('index',0))
        results=[dict(title=x['title'],snippet=x.get('extract','')[:400],
                      url='https://zh.wikipedia.org/?curid='+str(int(x['pageid']))) for x in rows]
    else:
        results=[dict(title=html.unescape(x['title'])[:200],snippet=html.unescape(x.get('description',''))[:400],
                      url=x['url']) for x in data.get('web',{}).get('results',[]) if x['url'].startswith('https://')]
    return dict(status='OK',source=cap.name,results=results[:5])
