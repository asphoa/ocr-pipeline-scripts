#!/usr/bin/env python3
"""為 04_completed 下的 32 本舊歸檔書生成 TRIAGE 報告草稿。

掃描每本書的 STATUS.md + complete.md 行數推斷：
- 書類型（教材 / 學術大書 / 庫存／索引）
- 當前實際完成的 pipeline 階段
- 預期 target_stage

輸出到 ~/Documents/Obsidian/Asphodelus/000_Claude/TRIAGE_<book>.md
全部標 approved_by: pending 等用戶確認。

usage:
  python3 scripts/retrofit_triage.py [--dry-run]
"""
import sys
from pathlib import Path
from datetime import datetime

COMPLETED = Path.home() / "Claude/ocr/04_completed"
OBSIDIAN = Path.home() / "Documents/Obsidian/Asphodelus/000_Claude"


# 書類型分類（按書名 keyword）
# (slug_prefix, type, current_stage, target_stage, skip_stages, primary_lang, note)
BOOK_TYPES = {
    # 學術大書（詞典 / 歷史語法），target = 06（從 05 升）
    "Mayrhofer_BandI":         ("academic_lexicon", "06_completed",  "06_completed",  [],     "German + Sanskrit + Avestan + PIE", "Level S 終稿，EWAia 詞源詞典 I"),
    "Mayrhofer_BandII":        ("academic_lexicon", "06_completed", "06_completed", [], "同 BdI", "anomaly review 完整跑完 (247 殘 FP)，1 處真錯修；11 處 Avestan 寫進 STATUS follow-up，按規範學術大書 anomaly review = 06"),
    "Wackernagel_BandI":       ("academic_grammar", "06_completed",  "06_completed",  [],     "German + Sanskrit + Greek + PIE", "Level S 終稿，AiG Lautlehre，p.19 Opus 補修"),
    "Wackernagel_BandII1":     ("academic_grammar", "06_completed", "06_completed", [], "同 BdI", "anomaly review 30 頁完整跑完，9 處真修；殘 22 FP，按規範學術大書 = 06"),
    "Wackernagel_BandII2":     ("academic_grammar", "06_completed", "06_completed", [], "同 BdI", "anomaly review 109 頁完整跑完，80+ 處真修；1 UNCERTAIN p.364 Sogdian βyn 寫進 STATUS follow-up，按規範學術大書 = 06"),
    "Wackernagel_BandIII":     ("academic_grammar", "06_completed", "06_completed", [], "同 BdI", "Vertex 222 + Azure 396 = 618 完整 OCR；55 標 → 53 殘 FP (Azure 格式差異)；12 處真修，按規範學術大書 = 06"),
    "Hauschild_Register":      ("reference_index",  "06_completed",  "06_completed",  ["05_anomaly_reviewed"], "Sanskrit + IAST", "Wackernagel AiG 5 卷本索引，260 頁，雙欄"),
    "Goto_2013":               ("academic_monograph", "06_completed", "06_completed", [],    "German + Sanskrit + Greek + PIE", "Old Indo-Aryan Morphology, 231 頁完整 audit + 5 類遺留"),

    # 教材 / 單冊作品，target = 06（必經 05 Opus full review）
    "Perry_A_Sanskrit_Primer": ("textbook", "06_completed", "06_completed", [], "English + Sanskrit", "完整 proofread，112 chunks 0 殘留"),
    "Goldman_Devavanipravesika": ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit (Devanagari heavy)", "已 review 24/572，剩 548 待 Opus full review；pass-1 copy 完成 19-45"),
    "Ruppel_Cambridge_Intro":  ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "Azure DI 完整 448 頁含 p.105 Opus 補；待 Opus full review"),
    "Deshpande_Sanskrit_Primer": ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "Azure 471 頁，待 reflow 跑通 + Opus review"),
    "Buhler_Leitfaden_1883":   ("textbook", "04_reflowed", "06_completed", [], "German + Sanskrit", "194 頁，待 Opus review"),
    "Lanman_Sanskrit_Reader_1884": ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "448 頁 reader，待 Opus review"),
    "Stenzler_Elementarbuch_1868": ("textbook", "04_reflowed", "06_completed", [], "German + Sanskrit", "182 頁，待 Opus review"),
    "Mayrhofer_Sanskrit_Grammar_Alabama_1972": ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "112 頁英譯版，待 Opus review"),
    "Mayrhofer_Sanskrit_Grammatik_German":     ("textbook", "04_reflowed", "06_completed", [], "German + Sanskrit", "111 頁德原版，W2 修了 168 處 PIE markdown"),
    "Renou_Grammaire_Vedique": ("academic_grammar", "04_reflowed", "06_completed", [], "French + Sanskrit + Vedic", "454 頁，Vedic 語法重要工具書，待 anomaly review + Opus"),
    "Salomon_Indian_Epigraphy": ("academic_monograph", "04_reflowed", "06_completed", [], "English + Sanskrit + Prakrit", "399 頁碑銘學，待 anomaly review"),
    "Kalidasa_Meghaduta_Kale_1947": ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "250 頁 Kale 註本，待 Opus review"),
    "Pancatantra_Olivelle":    ("textbook", "04_reflowed", "06_completed", [], "English + Sanskrit", "257 頁 Olivelle 譯/註，待 Opus review（英譯為主）"),

    # 庫存／泰語教材，target = 06（從 04 跳，不需要 Opus review）
    "BeginningSanskrit1_Ravi_Thai": ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "Sombat 系列 184 頁"),
    "Sanskrit_Basic_MCRU":     ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "374 頁 MCRU 教材"),
    "Sanskrit_LitHistory_Thai": ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "378 頁文學史"),
    "SKT_Thai_1-5":            ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "57 頁"),
    "SKT_Thai_6-10":           ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "35 頁"),
    "SKT_Thai_11-15":          ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "32 頁"),
    "SKT_Thai_16-20":          ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "46 頁 ศ.วิสุทธ์"),
    "SKT_Thai_21-25":          ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "54 頁"),
    "SKT_Thai_26-30":          ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "67 頁"),
    "SKT_Thai_31-34":          ("reference_textbook_thai", "06_completed", "06_completed", ["05_anomaly_reviewed"], "Thai + Sanskrit", "48 頁"),
}


TRIAGE_TEMPLATE = """---
type: triage-report
book: {book}
date: {today}
triaged_by: claude (retrofit from existing 04_completed/STATUS.md)
approved_by: pending
in_progress_by:
current_stage: {current_stage}
target_stage: {target_stage}
book_type: {book_type}
---

# Triage Report — {book}

> **Retrofit notice**: 本書於 2026-05-25 前已在舊 04_completed/，pipeline v3 重構期 retrofit 生成本 triage。
> 詳細 OCR / review 歷史見書內 `{book}/STATUS.md`。

## 1. PDF 評估

- **頁數**：{page_count}
- **主語言 / 內容**：{language}
- **書類型**：`{book_type}`
- **備註**：{note}

## 2. 路徑決策（核心 routing）

- **target_stage**：`{target_stage}`
- **current_stage**：`{current_stage}`
- **expected_path**：`{expected_path}`
- **skip_stages**：`{skip_stages}`
- **reason**：{reason}

### 達到 {target_stage} 的判定條件

{completion_criteria}

## 3. 後續行動

{next_actions}

## 4. Cross-references

- 書目錄：`~/Claude/ocr/04_completed/{book}/`（重構期 legacy 位置，retrofit 完將 mv 到 `{current_stage}`）
- STATUS：`{book}/STATUS.md`
- 主交付物：`{book}/{book}_complete.md`
- AUDIT：`{book}/AUDIT_PROGRESS.md`（如有）
- Obsidian 主狀態：[[OCR_PROJECT_STATUS]]

## 5. Actual Path Taken（書處理完後追加）

歷史路徑（從 STATUS.md / 各 .md 推斷）：
- {actual_path}

retrofit 後 mv 到當前 stage：（待用戶 approve 後執行）

最終 promote 到 06_completed 時間：{promote_date}
"""

REASON_BY_TYPE = {
    "academic_lexicon": "詞源詞典類學術大書。anomaly review 完整跑完即達到 06；不需逐頁 Opus review（詞典條目太多）。已知問題（如 Avestan 字符待人工核）寫到 STATUS follow-ups 即可。",
    "academic_grammar": "歷史語法類學術大書。anomaly review + 全部 detector 標記 triaged 即達到 06；剩餘 FALSE_POSITIVE 自然短頁不阻塞。",
    "academic_monograph": "學術 monograph。anomaly review + 5 類遺留 batch pass 計劃即達到 06。",
    "reference_index": "索引/工具書。OCR + reflow 全頁齊就充分；不需 anomaly review（雙欄索引格式 detector 不適用）也不需 Opus review。直接 04 → 06。",
    "reference_textbook_thai": "泰語梵語教材，當前作 reference 用，advisor 未強調必須校對。reflow 完即 06。",
    "textbook": "教材／單冊作品。必經 Opus full review，⚠/⟨?⟩ 殘留 = 0 才算 06。",
}

COMPLETION_BY_TYPE = {
    "academic_lexicon": "- anomaly review 全部 detector flag 都 triaged（FIXED/NEEDS_REOCR/FALSE_POSITIVE）\n- 字符級錯誤對 PDF 修完（NFC 正確 + 合法字符 whitelist 鎖定）\n- 已知遺留全寫到 STATUS.md follow-ups",
    "academic_grammar": "- anomaly review 完整跑完\n- 真實 OCR 錯誤已修（fence-stripping / 頁眉殘餘 / 希拉混雜 / 缺 anchor 等）\n- detector 殘 FALSE_POSITIVE 已分類記錄",
    "academic_monograph": "- 全本 audit 完成（detector + 人工 sample）\n- 5 類遺留 batch pass 計劃寫明在 STATUS",
    "reference_index": "- raw + reflow 全頁齊\n- 無破損頁（OCR 失敗 / blank 自動填 N/A）",
    "reference_textbook_thai": "- raw + reflow 全頁齊\n- W2 generic_anomaly 跑過，殘 < 15% 即可",
    "textbook": "- Opus full image review 全頁完成\n- ⚠/⟨?⟩ 殘留 = 0\n- 表格 + Devanagari + IAST 對 PDF 圖核驗",
}


def get_page_count(book_dir):
    pages = book_dir / "pages"
    if pages.is_dir():
        return len(list(pages.glob("page_*.md")))
    return "?"


def get_expected_path(current_stage, target_stage, skip):
    # 列出從 01 走到 target 的順序，跳過 skip
    stages = ["01_inputs", "02_triaged", "03_ocr_raw", "04_reflowed",
              "05_anomaly_reviewed", "06_completed"]
    target_idx = stages.index(target_stage)
    path = [s for s in stages[:target_idx + 1] if s not in skip]
    return " → ".join(path)


def get_actual_path(book_type, current_stage):
    # 推斷 historical path（粗略）
    if book_type in ("reference_index", "reference_textbook_thai"):
        return "01_inputs → (Vertex/Azure OCR) → reflow → 04_completed (legacy)"
    if book_type in ("academic_lexicon", "academic_grammar", "academic_monograph"):
        return "01_inputs → (Vertex Gemini OCR) → reflow → anomaly detector → 人工 review → 04_completed (legacy)"
    if book_type == "textbook":
        return "01_inputs → (Vertex/Azure OCR) → reflow → 04_completed (legacy) → 部分 Opus image review"
    return "未知"


def get_next_actions(book_type, current_stage, target_stage):
    if current_stage == target_stage:
        return "- 直接 mv 04_completed/<book>/ → " + current_stage + "/<book>/\n- 完成"
    # 還沒到 target
    if current_stage == "04_reflowed" and target_stage == "06_completed":
        if book_type == "textbook":
            return ("- 進 05_anomaly_reviewed/<book>/（先做 anomaly detector pass）\n"
                    "- 然後 Opus image full review（跨多 session）\n"
                    "- 達標後 mv → 06_completed/")
        if book_type == "academic_grammar":
            return ("- 進 05_anomaly_reviewed/<book>/（先做 wackernagel/mayrhofer detector + 人工 review）\n"
                    "- 達標後 mv → 06_completed/")
    if current_stage == "05_anomaly_reviewed":
        return "- 直接 mv → 06_completed/（anomaly review 已是該書類型終點）"
    return "- （按 expected_path 繼續推進）"


def generate(book, info, dry_run=False):
    book_type, current_stage, target_stage, skip, language, note = info
    book_dir = COMPLETED / book
    page_count = get_page_count(book_dir)

    out = TRIAGE_TEMPLATE.format(
        book=book,
        today=datetime.now().strftime("%Y-%m-%d"),
        current_stage=current_stage,
        target_stage=target_stage,
        book_type=book_type,
        page_count=page_count,
        language=language,
        note=note,
        expected_path=get_expected_path(current_stage, target_stage, skip),
        skip_stages=str(skip),
        reason=REASON_BY_TYPE.get(book_type, "（待補）"),
        completion_criteria=COMPLETION_BY_TYPE.get(book_type, "（待補）"),
        next_actions=get_next_actions(book_type, current_stage, target_stage),
        actual_path=get_actual_path(book_type, current_stage),
        promote_date="（待 retrofit mv 完成後填）",
    )

    target_file = OBSIDIAN / f"TRIAGE_{book}.md"
    if dry_run:
        print(f"[DRY] would write {target_file.name} ({len(out)} chars, current={current_stage}, target={target_stage})")
    else:
        target_file.write_text(out, encoding="utf-8")
        print(f"  ✓ {target_file.name} ({page_count}p, {current_stage} → {target_stage})")


def main():
    dry = "--dry-run" in sys.argv
    print(f"=== Retrofit TRIAGE for {len(BOOK_TYPES)} books ===")
    by_stage = {}
    by_type = {}
    for book, info in BOOK_TYPES.items():
        # 跳過 04_completed 不存在的（safety check）
        if not (COMPLETED / book).is_dir():
            print(f"  ⚠ skip {book} (not in 04_completed/)")
            continue
        generate(book, info, dry_run=dry)
        cur_stage = info[1]
        by_stage.setdefault(cur_stage, []).append(book)
        by_type.setdefault(info[0], []).append(book)

    print()
    print("=== 按當前 stage 分組 ===")
    for s in ["02_triaged", "03_ocr_raw", "04_reflowed", "05_anomaly_reviewed", "06_completed"]:
        if s in by_stage:
            print(f"  {s}: {len(by_stage[s])} 本")
            for b in by_stage[s]:
                print(f"    - {b}")

    print()
    print("=== 按書類型分組 ===")
    for t, books in sorted(by_type.items(), key=lambda x: -len(x[1])):
        print(f"  {t}: {len(books)} 本")


if __name__ == "__main__":
    main()
