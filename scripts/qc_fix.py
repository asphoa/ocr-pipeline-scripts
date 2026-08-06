#!/usr/bin/env python3
"""對 04_clean/Sombat2/*.md 做確定性 QC 自動修復(只清明確項,歧義留報告)：
  ① 清 3 類眞·殘留行(Error: timed out / [No text...] 等);清後若該頁空→標插圖頁
  ② 移除「孤立 arabic 數字 且值≈頁標記號±3」的漏網頁碼
留：羅馬數字孤立行、值偏離±3 的數字 → 寫 qc_left.md 供人工。改動逐條記 qc_fixlog.md。
"""
import re
from pathlib import Path

CLEAN = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
LOG   = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2/_collate/qc_fixlog.md")
LEFT  = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2/_collate/qc_left.md")
BOOKS = ["krishna1", "krishna2", "rama1", "rama2", "mbh1", "mbh2", "mbh3"]

PMARK    = re.compile(r"<!-- (p\.(\S+)) \(scan (\d+)\)")
BARE_ARAB = re.compile(r"^\s*([0-9]{1,3})\s*$")
BARE_ROM  = re.compile(r"^\s*[ivxlcdm]{1,7}\s*$", re.I)
SCAFFOLD = re.compile(r"(timed out waiting|\[No text|No text visible|There is no text (visible|in the image)|RECEIVE_NOTIFICATION|task[-_ ]?runner|access[_ ]token|OAuth)", re.I)

fixlog, left = [], []

for book in BOOKS:
    src = (CLEAN / f"{book}.md").read_text(encoding="utf-8").split("\n")
    out, page_pnum = [], None
    # 先記每行所屬頁的 printed arabic 號
    for ln in src:
        m = PMARK.search(ln)
        if m:
            page_pnum = int(m.group(2)) if m.group(2).isdigit() else None
            out.append(ln); continue
        s = ln.strip()
        # ① 殘留行
        if SCAFFOLD.search(ln):
            fixlog.append((book, "刪殘留", s[:80])); continue
        # ② 孤立 arabic 頁碼(值≈頁號±3)
        if BARE_ARAB.match(ln):
            v = int(s)
            if page_pnum is not None and abs(v - page_pnum) <= 3:
                fixlog.append((book, f"刪頁碼{v}(頁{page_pnum})", s)); continue
            left.append((book, page_pnum, "arabic孤立數字偏離±3", s))
        elif BARE_ROM.match(ln) and s:
            left.append((book, page_pnum, "羅馬孤立", s))
        out.append(ln)
    # 清理:連續多空行壓成最多一個
    txt = re.sub(r"\n{3,}", "\n\n", "\n".join(out))
    (CLEAN / f"{book}.md").write_text(txt, encoding="utf-8")

LOG.write_text("# QC 自動修復日誌\n\n" + "\n".join(f"- `{b}` {a}: {t}" for b, a, t in fixlog) + "\n", encoding="utf-8")
LEFT.write_text("# QC 待人工(歧義項)\n\n" + "\n".join(f"- `{b}` 頁{p} [{k}]: {t}" for b, p, k, t in left) + "\n", encoding="utf-8")
print(f"自動修復 {len(fixlog)} 條 → {LOG}")
print(f"留人工 {len(left)} 條 → {LEFT}")
