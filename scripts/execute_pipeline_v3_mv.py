#!/usr/bin/env python3
"""Pipeline v3 重構：把 04_completed (legacy) 31 本書按 triage current_stage 分配到新階段目錄。

按 TRIAGE_INDEX.md 的 ALL_APPROVE，所有 31 本書 approve。
- 19 本 → 06_completed/
- 12 本 → 04_reflowed/

usage:
  python3 scripts/execute_pipeline_v3_mv.py --dry-run
  python3 scripts/execute_pipeline_v3_mv.py        # real
"""
import sys
import shutil
from pathlib import Path

OCR = Path.home() / "Claude/ocr"
SRC = OCR / "04_completed"

# (book, target_stage)
PLAN = [
    # 19 本 → 06_completed
    ("Mayrhofer_BandI",                          "06_completed"),
    ("Mayrhofer_BandII",                         "06_completed"),
    ("Wackernagel_BandI",                        "06_completed"),
    ("Wackernagel_BandII1",                      "06_completed"),
    ("Wackernagel_BandII2",                      "06_completed"),
    ("Wackernagel_BandIII",                      "06_completed"),
    ("Goto_2013",                                "06_completed"),
    ("Hauschild_Register",                       "06_completed"),
    ("Perry_A_Sanskrit_Primer",                  "06_completed"),
    ("BeginningSanskrit1_Ravi_Thai",             "06_completed"),
    ("Sanskrit_Basic_MCRU",                      "06_completed"),
    ("Sanskrit_LitHistory_Thai",                 "06_completed"),
    ("SKT_Thai_1-5",                             "06_completed"),
    ("SKT_Thai_6-10",                            "06_completed"),
    ("SKT_Thai_11-15",                           "06_completed"),
    ("SKT_Thai_16-20",                           "06_completed"),
    ("SKT_Thai_21-25",                           "06_completed"),
    ("SKT_Thai_26-30",                           "06_completed"),
    ("SKT_Thai_31-34",                           "06_completed"),
    # 12 本 → 04_reflowed
    ("Goldman_Devavanipravesika",                "04_reflowed"),
    ("Ruppel_Cambridge_Intro",                   "04_reflowed"),
    ("Deshpande_Sanskrit_Primer",                "04_reflowed"),
    ("Buhler_Leitfaden_1883",                    "04_reflowed"),
    ("Lanman_Sanskrit_Reader_1884",              "04_reflowed"),
    ("Stenzler_Elementarbuch_1868",              "04_reflowed"),
    ("Mayrhofer_Sanskrit_Grammar_Alabama_1972",  "04_reflowed"),
    ("Mayrhofer_Sanskrit_Grammatik_German",      "04_reflowed"),
    ("Kalidasa_Meghaduta_Kale_1947",             "04_reflowed"),
    ("Pancatantra_Olivelle",                     "04_reflowed"),
    ("Renou_Grammaire_Vedique",                  "04_reflowed"),
    ("Salomon_Indian_Epigraphy",                 "04_reflowed"),
]


def main():
    dry = "--dry-run" in sys.argv
    print(f"=== Pipeline v3 mv {'(DRY-RUN)' if dry else '(REAL)'} ===")
    print(f"Source: {SRC}")
    print()

    # Validate: source exists, destinations exist
    if not SRC.is_dir():
        print(f"✗ Source 不存在: {SRC}")
        return 1
    for stage in ("04_reflowed", "06_completed"):
        if not (OCR / stage).is_dir():
            print(f"✗ Dest 不存在: {OCR / stage}")
            return 1

    moved, skipped, errors = 0, 0, 0
    for book, target in PLAN:
        src = SRC / book
        dest_parent = OCR / target
        dest = dest_parent / book

        if not src.exists():
            print(f"  ⚠ skip {book}: source 不存在")
            skipped += 1
            continue
        if dest.exists():
            print(f"  ⚠ skip {book}: dest 已存在 {dest}")
            skipped += 1
            continue

        if dry:
            n_pages = len(list((src / "pages").glob("page_*.md"))) if (src / "pages").is_dir() else "?"
            print(f"  [DRY] mv {book}/ ({n_pages}p) → {target}/")
        else:
            try:
                shutil.move(str(src), str(dest))
                print(f"  ✓ {book}/ → {target}/")
                moved += 1
            except Exception as e:
                print(f"  ✗ {book}: {e}")
                errors += 1

    print()
    print(f"=== 結果 ===")
    print(f"  mv 成功: {moved}")
    print(f"  skip:    {skipped}")
    print(f"  errors:  {errors}")

    if not dry and errors == 0:
        # 檢査舊 04_completed 是否空
        remaining = list(SRC.iterdir())
        non_hidden = [p for p in remaining if not p.name.startswith(".")]
        print(f"  舊 04_completed 殘留: {len(non_hidden)} 項")
        for p in non_hidden:
            print(f"    - {p.name}")


if __name__ == "__main__":
    sys.exit(main() or 0)
