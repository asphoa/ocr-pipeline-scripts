#!/usr/bin/env python3
"""
Goto 2013 語言標籤腳本（Opus 設計）。

策略：
  1. 識別 *italic* 形式的語言學引用形式
  2. 檢查緊前的語言縮寫（OAv./YAv./Ved./Grk./Hitt./Goth./Lat./OLith./OIr./...）
  3. 根據明確匹配加 [[tag]]
  4. *-prefixed 形式：根據PIE/PII語境決定 [[ine-pro]] 或 [[iir-pro]]
  5. 模棱兩可的情況跳過，輸出 stats 供人工檢視

設計原則：
  - 高置信度匹配優先（不亂tag）
  - 已有 [[tag]] 的不重複標
  - 書目段（line 2264-2823）整段跳過
  - 索引段（line 2825-6416）按單詞表規則處理
"""

import re
from pathlib import Path

SRC = Path("/Users/asphodelus/Claude/ocr/03_working/Goto_2013/Goto_2013_complete.md")

# ── 範圍邊界（基於文件結構勘察）─────────────────────────────────────────
MAIN_TEXT_END  = 2263   # 正文結束
BIB_START      = 2264
BIB_END        = 2823
INDEX_START    = 2825

# ── 語言縮寫 → 標籤映射 ─────────────────────────────────────────────────
# 順序重要：較長的縮寫先匹配（如 "OAv." 優先於 "Av."）
LANG_PREFIXES = [
    # (前綴, 標籤代碼)
    ("OAv.",     "ae"),
    ("YAv.",     "ae"),
    ("OPers.",   "peo"),
    ("OPers",    "peo"),
    ("OLith.",   "lt"),
    ("OLith",    "lt"),
    ("OIcel.",   "non"),
    ("OIr.",     "sga"),
    ("OCS",      "cu"),
    ("TochA",    "txa"),
    ("TochB",    "txb"),
    ("Toch.",    "txb"),    # 默認 B（書中更常見）
    ("OS.",      "goh"),    # Old Saxon → goh近似
    ("MIA",      "sa"),     # Middle Indo-Aryan → sa
    ("Av.",      "ae"),
    ("Ved.",     "sa-vedic"),
    ("Cl. Skt.", "sa"),
    ("Skt.",     "sa"),
    ("Hitt.",    "hit"),
    ("Lat.",     "la"),
    ("Lith.",    "lt"),
    ("OHG.",     "goh"),
    ("ahd.",     "goh"),
    ("Hom.",     "grc"),
    ("Att.",     "grc"),
    ("Ion.",     "grc"),
    ("Lesb.",    "grc"),
    ("Aeol.",    "grc"),
    ("Myc.",     "grc"),
    ("Grk.",     "grc"),
    ("Goth.",    "got"),
    ("Pāli",     "pi"),
    ("Pā.",      "pi"),
]

# 句子內 RV/AV/MS/TS/ŚB 等 → sa-vedic
VEDIC_TEXTS = re.compile(r'\b(?:RV|AV|MS|TS|ŚB|ŚBM|YV|MSᵐ|YSᵐ|MSᵖ|YSᵖ|JB|TĀ|Br\.|Upaniṣad|Saṃhitā)\b')

# IAST/Devanagari/特殊語言學字符
LING_CHARS = set("āīūṛṝḷḹṭḍṇñśṣḥṃḫəēōàáâǎǔǐìíǔáà"
                 "̥̯̱̄̆̃̌̇"  # combining diacritics
                 "ʰʷʸⁱⁿ⁰¹²³⁴⁵⁶⁷⁸⁹"
                 "*-")

# Italic 引用形式（避免太短或太長以減少誤判）
ITALIC_RE = re.compile(r'(?<!\*)\*([^\s\*\n][^\*\n]{0,80}[^\s\*])\*(?!\*)')

# *-prefixed PIE/PII 重建形式（無 italic 包裹的）
ASTERISK_RE = re.compile(
    r'(?<![\[\*\w])\*([À-ɏa-zA-Z຀-࿿\d\-\.\,̯̥̱̄̆̃̌̇⁰¹²³⁴⁵⁶⁷⁸⁹ⁱⁿʰʷʸ\(\)\?]{2,40})'
)


def has_ling_chars(form: str) -> bool:
    """字串是否包含特殊語言學字符（區分英文強調 vs 真實引用）"""
    return any(c in LING_CHARS for c in form) or '-' in form or '*' in form


def find_lang_prefix(text: str, end_pos: int, lookback: int = 35) -> str:
    """在end_pos前lookback範圍內找最近的語言縮寫，返回對應tag"""
    start = max(0, end_pos - lookback)
    window = text[start:end_pos]
    best_pos  = -1
    best_code = None
    for prefix, code in LANG_PREFIXES:
        idx = window.rfind(prefix)
        if idx > best_pos:
            # 確保緊跟著（最多隔幾個字符如空格、引號、開括號）
            tail = window[idx + len(prefix):]
            if len(tail) <= 5 and not re.search(r'[a-zA-Zα-ωᾀ-ῼА-яऀ-ॿ]', tail):
                best_pos  = idx
                best_code = code
    return best_code


def detect_pie_context(text: str, end_pos: int, lookback: int = 60) -> str:
    """判斷*-form應該用 ine-pro 還是 iir-pro"""
    start = max(0, end_pos - lookback)
    window = text[start:end_pos]
    if "PII" in window or "Indo-Iran." in window or "Proto-Indo-Ir" in window:
        return "iir-pro"
    return "ine-pro"


def is_already_tagged(text: str, pos: int) -> bool:
    """檢查pos前是否已有 [[xxx]] 標籤"""
    # 往前看 20 字符
    chk = text[max(0, pos-20):pos]
    return bool(re.search(r'\[\[[a-z-]+\]\]\s*$', chk))


def tag_main_text(text: str) -> tuple:
    """處理正文部分（不含書目和索引）。返回 (處理後文字, stats)"""
    stats = {"italic_tagged": 0, "asterisk_tagged": 0, "italic_skipped": 0}
    tag_log = []

    # ── 第二遍：tag italic 引用 ────────────────────────────────────────────
    def italic_repl(m):
        full = m.group(0)
        form = m.group(1).strip()
        start = m.start()
        # 已標籤跳過
        if is_already_tagged(text, start):
            stats["italic_skipped"] += 1
            return full
        # 純英文強調短語（無diacritics無連字符）跳過
        if not has_ling_chars(form):
            stats["italic_skipped"] += 1
            return full
        # 已包含內嵌 [[tag]] 的跳過
        if "[[" in form:
            return full

        # ── 規則 A：italic 內以 * 開頭 → PIE/PII 重建式 ──────────────
        if form.startswith("*"):
            code = detect_pie_context(text, start)
            stats["italic_tagged"] += 1
            tag_log.append((start, code, form[:40]))
            return f"[[{code}]]" + full

        # ── 規則 B：找語言前綴 ──────────────────────────────────────
        code = find_lang_prefix(text, start)
        if code:
            stats["italic_tagged"] += 1
            tag_log.append((start, code, form[:40]))
            return f"[[{code}]]" + full

        # ── 規則 C：希臘字母 → grc ──────────────────────────────────
        if re.search(r'[α-ωΑ-Ωᾀ-ῼϜϝ]', form):
            stats["italic_tagged"] += 1
            tag_log.append((start, "grc", form[:40]))
            return f"[[grc]]" + full

        # ── 規則 D：強Sanskrit/Vedic indicators in context ─────────
        if VEDIC_TEXTS.search(text[max(0, start-80):start]):
            stats["italic_tagged"] += 1
            tag_log.append((start, "sa-vedic", form[:40]))
            return f"[[sa-vedic]]" + full

        # ── 規則 E：有梵文diacritics → 默認 sa-vedic ──────────────
        if any(c in form for c in "āīūṛṝṭḍṇñśṣḥṃ"):
            stats["italic_tagged"] += 1
            tag_log.append((start, "sa-vedic-default", form[:40]))
            return f"[[sa-vedic]]" + full

        stats["italic_skipped"] += 1
        return full

    # 先處理 italic（消費掉 *form* 模式，避免被asterisk regex誤捕）
    text = ITALIC_RE.sub(italic_repl, text)

    # ── 後處理：tag 殘留的 *-prefixed PIE/PII forms（不在italic內的）──────
    def asterisk_repl(m):
        form = m.group(1)
        start = m.start()
        if is_already_tagged(text, start):
            return m.group(0)
        if form in ('', ' ') or len(form) < 2:
            return m.group(0)
        if not has_ling_chars(form):
            return m.group(0)
        code = detect_pie_context(text, start)
        stats["asterisk_tagged"] += 1
        return f"[[{code}]]" + m.group(0)

    text = ASTERISK_RE.sub(asterisk_repl, text)

    return text, stats, tag_log


def main():
    lines = SRC.read_text(encoding="utf-8").splitlines(keepends=True)

    # 切分
    main_text = "".join(lines[:MAIN_TEXT_END])
    bib_text  = "".join(lines[MAIN_TEXT_END:BIB_END])
    idx_text  = "".join(lines[BIB_END:])

    print(f"正文：{len(main_text):,} 字符（line 1-{MAIN_TEXT_END}）")
    print(f"書目：{len(bib_text):,} 字符（line {MAIN_TEXT_END+1}-{BIB_END}），跳過")
    print(f"索引：{len(idx_text):,} 字符（line {BIB_END+1}+）")

    # 處理正文
    print("\n── 處理正文 ──")
    main_tagged, stats, log = tag_main_text(main_text)
    print(f"Italic 已加標籤: {stats['italic_tagged']}")
    print(f"Italic 跳過: {stats['italic_skipped']}")
    print(f"*-prefix 已加標籤: {stats['asterisk_tagged']}")

    # 索引部分用相同邏輯處理（每條目通常前綴語言縮寫或直接是italic）
    print("\n── 處理索引 ──")
    idx_tagged, idx_stats, idx_log = tag_main_text(idx_text)
    print(f"Italic 已加標籤: {idx_stats['italic_tagged']}")
    print(f"*-prefix 已加標籤: {idx_stats['asterisk_tagged']}")

    # 寫回
    result = main_tagged + bib_text + idx_tagged
    SRC.write_text(result, encoding="utf-8")
    print(f"\n總標籤新增: {stats['italic_tagged'] + stats['asterisk_tagged'] + idx_stats['italic_tagged'] + idx_stats['asterisk_tagged']}")
    print(f"輸出: {SRC}")


if __name__ == "__main__":
    main()
