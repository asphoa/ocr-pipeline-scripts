#!/usr/bin/env python3
"""只拉 dots-ocr-desh-test 的 page_*.json 與 .log(跳過 6G 模型權重)。"""
import json, os, base64, urllib.request, sys

cred = json.load(open(os.path.expanduser('~/.kaggle/kaggle.json')))
auth = base64.b64encode(f"{cred['username']}:{cred['key']}".encode()).decode()
url = ('https://www.kaggle.com/api/v1/kernels/output'
       '?userName=jiayuekang&kernelSlug=dots-ocr-desh-test')
req = urllib.request.Request(url, headers={'Authorization': 'Basic ' + auth})
listing = json.load(urllib.request.urlopen(req, timeout=60))

outdir = os.path.expanduser('~/Claude/ocr/kaggle_jobs/out_desh_test/v2')
os.makedirs(outdir, exist_ok=True)
got = []
for f in listing.get('files', []):
    name = f.get('fileName') or f.get('name') or ''
    base = os.path.basename(name)
    if not (base.endswith('.log') or (base.startswith('page_') and base.endswith('.json'))):
        continue
    dest = os.path.join(outdir, base)
    urllib.request.urlretrieve(f['url'], dest)
    got.append((base, os.path.getsize(dest)))
    print('拉回', base, os.path.getsize(dest), 'bytes', flush=True)

# 日誌不在 files 裏的話,單独再拉 kernel log 由 CLI 兜底(調用方処理)
print('done:', len(got), '個文件')
if not got:
    print('LISTING_KEYS:', list(listing.keys()))
    print(json.dumps(listing, ensure_ascii=False)[:800])
