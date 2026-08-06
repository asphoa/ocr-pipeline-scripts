#!/usr/bin/env python3
"""收尾小修 04_clean/Sombat2/*.md：
  ① 「 · 」周圍多空格 → 單空格
  ② 刪眞·孤兒列舉符行(僅 i./1./a. 之類、下一非空行是頁標記=頁末無內容的殘留);
     保留正常列表編號(下一行有內容的)。
"""
import re
from pathlib import Path

CLEAN = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
ENUM = re.compile(r"^\s*([ivxlcdm]{1,5}|[a-z]|\d{1,3})\.\s*$", re.I)
PMARK = re.compile(r"^\s*<!-- p\.")

dots = orphans = 0
for f in sorted(CLEAN.glob("*.md")):
    L = f.read_text(encoding="utf-8").split("\n")
    out = []
    for i, ln in enumerate(L):
        if ENUM.match(ln):
            nxt = next((L[j] for j in range(i + 1, len(L)) if L[j].strip()), "")
            if PMARK.match(nxt):          # 列舉符後面就是頁末 → 孤兒殘留,刪
                orphans += 1
                continue
        out.append(ln)
    txt = "\n".join(out)
    d = len(re.findall(r" {2,}·| ·  +|·  ", txt))
    dots += d
    txt = re.sub(r" *·  *", " · ", txt)   # 收「 · 」空格
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    f.write_text(txt, encoding="utf-8")
print(f"刪孤兒列舉符: {orphans} 行；「 · 」空格規整若干")
