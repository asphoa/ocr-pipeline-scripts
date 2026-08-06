#!/usr/bin/env python3
"""為 Opus 終判備料：
  · 非 MAJOR 頁（agree/minor/blank）自動收 Gemini → <book>/final/page_NNNN.txt
  · MAJOR 頁列成 JSON（含圖/兩源/終稿路徑）供 workflow 逐圖裁
"""
import csv, json, shutil
from pathlib import Path

ROOT = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2")
OUT  = ROOT / "_collate"
rows = list(csv.DictReader(open(OUT / "collate_all.tsv"), delimiter="\t"))

major, auto = [], 0
for r in rows:
    book, page = r["book"], r["page"]
    final_dir = ROOT / book / "final"
    final_dir.mkdir(exist_ok=True)
    gem = ROOT / book / "gemini_merged" / f"page_{page}.txt"
    fin = final_dir / f"page_{page}.txt"
    if r["verdict"] != "MAJOR":
        if gem.exists():
            shutil.copyfile(gem, fin)   # 自動收 Gemini
            auto += 1
    else:
        major.append({
            "book": book, "page": page, "dice": r["dice"],
            "png":  str(ROOT / book / "pages_png" / f"page_{page}.png"),
            "gem":  str(gem),
            "dots": str(ROOT / book / "dots" / f"{book}_p{page}.txt"),
            "final": str(fin),
        })

(OUT / "major_pages.json").write_text(json.dumps(major, ensure_ascii=False))
# 驗證 MAJOR 頁的原圖都在
missing = [m for m in major if not Path(m["png"]).exists()]
print(f"自動收 Gemini: {auto} 頁")
print(f"MAJOR 待 Opus 裁: {len(major)} 頁 → {OUT}/major_pages.json")
print(f"缺原圖的 MAJOR 頁: {len(missing)}" + ("" if not missing else f" ⚠ {[m['book']+'/'+m['page'] for m in missing[:10]]}"))
