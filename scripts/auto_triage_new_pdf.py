#!/usr/bin/env python3
"""自動 triage 新 PDF：探測 + 啓發式分類 + 寫 TRIAGE 草稿到 Obsidian。

對 ~/Claude/ocr/01_inputs/ 下所有 PDF（不含 processed/ 子目錄）：
1. 用 pymupdf 探測技術指標（頁數、版式、字符 unicode 分布、PIE/Avestan 標記）
2. 啓發式推斷 book_type + 路線
3. 寫 TRIAGE_<slug>.md 草稿到 Obsidian ocr_pipeline/triages/
4. 跳過已 triage 的書

低信心字段加 ⚠️，需用戶 review。

usage:
  python3 scripts/auto_triage_new_pdf.py --dry-run
  python3 scripts/auto_triage_new_pdf.py
  python3 scripts/auto_triage_new_pdf.py --pdf <path>     # 單個 PDF
"""
import sys
import re
import unicodedata
from pathlib import Path
from datetime import datetime
from collections import Counter

try:
    import fitz  # pymupdf
except ImportError:
    print("✗ pymupdf 未裝。pip install pymupdf")
    sys.exit(2)

OCR = Path.home() / "Claude/ocr"
INPUTS = OCR / "01_inputs"
TRIAGES = Path.home() / "Documents/Obsidian/Asphodelus/000_Claude/ocr_pipeline/triages"

# Unicode block ranges
BLOCKS = [
    ("Latin",      0x0000, 0x024F),
    ("Latin_Ext",  0x1E00, 0x1EFF),  # IAST/extended
    ("Greek",      0x0370, 0x03FF),
    ("Greek_Poly", 0x1F00, 0x1FFF),
    ("Devanagari", 0x0900, 0x097F),
    ("Thai",       0x0E00, 0x0E7F),
    ("CJK",        0x4E00, 0x9FFF),
    ("Cyrillic",   0x0400, 0x04FF),
    ("Combining",  0x0300, 0x036F),
]


def classify_char(c):
    cp = ord(c)
    if cp < 0x80 and not c.isalpha():
        return None  # ASCII non-letter，忽略統計
    for name, lo, hi in BLOCKS:
        if lo <= cp <= hi:
            return name
    return "Other"


def slugify(pdf_name):
    """PDF 文件名 → book slug"""
    stem = Path(pdf_name).stem
    # 去掉常見干擾：(year)、(z-lib.org)、版本標記等
    stem = re.sub(r'\([^)]*\)', '', stem)
    stem = re.sub(r'[-_]+', ' ', stem)
    # 取前 3-4 個有意義詞
    words = [w for w in stem.split() if len(w) >= 2 and not w.isdigit()]
    slug = "_".join(words[:5])
    slug = re.sub(r'[^a-zA-Z0-9_]', '', slug)
    return slug or "unnamed_pdf"


def detect_pdf(pdf_path):
    """探測 PDF 技術指標"""
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        return {"error": str(e)}

    n_pages = len(doc)
    file_size_mb = pdf_path.stat().st_size / 1024 / 1024

    # Sample 頁面（跳過前後扉頁）
    if n_pages < 5:
        sample_idx = list(range(n_pages))
    else:
        # 取中間區 5 頁
        mid = n_pages // 2
        sample_idx = [max(2, mid - 20), mid - 5, mid, mid + 5, min(n_pages - 3, mid + 20)]
        sample_idx = sorted(set(sample_idx))

    # 收集 sample text
    samples = []
    has_text_layer = True
    text_quality_garbage = 0
    layout_double_col = 0

    for i in sample_idx:
        page = doc[i]
        text = page.get_text()
        samples.append(text)

        if not text.strip():
            has_text_layer = False
            continue

        # garbage 檢測：含太多控制字符 / 重複亂碼
        ctrl_ratio = sum(1 for c in text if unicodedata.category(c).startswith("C") and c not in "\n\r\t ") / max(len(text), 1)
        if ctrl_ratio > 0.05:
            text_quality_garbage += 1

        # 版式檢測：text blocks 的 x0 分布
        width = page.rect.width
        blocks = page.get_text("blocks")
        x0s = [b[0] for b in blocks if len(b) >= 7 and b[6] == 0 and b[4].strip()]
        if x0s:
            left = sum(1 for x in x0s if x < width * 0.4)
            right = sum(1 for x in x0s if x > width * 0.5)
            if left >= 2 and right >= 2:
                layout_double_col += 1

    doc.close()

    # 字符 unicode block 分布（基於 samples）
    all_text = "".join(samples)
    char_classes = [classify_char(c) for c in all_text]
    char_classes = [c for c in char_classes if c is not None]
    block_counts = Counter(char_classes)
    total_chars = sum(block_counts.values()) or 1

    # PIE / Avestan 特殊符號
    pie_marks = {
        "ring_below_U+0325": all_text.count("̥"),
        "breve_below_U+032F": all_text.count("̯"),
        "avestan_theta_U+03D1": all_text.count("ϑ"),
        "avestan_beta_U+03B2": all_text.count("β"),
        "avestan_eta_U+03B7": all_text.count("η"),
        "schwa_U+0259": all_text.count("ə"),
    }

    return {
        "pages": n_pages,
        "size_mb": round(file_size_mb, 1),
        "has_text_layer": has_text_layer,
        "text_quality_garbage": text_quality_garbage,
        "layout": "double_column" if layout_double_col >= len(sample_idx) * 0.6 else "single_column",
        "block_distribution": {k: round(100 * v / total_chars, 1) for k, v in block_counts.most_common()},
        "pie_marks": {k: v for k, v in pie_marks.items() if v > 0},
        "sample_indices": sample_idx,
    }


def heuristic_classify(d):
    """按探測指標推斷 book_type + 路線。返回 (classification dict, confidence dict)"""
    blocks = d["block_distribution"]
    has_devanagari = blocks.get("Devanagari", 0)
    has_thai = blocks.get("Thai", 0)
    has_greek = blocks.get("Greek", 0) + blocks.get("Greek_Poly", 0)
    has_latin = blocks.get("Latin", 0) + blocks.get("Latin_Ext", 0)
    pages = d["pages"]
    double_col = d["layout"] == "double_column"
    pie_marks = sum(d["pie_marks"].values())

    cls = {}
    conf = {}

    # 主語言
    if has_thai > 40:
        cls["primary_lang"] = "Thai"
        conf["primary_lang"] = "high"
    elif has_devanagari > 50:
        cls["primary_lang"] = "Sanskrit (Devanagari heavy)"
        conf["primary_lang"] = "high"
    elif has_devanagari > 15:
        cls["primary_lang"] = "English/Latin + Sanskrit (Devanagari moderate)"
        conf["primary_lang"] = "high"
    else:
        cls["primary_lang"] = "Latin-based (English/German/French)"
        conf["primary_lang"] = "medium"

    # book_type 推斷
    if has_thai > 40:
        cls["book_type"] = "reference_textbook_thai"
        conf["book_type"] = "high"
        cls["route"] = "🟩 庫存"
    elif pie_marks > 20 and (has_greek > 1 or "schwa_U+0259" in d.get("pie_marks", {})):
        # PIE 重建 + 希臘字符 + 雙欄 → 學術詞典
        if double_col and pages > 500:
            cls["book_type"] = "academic_lexicon"
            conf["book_type"] = "medium"
        else:
            cls["book_type"] = "academic_grammar"
            conf["book_type"] = "medium"
        cls["route"] = "🟨 務實"
    elif double_col and pages < 400:
        cls["book_type"] = "reference_index"
        conf["book_type"] = "low"
        cls["route"] = "🟩 庫存"
    elif has_devanagari > 15 and pages < 600:
        cls["book_type"] = "textbook"
        conf["book_type"] = "medium"
        cls["route"] = "🟦 嚴格"
    elif has_greek > 0.5 and has_latin > 80 and pages > 200:
        cls["book_type"] = "academic_grammar"
        conf["book_type"] = "low"
        cls["route"] = "🟨 務實"
    else:
        cls["book_type"] = "textbook"
        conf["book_type"] = "low"
        cls["route"] = "🟦 嚴格"

    # target_stage 一律 06_completed（差別在路徑）
    cls["target_stage"] = "06_completed"
    cls["current_stage"] = "01_inputs"

    # skip_stages 按 route
    if cls["route"] == "🟩 庫存":
        cls["skip_stages"] = ["05_anomaly_reviewed"]
    else:
        cls["skip_stages"] = []

    # OCR 引擎推薦
    if d["has_text_layer"] and d["text_quality_garbage"] == 0:
        cls["ocr_engine"] = "Azure DI prebuilt-layout"
        cls["ocr_reason"] = "born-digital + 有文字層，Azure layout 識別優"
        conf["ocr_engine"] = "high"
    elif has_devanagari > 5:
        cls["ocr_engine"] = "Azure DI（用戶禁 Vertex）"
        cls["ocr_reason"] = "Devanagari 內容 + 用戶 5/25 禁 Google API"
        conf["ocr_engine"] = "high"
    else:
        cls["ocr_engine"] = "Azure DI"
        cls["ocr_reason"] = "Azure 默認選擇"
        conf["ocr_engine"] = "medium"

    return cls, conf


def mark_conf(value, conf_level):
    """根據 confidence 加 ⚠️ 標記"""
    if conf_level == "low":
        return f"⚠️ {value} (low confidence)"
    return value


TEMPLATE = """---
type: triage-report
book: {slug}
date: {today}
triaged_by: claude (auto, auto_triage_new_pdf.py)
approved_by: pending
in_progress_by:
current_stage: {current_stage}
target_stage: {target_stage}
book_type: {book_type}
---

# Triage Report — {slug}

> **AUTO-GENERATED 草稿**。`approved_by: pending` 等用戶 review。
> ⚠️ 標記 = heuristic 低信心字段，請特別 review。
> 改 `approved_by: user@<date>` 後 AI 可按 triage 跑流程。

## 1. PDF 探測（自動）

- **PDF 路徑**：`{pdf_path}`
- **頁數**：{pages}
- **文件大小**：{size_mb} MB
- **PDF 內嵌文字層**：{has_text_layer}{garbage_note}
- **版式**：{layout}
- **Sample 頁碼**：{sample_idx}

### 字符 Unicode 分布（基於 sample）

{block_table}

### PIE / Avestan 特殊符號（出現次數）

{pie_table}

## 2. 啓發式分類

- **主語言**：{primary_lang_marked}
- **book_type**：`{book_type_marked}`
- **路線**：{route}

## 3. 路徑決策

- **target_stage**：`{target_stage}`
- **current_stage**：`{current_stage}`
- **expected_path**：`{expected_path}`
- **skip_stages**：`{skip_stages}`

## 4. OCR 引擎推薦

- **engine**：{ocr_engine_marked}
- **reason**：{ocr_reason}

## 5. 用戶 review checklist

- [ ] 確認 book_type 對嗎（影響「完成」定義）
- [ ] 確認 route 路線對嗎（嚴格/務實/庫存）
- [ ] 確認 OCR 引擎選擇
- [ ] 確認 skip_stages
- [ ] 改 `approved_by: pending` → `user@{today}`

## 6. Actual Path Taken（書處理完後追加）

—（待填）
"""


def render(slug, pdf_path, d, cls, conf):
    block_table = "\n".join([f"- {k}: {v}%" for k, v in d["block_distribution"].items()][:8])
    pie_table = "\n".join([f"- {k}: {v}" for k, v in d["pie_marks"].items()]) or "- (無)"
    expected_path = "01_inputs → 02_triaged → 03_ocr_raw → 04_reflowed"
    if "05_anomaly_reviewed" not in cls["skip_stages"]:
        expected_path += " → 05_anomaly_reviewed"
    expected_path += " → 06_completed"

    garbage_note = ""
    if d["text_quality_garbage"] > 0:
        garbage_note = f" ⚠️ ({d['text_quality_garbage']}/{len(d['sample_indices'])} sample 含 garbage，可能 OCR 層垃圾)"

    return TEMPLATE.format(
        slug=slug,
        today=datetime.now().strftime("%Y-%m-%d"),
        pdf_path=str(pdf_path.relative_to(OCR)),
        pages=d["pages"],
        size_mb=d["size_mb"],
        has_text_layer="✓ 有" if d["has_text_layer"] else "✗ 無（純掃描）",
        garbage_note=garbage_note,
        layout=d["layout"],
        sample_idx=str(d["sample_indices"]),
        block_table=block_table,
        pie_table=pie_table,
        primary_lang_marked=mark_conf(cls["primary_lang"], conf.get("primary_lang", "medium")),
        book_type=cls["book_type"],
        book_type_marked=mark_conf(cls["book_type"], conf.get("book_type", "medium")),
        route=cls["route"],
        target_stage=cls["target_stage"],
        current_stage=cls["current_stage"],
        expected_path=expected_path,
        skip_stages=str(cls["skip_stages"]),
        ocr_engine_marked=mark_conf(cls["ocr_engine"], conf.get("ocr_engine", "medium")),
        ocr_reason=cls["ocr_reason"],
    )


def find_pdfs():
    """掃 01_inputs/ 下所有 PDF（不含 processed/）"""
    pdfs = []
    for p in INPUTS.rglob("*.pdf"):
        # 跳過 processed/ 下的
        if "processed" in p.parts:
            continue
        pdfs.append(p)
    return sorted(pdfs)


def main():
    # 默認 dry-run；要真寫加 --apply
    apply_real = "--apply" in sys.argv
    dry = not apply_real

    pdf_arg = None
    if "--pdf" in sys.argv:
        idx = sys.argv.index("--pdf")
        pdf_arg = Path(sys.argv[idx + 1])

    category = None
    if "--category" in sys.argv:
        idx = sys.argv.index("--category")
        category = sys.argv[idx + 1]

    limit = None
    if "--limit" in sys.argv:
        idx = sys.argv.index("--limit")
        limit = int(sys.argv[idx + 1])

    if pdf_arg:
        # 支持相對路徑和絕對路徑
        if not pdf_arg.is_absolute():
            pdf_arg = OCR / pdf_arg
        pdfs = [pdf_arg.resolve()]
    else:
        pdfs = find_pdfs()

    # filter by category
    if category:
        pdfs = [p for p in pdfs if category in str(p)]
        print(f"=== Filter category={category}: {len(pdfs)} PDFs ===\n")

    # limit
    if limit:
        pdfs = pdfs[:limit]
        print(f"=== Limit {limit}: 處理前 {len(pdfs)} PDFs ===\n")

    # safety: 大批量警告
    if len(pdfs) > 50 and apply_real and "--force-large" not in sys.argv:
        print(f"⚠️  將寫 {len(pdfs)} 份 TRIAGE 草稿到 Obsidian。")
        print("   這量太大，建議分批。要強制執行加 --force-large；")
        print("   建議用 --category / --limit / --pdf 縮小範圍。")
        return

    print(f"=== Auto-triage {len(pdfs)} PDF{'s' if len(pdfs) > 1 else ''} {'(DRY)' if dry else '(WRITE)'} ===\n")
    if dry:
        print("(默認 dry-run。要真寫加 --apply)\n")

    written, skipped, errors = 0, 0, 0
    for pdf in pdfs:
        slug = slugify(pdf.name)
        target = TRIAGES / f"TRIAGE_{slug}.md"

        if target.exists():
            print(f"  · {slug}: TRIAGE 已存在，跳過")
            skipped += 1
            continue

        try:
            d = detect_pdf(pdf)
            if "error" in d:
                print(f"  ✗ {slug}: {d['error']}")
                errors += 1
                continue
            cls, conf = heuristic_classify(d)
            content = render(slug, pdf, d, cls, conf)

            low_conf = sum(1 for c in conf.values() if c == "low")
            tag = f" [⚠️ {low_conf} low-conf]" if low_conf else ""

            if dry:
                print(f"  [DRY] {slug} ({d['pages']}p, {cls['book_type']}, {cls['route']}){tag}")
            else:
                target.write_text(content, encoding="utf-8")
                print(f"  ✓ {slug} ({d['pages']}p, {cls['book_type']}, {cls['route']}){tag}")
                written += 1
        except Exception as e:
            print(f"  ✗ {slug}: {e}")
            errors += 1

    print(f"\n=== 結果 ===")
    print(f"  written: {written}")
    print(f"  skipped (已 triage): {skipped}")
    print(f"  errors: {errors}")


if __name__ == "__main__":
    main()
