"""
Mayrhofer Band I — Combining marks 異常診斷（只診斷不改）

對每個 final/page_*.md 做 NFD 分解，逐字符掃描，遇到關心的 combining mark
（U+0301 acute / U+0304 macron / U+0307 dot above）時檢查前面最近的 base：

- base 在白名單裏 → 合法（默認跳過）
- base 在「可疑白名單」裏 → 雖合法但這書罕見，flag 為 suspicious
- base 不在任何白名單 → flag 為 anomaly

輸出：working/Mayrhofer_BandI/combining_diag.md

用法：python3 ~/Claude/ocr/scripts/mayrhofer_combining_diag.py
"""

import unicodedata
from collections import defaultdict, Counter
from pathlib import Path

FINAL_DIR = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI/final"
REPORT    = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI/combining_diag.md"

CTX = 10  # 上下文字符數（每邊）

MARKS_OF_INTEREST = {
    "́": "combining acute (U+0301)",
    "̄": "combining macron (U+0304)",
    "̇": "combining dot above (U+0307)",
}

# Latin 元音 + 共鳴音（梵語/PIE 中可帶重音/長音的字符）
LATIN_VOWELS_SONORANTS = set("aAeEiIoOuUyYrRlLmMnN")
# 希臘元音
GREEK_VOWELS = set("αεηιουωΑΕΗΙΟΥΩ")

ALLOWED_BASES = {
    # Avestan 加白：š ŋ x (Hoffmann-Narten 轉寫系統 palatalized 變體)
    "́": LATIN_VOWELS_SONORANTS | GREEK_VOWELS | set("šŋx"),
    # Avestan 加白：ə (Old Avestan 長 schwa ə̄) + V (元規則 placeholder)
    "̄": LATIN_VOWELS_SONORANTS | GREEK_VOWELS | set("əV"),
    # 梵語/IE 中合理帶 dot-above 的字符：ṁ ṅ ḣ ḋ ṗ ḃ ġ ṡ ż ṫ etc.
    "̇": set("mMnNhHsSrRlLdDtTpPbBgGkKcCzZ"),
}

# 雖合法但罕見、容易是 OCR 錯位 → flag as suspicious
SUSPICIOUS_BASES = {
    "́": set("mMnNrRlL"),  # m/n/r/l + acute 在這書罕見
    "̄": set("mMnNrRlL"),
    "̇": set(),
}


def real_base(ch):
    """字符 ch 的「真正 base」：NFD 分解後第一個非 combining 字符。
    例：ā(U+0101) → a；ḿ(U+1E3F) → m；ś(U+015B) → s。"""
    if ch is None:
        return None
    for c in unicodedata.normalize("NFD", ch):
        if unicodedata.combining(c) == 0:
            return c
    return None


def context_at(text, idx, length=1):
    start = max(0, idx - CTX)
    end   = min(len(text), idx + length + CTX)
    return text[start:end].replace("\n", "⏎").replace("\t", "→")


def scan_file(path):
    """
    只掃原文中以「裸 combining codepoint」形式存在的標記（U+0301 / U+0304 / U+0307）。
    預組合字符（如 ś U+015B、ā U+0101）不分解，因為那是合法 codepoint，不是 OCR 錯誤。

    對找到的每個裸 combining mark：
    - 看前一個字符（如果它是 base/非 combining）作為它的 base
    - 不在 ALLOWED_BASES：anomaly
    - 在 ALLOWED_BASES 但在 SUSPICIOUS_BASES：suspicious
    - 否則：合法，跳過
    """
    content = path.read_text(encoding="utf-8")
    anomalies = []
    suspicious = []

    for i, ch in enumerate(content):
        if ch not in MARKS_OF_INTEREST:
            continue
        # 找前一個非 combining 字符作為 base
        # （如果前面是另一個 combining mark，繼續往前找）
        j = i - 1
        base = None
        while j >= 0:
            if unicodedata.combining(content[j]) == 0:
                base = content[j]
                break
            j -= 1

        rbase = real_base(base)
        entry = {
            "nfc_idx": i,
            "base": base if base is not None else "<none>",
            "real_base": rbase if rbase is not None else "<none>",
            "mark": ch,
            "context": context_at(content, i),
        }
        if base is None:
            entry["severity"] = "anomaly"
            anomalies.append(entry)
            continue
        if rbase not in ALLOWED_BASES[ch]:
            entry["severity"] = "anomaly"
            anomalies.append(entry)
        elif base in SUSPICIOUS_BASES[ch]:
            # suspicious 用 base 字符本身判斷（裸字符 m/n/r/l），不對預組合 ṛ ḷ ṇ
            # 等梵語字符 flag — 後者 + acute 是合法且常見
            entry["severity"] = "suspicious"
            suspicious.append(entry)

    return anomalies, suspicious


def main():
    pages = sorted(FINAL_DIR.glob("page_*.md"))
    print(f"掃描 {len(pages)} 個文件 …")

    by_class = defaultdict(list)            # (mark, severity) -> [entry]
    pages_in_class = defaultdict(set)       # (mark, severity) -> set of filenames

    for page in pages:
        anomalies, suspicious = scan_file(page)
        for e in anomalies:
            e["file"] = page.name
            key = (e["mark"], "anomaly")
            by_class[key].append(e)
            pages_in_class[key].add(page.name)
        for e in suspicious:
            e["file"] = page.name
            key = (e["mark"], "suspicious")
            by_class[key].append(e)
            pages_in_class[key].add(page.name)

    total = sum(len(v) for v in by_class.values())

    # 報告
    lines = []
    lines.append("# Mayrhofer Band I — Combining Marks 異常診斷")
    lines.append("")
    lines.append("生成日期：2026-05-20  ")
    lines.append(f"掃描目錄：`{FINAL_DIR}`")
    lines.append("")
    lines.append("## 概覽")
    lines.append("")
    lines.append(f"- 掃描頁數：**{len(pages)}**")
    lines.append(f"- 異常+可疑組合總數：**{total}**")
    lines.append("")
    lines.append("### 白名單定義（合法 base）")
    lines.append("")
    lines.append("- **combining acute (U+0301)** / **combining macron (U+0304)**：")
    lines.append(f"  - Latin 元音 + 共鳴音：`{''.join(sorted(LATIN_VOWELS_SONORANTS))}`")
    lines.append(f"  - 希臘元音：`{''.join(sorted(GREEK_VOWELS))}`")
    lines.append("- **combining dot above (U+0307)**：")
    lines.append(f"  - 梵語/IE 常用：`{''.join(sorted(ALLOWED_BASES[chr(0x0307)]))}`")
    lines.append("")
    lines.append("### 可疑（合法但這書罕見）")
    lines.append("")
    lines.append("- acute/macron 跟 `m M n N r R l L` 後 — 多半是 OCR 錯位（acute 跟錯了 base）")
    lines.append("")

    lines.append("## 按類別統計")
    lines.append("")
    lines.append("| 類別 | mark | 個數 | 影響頁數 |")
    lines.append("|---|---|---:|---:|")
    for (mark, sev), entries in sorted(by_class.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        mark_label = MARKS_OF_INTEREST.get(mark, f"U+{ord(mark):04X}")
        lines.append(f"| {sev} | {mark_label} | {len(entries)} | {len(pages_in_class[(mark, sev)])} |")
    lines.append("")

    # 每類細看
    for (mark, sev), entries in sorted(by_class.items()):
        mark_label = MARKS_OF_INTEREST.get(mark, f"U+{ord(mark):04X}")
        lines.append(f"## {sev.title()} — {mark_label}")
        lines.append("")
        lines.append(f"共 **{len(entries)}** 個，分佈在 **{len(pages_in_class[(mark, sev)])}** 個文件")
        lines.append("")
        by_base = Counter(e["base"] for e in entries)
        lines.append("**按 base 字符分組**：")
        lines.append("")
        for b, cnt in by_base.most_common():
            b_repr = f"`{b}`" if b != "<none>" else "`<none>`"
            try:
                bname = unicodedata.name(b) if b != "<none>" else ""
            except (ValueError, TypeError):
                bname = ""
            lines.append(f"- {b_repr} (U+{ord(b):04X} {bname}) 後跟 {mark_label}：{cnt} 次"
                         if b != "<none>" else
                         f"- {b_repr} 後跟 {mark_label}：{cnt} 次")
        lines.append("")
        lines.append(f"**樣本（前 10 個）**：")
        lines.append("")
        for e in entries[:10]:
            base_disp = f"`{e['base']}` (U+{ord(e['base']):04X})" if e["base"] != "<none>" else "`<none>`"
            lines.append(f"- `{e['file']}` NFC 位置 {e['nfc_idx']}：base={base_disp}")
            lines.append(f"  - 上下文：`{e['context']}`")
        lines.append("")

    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"報告寫入：{REPORT}")
    print(f"異常+可疑總數：{total}")


if __name__ == "__main__":
    main()
