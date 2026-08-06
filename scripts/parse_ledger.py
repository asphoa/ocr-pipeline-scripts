#!/usr/bin/env python3
"""從三次裁決 workflow 的輸出文件抽逐頁判定,去重(取有效 winner),寫賬本。"""
import json
from pathlib import Path
from collections import Counter

TASKS = Path("/private/tmp/claude-501/-Users-asphodelus-Claude/65641932-c601-4e91-8f6f-9ec262d9aa0a/tasks")
FILES = ["wvx7djm49.output", "wsux1zkic.output", "wdgf4hszf.output"]  # pilot, full, 補跑

by_page = {}
for f in FILES:
    try:
        o = json.loads((TASKS / f).read_text())
    except Exception as e:
        print("skip", f, e); continue
    for r in o.get("result", {}).get("rows", []):
        p, w = r.get("p"), r.get("win")
        if not p:
            continue
        # 去重:有 winner 的覆蓋無 winner 的(補跑覆蓋失敗的 null)
        if p not in by_page or (by_page[p].get("win") in (None, "undefined") and w):
            by_page[p] = r

rows = list(by_page.values())
win = Counter(r.get("win") for r in rows)
print(f"逐頁判定(去重後): {len(rows)} 頁")
print(f"裁決賬本: {dict(win)}")

out = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2/_collate/adjudication_ledger.tsv")
with open(out, "w", encoding="utf-8") as fp:
    fp.write("page\twinner\tconf\tnote\n")
    for r in sorted(rows, key=lambda r: r.get("p", "")):
        fp.write(f"{r.get('p')}\t{r.get('win')}\t{r.get('conf')}\t{(r.get('note') or '').strip()}\n")
print(f"賬本已寫: {out} ({len(rows)} 行)")
lc = [r["p"] for r in rows if r.get("conf") == "low"]
print(f"低置信頁: {lc if lc else '無'}")
