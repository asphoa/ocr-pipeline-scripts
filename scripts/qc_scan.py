#!/usr/bin/env python3
"""對 04_clean/Sombat2/*.md 做確定性 QC 掃描(不改文件,只出報告)。
查：①孤立數字行(疑頁碼混入)②連續重複行③旁白/腳手架殘留④亂碼字符。
"""
import re
from pathlib import Path
from collections import Counter

CLEAN = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
OUT   = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2/_collate/qc_report.md")
BOOKS = ["krishna1", "krishna2", "rama1", "rama2", "mbh1", "mbh2", "mbh3"]

PMARK    = re.compile(r"<!-- (p\.\S+) \(scan (\d+)\)")
BARE_NUM = re.compile(r"^([0-9]{1,3}|[ivxlcdm]{1,7})$", re.I)
SCAFFOLD = re.compile(
    r"(timed out waiting|\[No text|No text visible|There is no text (visible|in the image)|"
    r"RECEIVE_NOTIFICATION|task[-_ ]?runner|access[_ ]token|OAuth|tool[_ ]use|"
    r"I will (list|view|start by|now (view|list|transcribe))|I'll (transcribe|list)|"
    r"Let me (transcribe|view|look at the image)|Looking at the image,|"
    r"Based on (the|my) (image|analysis|reading)|的轉寫如下|我將爲|我會把)", re.I)
REPL = "�"

flags = []  # (book, pmark, scan, issue, text)

for book in BOOKS:
    raw = (CLEAN / f"{book}.md").read_text(encoding="utf-8").split("\n")
    cur_p = cur_s = "?"
    # 先按頁分塊以便孤立數字判定
    page_body = []
    def flush_page():
        nz = [(i, l.strip()) for i, l in enumerate(page_body) if l.strip()]
        for k, (i, s) in enumerate(nz):
            if BARE_NUM.match(s):
                prev_s = nz[k-1][1] if k > 0 else ""
                next_s = nz[k+1][1] if k+1 < len(nz) else ""
                # 孤立=上下相鄰非空行都不是純數字(排除練習編號縱列)
                if not BARE_NUM.match(prev_s) and not BARE_NUM.match(next_s):
                    flags.append((book, cur_p, cur_s, "孤立數字(疑頁碼)", s))
    prev = ""
    for ln in raw:
        m = PMARK.search(ln)
        if m:
            flush_page(); page_body = []; cur_p, cur_s = m.group(1), m.group(2); prev = ""
            continue
        page_body.append(ln)
        s = ln.strip()
        if REPL in ln:
            flags.append((book, cur_p, cur_s, "亂碼�", s[:90]))
        if SCAFFOLD.search(ln):
            flags.append((book, cur_p, cur_s, "旁白/腳手架殘留", s[:90]))
        wordchars = len(re.findall(r"[\wऀ-ॿ]", s))
        is_fill = wordchars < max(3, 0.2 * len(s))   # 多爲點/管道的填空線,排除
        if s and len(s) > 15 and s == prev and not is_fill:
            flags.append((book, cur_p, cur_s, "連續重複行", s[:90]))
        prev = s
    flush_page()

cnt = Counter(f[3] for f in flags)
print("=== QC 掃描結果 ===")
for issue, n in cnt.most_common():
    print(f"  {n:4d}  {issue}")
print(f"  合計 {len(flags)} 條 → {OUT}")

with open(OUT, "w", encoding="utf-8") as fp:
    fp.write("# Sombat2 清理版 QC 掃描報告\n\n")
    for issue in cnt:
        fp.write(f"\n## {issue} ({cnt[issue]})\n\n")
        for book, p, s, iss, txt in flags:
            if iss == issue:
                fp.write(f"- `{book}` {p}(scan {s}): {txt}\n")
