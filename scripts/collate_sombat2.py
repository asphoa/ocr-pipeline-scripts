#!/usr/bin/env python3
"""Sombat2 異源互校：Gemini 主源 × dots 第二源，逐頁算 dice/天城體 Jaccard，挑分歧頁。

只比對「兩源都有」的頁。輸出：
  _collate/collate_all.tsv   全部比對結果
  _collate/divergent.tsv     分歧頁(按 dice 升序)，供 Opus 看圖裁決
分類：agree(dice≥.95) / minor(.85–.95) / MAJOR(<.85) / blank(兩源都極短)
"""
import sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, "/Volumes/Zeit/Claude/ocr/scripts")
from collate_diff import compare

ROOT  = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2")
BOOKS = ["krishna1", "krishna2", "rama1", "rama2", "mbh1", "mbh2", "mbh3"]
OUT   = ROOT / "_collate"
OUT.mkdir(exist_ok=True)

rows = []
for book in BOOKS:
    gem_dir, dots_dir = ROOT / book / "gemini_merged", ROOT / book / "dots"
    if not gem_dir.exists():
        continue
    for gf in sorted(gem_dir.glob("page_*.txt")):
        pnum = gf.stem.split("_")[1]
        df = dots_dir / f"{book}_p{pnum}.txt"
        if not df.exists():
            continue
        r = compare(gf.read_text(encoding="utf-8"), df.read_text(encoding="utf-8"))
        d, lg, ld = r["dice"], r["len1"], r["len2"]
        if lg < 25 and ld < 25:
            verdict = "blank"
        elif d >= 0.95:
            verdict = "agree"
        elif d >= 0.85:
            verdict = "minor"
        else:
            verdict = "MAJOR"
        rows.append((book, pnum, d, r["deva_jaccard"], lg, ld, verdict))

vc = Counter(r[6] for r in rows)
print(f"=== Sombat2 異源互校：比對 {len(rows)} 頁（兩源都有的）===")
for v in ["agree", "minor", "MAJOR", "blank"]:
    n = vc.get(v, 0)
    pct = 100 * n / len(rows) if rows else 0
    print(f"  {v:6s}: {n:4d}  ({pct:.1f}%)")

with open(OUT / "collate_all.tsv", "w", encoding="utf-8") as f:
    f.write("book\tpage\tdice\tdeva_jac\tlen_gem\tlen_dots\tverdict\n")
    for r in rows:
        f.write("\t".join(str(x) for x in r) + "\n")

div = sorted([r for r in rows if r[6] in ("MAJOR", "minor")], key=lambda r: r[2])
with open(OUT / "divergent.tsv", "w", encoding="utf-8") as f:
    f.write("book\tpage\tdice\tdeva_jac\tlen_gem\tlen_dots\tverdict\n")
    for r in div:
        f.write("\t".join(str(x) for x in r) + "\n")

print(f"\n分歧頁（需複查）{len(div)} → {OUT}/divergent.tsv")
print("最分歧 20 頁：")
for r in div[:20]:
    print(f"  {r[0]:9s} p{r[1]}  dice={r[2]:.3f}  devaJ={r[3]:.3f}  len {r[4]}/{r[5]}  [{r[6]}]")
