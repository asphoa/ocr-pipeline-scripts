#!/usr/bin/env python3
"""輪詢 dots-ocr-desh-test:按日誌裏的版本專屬標記判完成(status 會回報舊版,不可信)。"""
import json, os, base64, urllib.request, time, sys

cred = json.load(open(os.path.expanduser('~/.kaggle/kaggle.json')))
auth = base64.b64encode(f"{cred['username']}:{cred['key']}".encode()).decode()
URL = ('https://www.kaggle.com/api/v1/kernels/output'
       '?userName=jiayuekang&kernelSlug=dots-ocr-desh-test')
MARK = 'DESH_TEST_v6_DONE'
OUTDIR = os.path.expanduser('~/Claude/ocr/kaggle_jobs/out_desh_test/v6')

def listing():
    req = urllib.request.Request(URL, headers={'Authorization': 'Basic ' + auth})
    return json.load(urllib.request.urlopen(req, timeout=60))

for i in range(28):
    time.sleep(120)
    try:
        L = listing()
    except Exception as e:
        print(f'[poll {i}] API err {e}', flush=True); continue
    log = L.get('log') or '[]'
    if MARK not in log:
        print(f'[poll {i}] v6 未完(log {len(log)} chars)', flush=True); continue
    print(f'[poll {i}] v6 完成標記命中', flush=True)
    os.makedirs(OUTDIR, exist_ok=True)
    # 存日誌
    open(os.path.join(OUTDIR, 'v6.log.json'), 'w').write(log)
    n = 0
    for f in L.get('files', []):
        name = os.path.basename(f.get('fileName') or f.get('name') or '')
        if name.startswith('page_') and name.endswith('.json'):
            urllib.request.urlretrieve(f['url'], os.path.join(OUTDIR, name))
            n += 1
            print('拉回', name, flush=True)
    print('PULLED_V6:', n, '個 page json', flush=True)
    # 摘要打印關鍵行
    for e in json.loads(log):
        d = e.get('data', '')
        if any(k in d for k in ('dtype', 'GPU0', 'dots.ocr', 'FAILED', 'v5_DONE', 'OutOfMemory')):
            print(f"[{e.get('time',0):7.1f}] {d.rstrip()[:140]}", flush=True)
    sys.exit(0)
print('TIMEOUT 40min', flush=True)
