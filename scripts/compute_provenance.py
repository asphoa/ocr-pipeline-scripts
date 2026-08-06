#!/usr/bin/env python3
"""對 06_completed/<book>/ 推斷處理 pipeline + 估算 cost，寫 provenance.json。

從 STATUS.md / AUDIT_PROGRESS.md / 文件存在性 推斷哪些步驟跑過、用什麼引擎。
按 RATES.json 估算每步 cost。

usage:
  python3 scripts/compute_provenance.py                    # 對所有書
  python3 scripts/compute_provenance.py --book <name>      # 單本
  python3 scripts/compute_provenance.py --dry-run          # 不寫文件
"""
import json
import sys
import re
from pathlib import Path
from datetime import datetime

OCR = Path.home() / "Claude/ocr"
COMPLETED = OCR / "06_completed"
RATES_PATH = OCR / "RATES.json"


# 書 → pipeline 預設模板（從 STATUS.md / 知識回填）
BOOK_PROVENANCE = {
    # 學術大書（OCR Vertex Pro + Opus anomaly review）
    "Mayrhofer_BandI": {
        "book_type": "academic_lexicon",
        "level": "S",
        "ocr": [("vertex_gemini_2.5_pro", 865, "2026-05-19")],
        "anomaly_review": {"pages_reviewed": 82, "fixes": 12, "engine": "anthropic_claude_opus_4"},
        "follow_ups_resolved": "51 anomalies all confirmed legitimate Avestan; 12 char-level fixes via PDF",
    },
    "Mayrhofer_BandII": {
        "book_type": "academic_lexicon",
        "level": "A",
        "ocr": [("vertex_gemini_2.5_pro", 865, "2026-05-20")],
        "anomaly_review": {"pages_reviewed": 247, "fixes": 1, "engine": "anthropic_claude_opus_4"},
        "follow_ups_pending": "11 Avestan tokens for Opus image verify",
    },
    "Wackernagel_BandI": {
        "book_type": "academic_grammar",
        "level": "S",
        "ocr": [("vertex_gemini_2.5_pro", 550, "2026-05-19")],
        "anomaly_review": {"pages_reviewed": 82, "fixes": 21, "engine": "anthropic_claude_opus_4"},
        "p19_reocr": {"engine": "anthropic_claude_opus_4", "pages": 1, "date": "2026-05-25"},
    },
    "Wackernagel_BandII1": {
        "book_type": "academic_grammar",
        "level": "A",
        "ocr": [("vertex_gemini_2.5_pro", 440, "2026-05-20")],
        "anomaly_review": {"pages_reviewed": 30, "fixes": 9, "engine": "anthropic_claude_opus_4"},
    },
    "Wackernagel_BandII2": {
        "book_type": "academic_grammar",
        "level": "A",
        "ocr": [("vertex_gemini_2.5_pro", 978, "2026-05-20")],
        "anomaly_review": {"pages_reviewed": 109, "fixes": 80, "engine": "anthropic_claude_opus_4"},
    },
    "Wackernagel_BandIII": {
        "book_type": "academic_grammar",
        "level": "A",
        "ocr": [
            ("vertex_gemini_2.5_pro", 222, "2026-05-24"),
            ("azure_di_prebuilt_layout", 396, "2026-05-25"),
        ],
        "anomaly_review": {"pages_reviewed": 55, "fixes": 12, "engine": "anthropic_claude_opus_4"},
    },
    "Goto_2013": {
        "book_type": "academic_monograph",
        "level": "A",
        "ocr": [("vertex_gemini_2.5_pro", 231, "2026-05-19")],
        "anomaly_review": {"pages_reviewed": 231, "fixes": 50, "engine": "anthropic_claude_opus_4"},
        "follow_ups_pending": "5 systematic issues (small caps, ;→:, italic, ⁱⁱ vs ti, u̯ vs u)",
    },

    # 索引/工具書
    "Hauschild_Register": {
        "book_type": "reference_index",
        "level": "A",
        "ocr": [
            ("vertex_gemini_2.5_pro", 247, "2026-05-25"),
            ("azure_di_prebuilt_layout", 13, "2026-05-25"),
        ],
    },

    # 教材完整 review 完
    "Perry_A_Sanskrit_Primer": {
        "book_type": "textbook",
        "level": "A",
        "ocr": [("vertex_gemini_2.5_pro", 241, "2026-05-19")],
        "opus_full_review": {"pages_reviewed": 241, "engine": "anthropic_claude_opus_4",
                              "fixes": 13458, "note": "12921 lang tags + 537 transliteration changes"},
    },

    # 教材待 Opus full review（pipeline 完成，未做全本 Opus）
    "Goldman_Devavanipravesika": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 572, "2026-05-20")],
        "opus_full_review": {"pages_reviewed": 24, "engine": "anthropic_claude_opus_4",
                              "note": "Partial: 24/572 done, 548 pending"},
        "follow_ups_pending": "548 pages待 Opus image full review",
    },
    "Ruppel_Cambridge_Intro": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [
            ("azure_di_prebuilt_layout", 447, "2026-05-25"),
            ("anthropic_claude_opus_4", 1, "2026-05-25"),  # p.105 Opus 補
        ],
        "follow_ups_pending": "Opus image full review",
    },
    "Deshpande_Sanskrit_Primer": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("azure_di_prebuilt_layout", 471, "2026-05-25")],
        "follow_ups_pending": "Opus image full review",
    },
    "Buhler_Leitfaden_1883": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 194, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Lanman_Sanskrit_Reader_1884": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 448, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Stenzler_Elementarbuch_1868": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 182, "2026-05-20")],
        "follow_ups_pending": "Opus image full review; 3 tables OCR 漏 case rows",
    },
    "Mayrhofer_Sanskrit_Grammar_Alabama_1972": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 112, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Mayrhofer_Sanskrit_Grammatik_German": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 111, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Kalidasa_Meghaduta_Kale_1947": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 250, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Pancatantra_Olivelle": {
        "book_type": "textbook",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 257, "2026-05-20")],
        "follow_ups_pending": "Opus image full review",
    },
    "Renou_Grammaire_Vedique": {
        "book_type": "academic_grammar",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 454, "2026-05-20")],
        "follow_ups_pending": "anomaly review by wackernagel_anomaly + Opus image spot check",
    },
    "Salomon_Indian_Epigraphy": {
        "book_type": "academic_monograph",
        "level": "B",
        "ocr": [("vertex_gemini_2.5_pro", 399, "2026-05-20")],
        "follow_ups_pending": "anomaly review + Opus spot check",
    },

    # 泰語庫存
    "BeginningSanskrit1_Ravi_Thai":  {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 184, "2026-05-20")]},
    "Sanskrit_Basic_MCRU":           {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 374, "2026-05-20")]},
    "Sanskrit_LitHistory_Thai":      {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 378, "2026-05-20")]},
    "SKT_Thai_1-5":                  {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 57, "2026-05-20")]},
    "SKT_Thai_6-10":                 {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 35, "2026-05-20")]},
    "SKT_Thai_11-15":                {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 32, "2026-05-20")]},
    "SKT_Thai_16-20":                {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 46, "2026-05-20")]},
    "SKT_Thai_21-25":                {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 54, "2026-05-20")]},
    "SKT_Thai_26-30":                {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 67, "2026-05-20")]},
    "SKT_Thai_31-34":                {"book_type": "reference_textbook_thai", "level": "A", "ocr": [("vertex_gemini_2.5_pro", 48, "2026-05-20")]},
}


def load_rates():
    return json.loads(RATES_PATH.read_text(encoding="utf-8"))


def cost_for_ocr(rates, engine, pages):
    eng = rates["engines"].get(engine)
    if not eng:
        return None
    if "per_page_usd" in eng:
        return round(eng["per_page_usd"] * pages, 3)
    if "ocr_per_page_estimated_usd" in eng:
        return round(eng["ocr_per_page_estimated_usd"] * pages, 3)
    return None


def cost_for_review(rates, engine, pages_reviewed, kind="anomaly"):
    eng = rates["engines"].get(engine)
    if not eng:
        return None
    if kind == "image":
        key = "image_review_per_page_estimated_usd"
    else:
        key = "anomaly_review_per_flagged_page_estimated_usd"
    if key in eng:
        return round(eng[key] * pages_reviewed, 3)
    return None


def build_provenance(book, info, rates):
    pages = sum(p for _, p, _ in info.get("ocr", []))
    pipeline = []
    total_cost = 0.0

    # OCR steps
    for engine, n_pages, date in info.get("ocr", []):
        c = cost_for_ocr(rates, engine, n_pages)
        total_cost += c or 0
        pipeline.append({
            "step": "ocr",
            "engine": engine,
            "date": date,
            "pages_processed": n_pages,
            "cost_estimated_usd": c,
            "actor": "auto-script",
        })

    # Anomaly review
    if "anomaly_review" in info:
        ar = info["anomaly_review"]
        c = cost_for_review(rates, ar["engine"], ar["pages_reviewed"], kind="anomaly")
        total_cost += c or 0
        pipeline.append({
            "step": "anomaly_review",
            "engine": ar["engine"],
            "pages_reviewed": ar["pages_reviewed"],
            "fixes_applied": ar.get("fixes", 0),
            "cost_estimated_usd": c,
            "actor": "claude-session",
        })

    # Opus full review (Perry / Goldman partial)
    if "opus_full_review" in info:
        op = info["opus_full_review"]
        c = cost_for_review(rates, op["engine"], op["pages_reviewed"], kind="image")
        total_cost += c or 0
        pipeline.append({
            "step": "opus_full_review",
            "engine": op["engine"],
            "pages_reviewed": op["pages_reviewed"],
            "cost_estimated_usd": c,
            "note": op.get("note"),
        })

    # p.19 reocr (Wackernagel BdI)
    if "p19_reocr" in info:
        r = info["p19_reocr"]
        c = cost_for_review(rates, r["engine"], r["pages"], kind="image")
        total_cost += c or 0
        pipeline.append({
            "step": "page_reocr",
            "engine": r["engine"],
            "pages_processed": r["pages"],
            "date": r["date"],
            "cost_estimated_usd": c,
        })

    return {
        "book": book,
        "book_type": info["book_type"],
        "level": info.get("level"),
        "total_pages": pages,
        "pipeline": pipeline,
        "totals": {
            "cost_estimated_usd": round(total_cost, 2),
            "cost_actual_usd": None,
            "is_estimated": True,
        },
        "follow_ups": {
            "resolved": info.get("follow_ups_resolved"),
            "pending": info.get("follow_ups_pending"),
        },
        "generated": datetime.now().isoformat(timespec="seconds"),
    }


def main():
    rates = load_rates()
    dry = "--dry-run" in sys.argv
    target_book = None
    if "--book" in sys.argv:
        target_book = sys.argv[sys.argv.index("--book") + 1]

    print(f"=== Compute Provenance {'(DRY)' if dry else '(WRITE)'} ===\n")
    total = 0.0
    count = 0
    for book, info in BOOK_PROVENANCE.items():
        if target_book and book != target_book:
            continue
        book_dir = COMPLETED / book
        if not book_dir.is_dir():
            print(f"  ⚠ {book}: 不在 06_completed")
            continue
        prov = build_provenance(book, info, rates)
        cost = prov["totals"]["cost_estimated_usd"]
        total += cost
        count += 1
        if not dry:
            (book_dir / "provenance.json").write_text(
                json.dumps(prov, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        print(f"  {book}: {prov['total_pages']}p, ${cost:.2f}")

    print(f"\n=== {count} books, total ~${total:.2f} (estimated) ===")
    if not dry:
        print("\n（每本書 provenance.json 已寫到 06_completed/<book>/）")


if __name__ == "__main__":
    main()
