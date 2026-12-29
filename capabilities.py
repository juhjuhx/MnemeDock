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
    enabled=os.getenv('WEB_SEARCH_ENABLED')=='1' and (provider in ('wiki','free','searx') or
        (provider=='brave' and bool(os.getenv('BRAVE_SEARCH_KEY'))))
    return Capability(provider,bool(enabled),None if enabled else '請在 Setup 開啟搜尋並檢查金鑰')


def image_enabled():
    enabled=bool(os.getenv('DOCK_IMAGE_BASE') and os.getenv('DOCK_IMAGE_MODEL') and os.getenv('DOCK_ALLOW_IMAGES')=='yes')
    return Capability('image',enabled,None if enabled else '未授權圖片生成後端')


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
    if cap.name in ('free','searx'):
        return federated(query,cap.name)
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


def engine(name,q):
    def fetch(url,**args):
        req=urllib.request.Request(url+'?'+urllib.parse.urlencode(args),
            headers={'User-Agent':'MnemeDock/0.4 (https://github.com/juhjuhx/MnemeDock)'})
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
        with client.open(req,timeout=7) as response:
            return json.loads(response.read(1500000))
    if name in ('bing','duckduckgo'):
        from ddgs import DDGS
        data=DDGS(timeout=7).text(q,backend=name,max_results=4)
        return [(x['title'],x.get('body',''),x['href']) for x in data]
    if name=='Wikipedia':
        data=fetch('https://zh.wikipedia.org/w/api.php',action='query',format='json',
                   list='search',srsearch=q,srlimit=4)
        import re
        return [(x['title'],re.sub('<[^>]+>','',x['snippet']),
                'https://zh.wikipedia.org/?curid='+str(x['pageid'])) for x in data['query']['search']]
    if name=='GitHub':
        data=fetch('https://api.github.com/search/repositories',q=q,per_page=4)
        return [(x['full_name'],x.get('description'),x['html_url']) for x in data['items']]
    if name=='Hacker News':
        data=fetch('https://hn.algolia.com/api/v1/search',query=q,tags='story',hitsPerPage=4)
        return [(x.get('title'),x.get('story_text'),x.get('url')) for x in data['hits']]
    data=fetch('http://127.0.0.1:8080/search',q=q,format='json')
    return [(x['title'],x.get('content'),x['url']) for x in data['results'][:10]]


def federated(q,mode):
    from concurrent.futures import ThreadPoolExecutor
    sources=['SearXNG'] if mode=='searx' else ['Wikipedia','GitHub','Hacker News']
    if mode=='free':
        from importlib.util import find_spec
        if find_spec('ddgs'):
            sources+=['bing','duckduckgo']
    results,errors,seen=[],[],set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks={name:pool.submit(engine,name,q) for name in sources}
        for name,future in tasks.items():
            try:
                for title,desc,url in future.result():
                    if not title or not url or not url.startswith('https://') or url in seen:
                        continue
                    seen.add(url)
                    results.append(dict(title=html.unescape(title)[:180],snippet=html.unescape(desc or '')[:450],
                                        url=url,source=name))
            except Exception:
                errors.append(name)
    return dict(status='OK' if len(errors)<len(sources) else 'UNAVAILABLE',
                results=results,errors=errors,source=mode)
