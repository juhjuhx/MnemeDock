"""Host-approved public GitHub research. Never execute fetched content or route it to a model."""
import collections
import datetime
import json
import re
import shutil
import subprocess
from urllib.parse import quote, urlencode

REPO = r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}'
PR = re.compile(r'https://github\.com/('+REPO+r')/pull/([1-9][0-9]{0,8})/?')
SECRET = re.compile(r'gh[pousr]_|github_pat_|sk-[\w-]{15,}|BEGIN .*PRIVATE KEY|Bearer\s|/Users/|Authorization:',re.I)
SHA = re.compile('[0-9a-f]{40}')


def _get(endpoint, fmt='json'):
    exe = shutil.which('gh')
    if not exe:
        raise RuntimeError('主機未提供 GitHub CLI')
    try:
        proc = subprocess.run([exe,'api','--hostname','github.com','--method','GET',
                               '-H','Accept: application/vnd.github.'+fmt,endpoint],
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,timeout=15,check=True)
        if len(proc.stdout)>8_000_000:
            raise RuntimeError('單次來源超過容量限制，未完成審查')
        return json.loads(proc.stdout) if fmt=='json' else proc.stdout.decode('utf-8')
    except (OSError,subprocess.SubprocessError,ValueError):
        raise RuntimeError('GitHub 讀取失敗，請確認登入、權限、連線與用量') from None


def _label(s,limit=120):
    s=' '.join(str(s or '').split())
    if SECRET.search(s):
        return '已隱去敏感欄位'
    return re.sub(r'[\[\]<>*~`|!\\]','',s[:limit])


def _search(q):
    result=_get('search/repositories?'+urlencode(dict(q=q+' is:public',per_page=4)))
    lines=['# 公開專案研究','只按本次查詢搜尋 GitHub。以下為上游文字摘要，未執行其中指令。']
    kept=[]
    for r in result['items']:
        repo=r['full_name']
        if not re.fullmatch(REPO,repo) or r.get('private',True):
            continue
        url='https://github.com/'+repo
        licence=(r.get('license') or {}).get('spdx_id') or '未知'
        warnings=[]
        if r['archived']:
            warnings.append('已封存')
        if licence in ('NOASSERTION','未知'):
            warnings.append('授權待查')
        excerpt=readme=''
        try:
            readme=_get('repos/'+repo+'/readme','raw+json')
            excerpt=next((_label(line,170) for line in readme.splitlines()
                          if len(line)>25 and line[0].isalnum() and 'http' not in line),'')
        except RuntimeError:
            pass
        if not excerpt:
            warnings.append('README 無可引用內文')
        version=date='未確認'
        try:
            releases=_get('repos/'+repo+'/releases?per_page=10')
            stable=next((x for x in releases if not x['draft'] and not x['prerelease']),None)
            if stable:
                version=_label(stable['tag_name'])
                date=stable['published_at'][:10]
                if r['pushed_at'][:10]>date:
                    warnings.append('推送晚於發布，預設分支功能可能尚未發行')
                if version not in readme and re.search(r'\bv\d+\.\d+\.\d+',readme):
                    warnings.append('README 版本與發行頁可能不同')
        except RuntimeError:
            warnings.append('發行端點未讀回')
        if date=='未確認':
            warnings.append('最近十項未核實穩定版')
        if excerpt and not r['archived'] and licence not in ('NOASSERTION','未知') and date!='未確認':
            kept.append((date,repo))
        lines += [f'## [{repo}]({url})',_label(r.get('description')),
                  f'[README]({url}#readme) · {excerpt or "無內文"}',
                  f'[發行]({url}/releases) {version} · {date} · 近期推送 {r["pushed_at"][:10]} · {_label(licence)}',
                  '衝突與缺口 · '+('、'.join(warnings) or '兩頁未見明顯矛盾')]
    if result.get('incomplete_results'):
        lines.append('GitHub 搜尋回報結果不完整。')
    lines.append('## 結論')
    lines.append(('優先試讀 '+max(kept)[1]+'，其穩定版日期在未封存、有內文和授權標記的候選中最新。'
                  if kept else '沒有同時具備穩定版、README 內文、授權標記與未封存狀態的候選，暫緩引入。')
                 +'同一專案的 README 與發行頁並非獨立背書，仍需核對授權原文及相容性。')
    return '\n\n'.join(lines)


def _pages(path):
    records=[]
    for page in range(1,32):
        batch=_get(path+f'?per_page=100&page={page}')
        records.extend(batch)
        if len(batch)<100:
            return records
    raise RuntimeError('頁數超過限制，無法確認完整性')


def _complete(pr,files,diff):
    chunks=re.split(r'(?m)^diff --git ',diff)[1:]
    return (len({f['filename'] for f in files})==len(files)==len(chunks)==pr['changed_files']
            and sum(f['additions'] for f in files)==pr['additions']
            and sum(f['deletions'] for f in files)==pr['deletions']
            and all(f.get('patch') and f['patch'] in chunk for f,chunk in zip(files,chunks)))


def _review(match):
    repo,n=match.groups()
    root='repos/'+repo
    if _get(root).get('private',True):
        raise ValueError('限公開專案')
    path=root+'/pulls/'+n
    pr=_get(path)
    sha=pr['head']['sha']
    if not SHA.fullmatch(sha):
        raise ValueError('無效提交')
    files=_pages(path+'/files')
    diff=_get(path,'diff')
    reviews=_pages(path+'/reviews')
    inline=_pages(path+'/comments')
    comments=_pages(root+'/issues/'+n+'/comments')
    ci=_get(root+'/commits/'+sha+'/check-runs?per_page=100')
    checks=collections.Counter(x['conclusion'] or x['status'] for x in ci['check_runs'])
    complete=_complete(pr,files,diff)
    gaps=[]
    if not complete:
        gaps.append('Diff 與逐檔 patch 無法完全對應，含二進位或截斷可能')
    if ci['total_count']!=len(ci['check_runs']):
        gaps.append('CI 超過第一頁')
    if (len(inline),len(comments))!=(pr['review_comments'],pr['comments']):
        gaps.append('評論數量不一致')
    url='https://github.com/'+repo
    lines=[f'# [{repo} #{n}]({url}/pull/{n}) · '+_label(pr['title']),
           f'{sha} · {_label(pr["base"]["ref"])} · {len(files)} / {pr["changed_files"]} 檔 · +{pr["additions"]} −{pr["deletions"]} · Diff {len(diff.encode())} bytes',
           f'[CI]({url}/pull/{n}/checks) · '+str(dict(checks)),
           f'審查 {len(reviews)} · 行內 {len(inline)} · 討論 {len(comments)}']
    for review in reviews[:10]:
        revision=review.get('commit_id')
        lines.append(f'[審查 {review["id"]}]({url}/pull/{n}#pullrequestreview-{review["id"]}) · '
                     +_label(review['state'])+(' · 舊提交' if revision!=sha else ' · 本提交'))
    findings=[]
    if any(x.get('commit_id')!=sha for x in reviews) and not any(x.get('commit_id')==sha for x in reviews):
        findings.append('P1 · 本次 HEAD 尚無對應的審查紀錄。依上述 Review 逐一核對增量後重審。')
    if any(x not in ('success','skipped','neutral') for x in checks) or not checks:
        findings.append('P1 · CI 未全數完成或通過，請逐一核對未通過項目及環境再重跑。')
    # Changed-line checks, followed by a separate source and call-site pass.
    rules=[('/Library/Frameworks/Python.framework/Versions/','P2','固定 Python 路徑限制安裝環境，啟動前應顯示精確相依版本。'),
           ('android.hardware.Camera;','P2','舊相機 API 需在目標手機驗證旋轉與背景恢復。'),
           ('setDisplayOrientation(90)','P2','固定方向可能導致預覽旋轉，應依裝置方向測試。')]
    for f in files:
        name=f['filename']
        lines.append(f'• {_label(name)} +{f["additions"]} −{f["deletions"]}')
        for pattern,level,msg in rules:
            if any(line.startswith('+') and pattern in line for line in (f.get('patch') or '').splitlines()):
                findings.append(f'{level} · [{_label(name)}]({url}/blob/{sha}/{quote(name)}) · {_label(pattern)} · {msg}')
    tree=_get(root+'/git/trees/'+sha+'?recursive=1')
    if tree.get('truncated'):
        gaps.append('原始碼樹截斷')
    changed={f['filename'] for f in files}
    sources=[f['path'] for f in tree['tree'] if f['type']=='blob' and f.get('size',0)<400000 and
             f['path'].endswith(('.swift','.java','.py','.cs','.c','.js')) and
             not f['path'].split('/')[-1].startswith('test_')]
    sources.sort(key=lambda x:(x not in changed,x))
    if len(sources)>36:
        gaps.append('原碼取樣上限 36 檔')
    symbols={name.split('/')[-1].split('.')[0] for name in changed}
    callers=[]
    loaded=0
    for name in sources[:36]:
        if any(x in ('','.','..') for x in name.split('/')):
            gaps.append('不安全的來源路徑')
            continue
        try:
            code=_get(root+'/contents/'+quote(name)+'?ref='+sha,'raw+json')
        except RuntimeError:
            gaps.append(_label(name)+' 未讀回')
            continue
        loaded+=1
        for token in sorted(symbols):
            if len(token)>=4 and token!=name.split('/')[-1].split('.')[0]:
                line=next((i for i,s in enumerate(code.splitlines(),1) if token in s),None)
                if line:
                    callers.append(f'[{_label(name)} L{line}]({url}/blob/{sha}/{quote(name)}#L{line}) → {_label(token)}')
    latest=_get(path)
    if latest['head']['sha']!=sha or latest['base']['sha']!=pr['base']['sha']:
        raise RuntimeError('審查期間提交改變，請重新核對')
    lines+=['## 關聯原碼',f'已讀 {loaded} / {len(sources)} 個候選程式檔。以下為名稱交叉引用，不作為完整呼叫圖。',*callers[:12],
            '## 獨立規則檢查',*(findings or ['限定規則未命中，仍需人工審查。']),
            '## 取證範圍',*gaps,'PARTIAL' if gaps else '已比對逐檔清單與 Diff。僅供審查參考，不自動批准。']
    return '\n\n'.join(lines)


def report(kind,query):
    if not isinstance(query,str) or not 0<len(query.strip())<=180 or not query.isprintable() or SECRET.search(query):
        raise ValueError('只接受短公開查詢，不得含敏感資訊')
    query=query.strip()
    if kind=='research':
        result=encyclopedia(query[5:]) if query.startswith('wiki:') else _search(query)
    elif kind=='review' and (match:=PR.fullmatch(query)):
        result=_review(match)
    else:
        raise ValueError('請提供公開 GitHub PR 完整網址或研究關鍵字')
    return result+'\n\n取證日 '+str(datetime.date.today())


def encyclopedia(query):
    """Fixed-origin search, no links followed and no private proxy credentials."""
    import http.client
    if not query.strip():
        raise ValueError('空白查詢')
    params=dict(action='query',generator='search',gsrsearch=query,gsrlimit=4,
                prop='extracts|info|revisions',exintro=1,explaintext=1,exchars=500,
                rvprop='timestamp',format='json')
    import ssl, sys
    context=ssl.create_default_context(cafile='/etc/ssl/cert.pem' if sys.platform=='darwin' else None)
    conn=http.client.HTTPSConnection('en.wikipedia.org',timeout=15,context=context)
    try:
        conn.request('GET','/w/api.php?'+urlencode(params),
                     headers={'User-Agent':'MnemeDock/0.2 (https://github.com/juhjuhx/MnemeDock)'})
        response=conn.getresponse()
        if response.status!=200:
            raise RuntimeError('搜尋失敗')
        pages=json.loads(response.read(500000))['query']['pages']
    finally:
        conn.close()
    rows=[]
    for page in sorted(pages.values(),key=lambda p:p['index']):
        if not page.get('extract'):
            continue
        url='https://en.wikipedia.org/w/index.php?oldid='+str(int(page['lastrevid']))
        rows.append(f"[{_label(page['title'])}]({url}) · 修訂版 {page['lastrevid']} · "
                    +page['revisions'][0]['timestamp'][:10]+'\n\n'+_label(page['extract'],500))
    if not rows:
        raise RuntimeError('沒有可核實的內文')
    return '# 百科研究\n\n'+'\n\n'.join(rows)+'\n\n## 結論與限制\n\n依搜尋相關性排序，先核對第一筆的定義。各頁來自同一百科，修訂日不代表產品發布日，版本衝突請另查上游發行頁。'
