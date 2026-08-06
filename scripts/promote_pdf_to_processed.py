#!/usr/bin/env python3
"""把 06_completed/ 對應的源 PDF 從 01_inputs/<cat>/ 挪到 01_inputs/processed/<cat>/。

掃 06_completed/ 列當前已完成的書，按 lookup table 找對應 PDF，mv 到 processed/。

usage:
  python3 scripts/promote_pdf_to_processed.py --dry-run
  python3 scripts/promote_pdf_to_processed.py
"""
import sys
import shutil
from pathlib import Path

OCR = Path.home() / "Claude/ocr"
COMPLETED = OCR / "06_completed"
INPUTS = OCR / "01_inputs"
PROCESSED = INPUTS / "processed"

# 06_completed book name → source PDF name (with category)
# (category, pdf_filename)
LOOKUP = {
    # IE/04_吠陀語法與文獻/
    "Mayrhofer_BandI":          ("IE/05_Mayrhofer_詞源辭書", "Mayrhofer_EWAia_Band_I.pdf"),
    "Mayrhofer_BandII":         ("IE/05_Mayrhofer_詞源辭書", "Mayrhofer_EWAia_Band_II.pdf"),
    "Wackernagel_BandI":        ("IE/04_吠陀語法與文獻", "Wackernagel_Bd_I_Lautlehre.pdf"),
    "Wackernagel_BandII1":      ("IE/04_吠陀語法與文獻", "Wackernagel_Bd_II_1_Nominalkomposition.pdf"),
    "Wackernagel_BandII2":      ("IE/04_吠陀語法與文獻", "Wackernagel_Bd_II_2_Nominalsuffixe.pdf"),
    "Wackernagel_BandIII":      ("IE/04_吠陀語法與文獻", "Wackernagel_Bd_III_Deklination_Pronomen.pdf"),
    "Goto_2013":                ("IE/04_吠陀語法與文獻", "Goto_Old_Indo-Aryan_Morphology_2013.pdf"),
    "Hauschild_Register":       ("IE/04_吠陀語法與文獻", "Hauschild_Register_zur_AiG.pdf"),

    # core_texts/
    # Perry: PDF 在 archive/test_pdfs/，早期試水，不挪
    "BeginningSanskrit1_Ravi_Thai": ("core_texts", "620909 BeginningSanskrit1 ระวี จันทร์ส่อง.pdf"),
    "Sanskrit_Basic_MCRU":      ("core_texts", "สันสกฤตพื้นฐาน (มจร - Phra Thep?).pdf"),
    "Sanskrit_LitHistory_Thai": ("core_texts", "ประวัติวรรณคดีสันสกฤต.pdf"),
    "SKT_Thai_1-5":             ("core_texts", "SKT_1-5 แบบเรียนภาษาสันสกฤต (บทที่ 1-5).pdf"),
    "SKT_Thai_6-10":            ("core_texts", "SKT_6-10 แบบเรียนภาษาสันสกฤต (บทที่ 6-10).pdf"),
    "SKT_Thai_11-15":           ("core_texts", "SKT_11-15 แบบเรียนภาษาสันสกฤต (บทที่ 11-15).pdf"),
    "SKT_Thai_16-20":           ("core_texts", "SKT_16-20 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 16-20).pdf"),
    "SKT_Thai_21-25":           ("core_texts", "SKT_21-25 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 21-25).pdf"),
    "SKT_Thai_26-30":           ("core_texts", "SKT_26-30 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 26-30).pdf"),
    "SKT_Thai_31-34":           ("core_texts", "SKT_31-34 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 31-34).pdf"),
}


def main():
    dry = "--dry-run" in sys.argv
    print(f"=== Promote PDFs to processed/ {'(DRY)' if dry else '(REAL)'} ===")

    if not COMPLETED.is_dir():
        print(f"✗ {COMPLETED} 不存在")
        return 1

    completed_books = sorted([d.name for d in COMPLETED.iterdir() if d.is_dir()])
    print(f"06_completed/ 含 {len(completed_books)} 本書\n")

    moved, skipped, missing = 0, 0, 0
    for book in completed_books:
        if book not in LOOKUP:
            print(f"  ⚠ {book}: 不在 lookup 表，需手動處理")
            missing += 1
            continue
        cat, pdf_name = LOOKUP[book]
        src = INPUTS / cat / pdf_name
        dest_dir = PROCESSED / cat
        dest = dest_dir / pdf_name

        if not src.exists():
            print(f"  ⚠ {book}: source PDF 不在 {src}")
            missing += 1
            continue
        if dest.exists():
            print(f"  · {book}: 已在 processed/，跳過")
            skipped += 1
            continue

        if dry:
            print(f"  [DRY] mv {src.relative_to(INPUTS)} → processed/{cat}/")
        else:
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            print(f"  ✓ {book}: {pdf_name} → processed/{cat}/")
            moved += 1

    print(f"\n結果：moved={moved}, skipped={skipped}, missing={missing}")
    if missing:
        print("\n missing 的書需要查實際 PDF 路徑後加進 LOOKUP table")


if __name__ == "__main__":
    sys.exit(main() or 0)
