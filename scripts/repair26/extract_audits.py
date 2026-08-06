#!/usr/bin/env python3
"""從 wf_868c2947 journal 撈出 2026-06-11 通審的全部 result,落盤到 vault audits 目錄。"""
import json, os, re, sys

JOURNAL = ('/Users/asphodelus/.claude/projects/'
           '-Users-asphodelus-Documents-Obsidian-Asphodelus-000-Claude---/'
           'f02b390c-ac05-4328-b9a3-eee83a736aa1/subagents/workflows/'
           'wf_868c2947-620/journal.jsonl')
OUTDIR = ('/Users/asphodelus/Documents/Obsidian/Asphodelus/000_Claude/'
          '10_梵語數字化/運營與Triage/audits/260611-通審原始記錄')

os.makedirs(OUTDIR, exist_ok=True)

results = []
for line in open(JOURNAL):
    d = json.loads(line)
    if d.get('type') == 'result':
        results.append(d['result'])

def slug_of(r, i):
    s = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
    m = re.search(r'SKT_Thai_(\d+-\d+)', s)
    if m: return f'SKT_{m.group(1)}'
    m = re.search(r'[Ll]essons?\s*(\d+)\s*[–-]\s*(\d+)', s)
    if m and 'Deshpande' in s: return f'Desh_L{m.group(1)}-{m.group(2)}'
    if 'Deshpande' in s: return f'Desh_{i:02d}'
    return f'misc_{i:02d}'

def render(v, depth=0):
    pad = '  ' * depth
    out = []
    if isinstance(v, dict):
        for k, val in v.items():
            if isinstance(val, (dict, list)):
                out.append(f'{pad}- **{k}**:')
                out.append(render(val, depth + 1))
            else:
                out.append(f'{pad}- **{k}**: {val}')
    elif isinstance(v, list):
        for item in v:
            if isinstance(item, (dict, list)):
                out.append(f'{pad}- ---')
                out.append(render(item, depth + 1))
            else:
                out.append(f'{pad}- {item}')
    else:
        out.append(f'{pad}{v}')
    return '\n'.join(out)

# 全量 JSON(工具用)
with open(os.path.join(OUTDIR, 'all_results.json'), 'w') as f:
    json.dump(results, f, ensure_ascii=False, indent=1)

index = []
seen = {}
for i, r in enumerate(results):
    slug = slug_of(r, i)
    if slug in seen:           # 同 slug 多份(如體例覆核),編號區分
        seen[slug] += 1
        slug = f'{slug}_{seen[slug]}'
    else:
        seen[slug] = 1
    grade = r.get('grade', '—') if isinstance(r, dict) else '—'
    fname = f'260611-{slug}.md'
    body = render(r) if isinstance(r, dict) else str(r)
    with open(os.path.join(OUTDIR, fname), 'w') as f:
        f.write(f'''---
title: 通審原始記錄 — {slug}
date: 2026-06-11
tags: [ocr, audit, sanskrit]
status: active
domains: research
language: zh
---

> 自 workflow wf_868c2947 journal 撈出落盤(2026-06-12)。機讀全量見 all_results.json(本目錄)。
> 彙總與修復路線見 [[260611-SKT_Thai-Deshpande-通審報告]]。

# {slug}(grade: {grade})

{body}
''')
    klist = list(r.keys())[:6] if isinstance(r, dict) else ['(text)']
    index.append((fname, slug, grade, klist))
    print(f'{i:2d} {slug:18s} grade={grade}  keys={klist}')

with open(os.path.join(OUTDIR, '_index.md'), 'w') as f:
    f.write('''---
title: 260611 通審原始記錄 — 索引
date: 2026-06-12
tags: [ocr, audit, index]
status: active
domains: research
language: zh
---

> 2026-06-11 通審 workflow(wf_868c2947)全部 23 個 agent result 的落盤,
> 防 transcript 滾動丟失。撈取於 2026-06-12。

| 文件 | 單元 | 等級 |
|---|---|---|
''')
    for fname, slug, grade, _ in index:
        f.write(f'| [[{fname[:-3]}]] | {slug} | {grade} |\n')

print(f'\n寫入 {len(results)} 份 → {OUTDIR}')
