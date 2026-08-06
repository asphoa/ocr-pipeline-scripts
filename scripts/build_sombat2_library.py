#!/usr/bin/env python3
"""把 Sombat 2 七本清理版接入 corpus/kosa 閱讀庫：
  · 06_completed/<slug>/<slug>_complete.md  ← 04_clean/Sombat2/<book>.md
  · 06_completed/<slug>/provenance.json
  · corpus-site/content/catalog.json 加 7 條(books)
"""
import json, shutil, re
from pathlib import Path

CLEAN = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
ROOT  = Path("/Volumes/Zeit/Claude/ocr/06_completed")
CAT   = Path("/Users/asphodelus/Claude/corpus-site/content/catalog.json")

# book -> (slug, title, subtitle, year)
BOOKS = {
    "krishna1": ("StJames_Stories_of_Krishna_1", "The Stories of Krishna — Part 1", "A Sanskrit Coursebook for Beginners", 1997),
    "krishna2": ("StJames_Stories_of_Krishna_2", "The Stories of Krishna — Part 2", "A Sanskrit Coursebook for Beginners", 1997),
    "rama1":    ("StJames_Story_of_Rama_1", "The Story of Rāma — Part 1", "A Sanskrit Coursebook", None),
    "rama2":    ("StJames_Story_of_Rama_2", "The Story of Rāma — Part 2", "A Sanskrit Coursebook", None),
    "mbh1":     ("StJames_Mahabharata_1", "Stories from the Mahābhārata — 1", "A Sanskrit Coursebook", None),
    "mbh2":     ("StJames_Mahabharata_2", "Stories from the Mahābhārata — 2", "A Sanskrit Coursebook", None),
    "mbh3":     ("StJames_Mahabharata_3", "Stories from the Mahābhārata — 3", "A Sanskrit Coursebook", None),
}
AUTHOR = "St James School, Sanskrit Dept. (eds. W. & E. Jessup)"

cat = json.loads(CAT.read_text(encoding="utf-8"))
cat.setdefault("books", {})

for book, (slug, title, subtitle, year) in BOOKS.items():
    src = CLEAN / f"{book}.md"
    npages = len([m for m in re.finditer(r"<!-- p\.", src.read_text(encoding="utf-8"))])
    bdir = ROOT / slug
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, bdir / f"{slug}_complete.md")
    prov = {
        "book": slug, "book_type": "graded_reader", "level": "A", "total_pages": npages,
        "copyright": "St James School Sanskrit Dept. — 版權教材,kosa 登錄門控,僅私人參考",
        "pipeline": [
            {"step": "ocr_primary", "engine": "gemini_3.5_flash_agy", "date": "2026-06-30",
             "pages_processed": npages, "cost_actual_usd": 0, "note": "頁拆上下半防截斷,用戶終端看門狗自動續配額"},
            {"step": "ocr_second", "engine": "dots.mocr_modal_vllm_L4", "date": "2026-06-30",
             "pages_processed": npages, "cost_actual_usd": 0, "note": "Modal $30/月免費 credits,卡未扣"},
            {"step": "cross_collate", "engine": "collate_diff (bigram Dice + Devanagari Jaccard)", "date": "2026-06-30"},
            {"step": "opus_adjudicate", "engine": "anthropic_claude_opus_4.8", "date": "2026-06-30",
             "cost_actual_usd": 0, "note": "全書 188 分歧頁逐圖終判(dots勝91/Gemini55/合併37)"},
        ],
        "totals": {"cost_actual_usd": 0, "note": "全程免費 credits + 訂閱覆蓋,眞·零自付"},
    }
    (bdir / "provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    entry = {"title": title, "subtitle": subtitle, "author": AUTHOR, "category": "A", "status": "雙源OCR+Opus終判"}
    if year:
        entry["year"] = year
    cat["books"][slug] = entry
    print(f"  {slug}: {npages} 頁 → {bdir}")

CAT.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\ncatalog.json 已加 7 條 → {CAT}")
