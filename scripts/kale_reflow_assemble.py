"""Kale 03_ocr_raw → 04_reflowed：保護標籤/頁碼註，reflow 散文，拼 complete.md。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reflow_text import unwrap_paragraphs

BOOK = "Higher_Sanskrit_Grammar_MR_Kale"
SRC = Path(f"/Users/asphodelus/Claude/ocr/03_ocr_raw/core_texts/{BOOK}/pages")
DST = Path(f"/Users/asphodelus/Claude/ocr/04_reflowed/core_texts/{BOOK}")
DST_PAGES = DST / "pages"
DST_PAGES.mkdir(parents=True, exist_ok=True)


def protect(text: str) -> str:
    """裸 〔…〕 標籤 → blockquote（reflow 保留）；<!-- page --> 後補空行（孤立保留）。"""
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("〔"):
            out.append("> " + s)
        elif s.startswith("<!--"):
            out.append(s)
            out.append("")
        else:
            out.append(ln)
    return "\n".join(out)


pages = sorted(SRC.glob("page_*.md"))
parts = []
for p in pages:
    raw = p.read_text(encoding="utf-8")
    reflowed = unwrap_paragraphs(protect(raw))
    (DST_PAGES / p.name).write_text(reflowed, encoding="utf-8")
    parts.append(reflowed.rstrip())

complete = DST / f"{BOOK}_complete.md"
complete.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
print(f"reflow 完成：{len(pages)} 頁 → {DST_PAGES}")
print(f"拼裝完成：{complete}（{complete.stat().st_size} bytes，{len(complete.read_text(encoding='utf-8').splitlines())} 行）")
