"""
Mayrhofer Band I — NFC 正規化診斷（只診斷不改文件）

掃 final/page_*.md，比對 unicodedata.normalize('NFC', content) 與原內容，
統計：
- 哪些頁有 non-NFC 字符
- 每頁差異字符序列數
- 全書出現的不同非 NFC 字符組合及頻次（按 codepoint 序列分組）
- 抽樣展示前後對比 + 上下文

輸出：working/Mayrhofer_BandI/nfc_diag.md

用法：python3 ~/Claude/ocr/scripts/mayrhofer_nfc_diag.py
"""

import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

FINAL_DIR = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI/final"
REPORT    = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI/nfc_diag.md"

# 上下文窗口（字符數）
CTX = 30


def codepoint_repr(s: str) -> str:
    """把字符串裏每個 codepoint 顯示為 U+XXXX (NAME)，便於人眼確認"""
    parts = []
    for ch in s:
        try:
            name = unicodedata.name(ch)
        except ValueError:
            name = "?"
        parts.append(f"U+{ord(ch):04X} ({name})")
    return " + ".join(parts)


def find_diff_runs(original: str, normalized: str):
    """
    在 original 與 normalized 之間找出所有差異的 (original_segment, normalized_segment, original_start_idx)。

    策略：因為 NFC 通常是合併（codepoint 數量可能減少或不變），用同步遊標
    對齊兩串。任一邊發生差異，就向前各自吞掉一段直到重新對齊。
    """
    runs = []
    i = j = 0
    n, m = len(original), len(normalized)
    while i < n and j < m:
        if original[i] == normalized[j]:
            i += 1
            j += 1
            continue
        # 找下一個對齊點：原則上 NFC 只合併 base+combining marks 序列
        # 簡單做法：分別向前掃過所有 combining marks，找到下一個共同 base
        oi = i
        nj = j
        # 吞掉 original 中以非 combining 起始 + 後續 combining marks 的整個 cluster
        # 然後比對 normalized 對應段
        # 因為 NFC 是冪等且確定性的，從同一個 base codepoint 開始的 cluster 在
        # 兩串裏會以相同方式結束 — 所以掃到下一個 i 處 ord==normalized[j] 即可

        # 更穩的做法：把雙方都按 grapheme-ish cluster 切（base + combining）然後比對
        # 這裡用簡化版：吃到下一個非 combining 字符
        def cluster_end(s, k):
            # 從 k 開始的 cluster：一個 base + 零或多個 combining
            if k >= len(s):
                return k
            end = k + 1
            while end < len(s) and unicodedata.combining(s[end]):
                end += 1
            return end

        oi_end = cluster_end(original, i)
        nj_end = cluster_end(normalized, j)
        runs.append((original[i:oi_end], normalized[j:nj_end], i))
        i = oi_end
        j = nj_end

    # 如果一邊還有殘餘
    if i < n or j < m:
        runs.append((original[i:], normalized[j:], i))

    return runs


def context_around(text: str, idx: int, length: int) -> str:
    """取以 idx 為起點、長度 length 的片段的上下文（前後各 CTX 字符）"""
    start = max(0, idx - CTX)
    end   = min(len(text), idx + length + CTX)
    ctx = text[start:end]
    # 把控制字符顯示出來
    ctx = ctx.replace("\n", "⏎").replace("\t", "→")
    return ctx


def main():
    pages = sorted(FINAL_DIR.glob("page_*.md"))
    print(f"掃描 {len(pages)} 個 page_*.md 文件 …")

    total_pages          = len(pages)
    pages_with_diff      = 0
    pages_diff_counts    = {}          # filename -> diff_run_count
    pages_sample_runs    = {}          # filename -> first 3 (orig, norm, idx) runs
    global_seq_counter   = Counter()   # (orig_seq, norm_seq) -> count
    pages_using_seq      = defaultdict(set)  # (orig_seq, norm_seq) -> set of filenames

    for page in pages:
        content = page.read_text(encoding="utf-8")
        normalized = unicodedata.normalize("NFC", content)
        if content == normalized:
            continue

        runs = find_diff_runs(content, normalized)
        pages_with_diff += 1
        pages_diff_counts[page.name] = len(runs)
        pages_sample_runs[page.name] = runs[:3]

        for orig_seq, norm_seq, _idx in runs:
            global_seq_counter[(orig_seq, norm_seq)] += 1
            pages_using_seq[(orig_seq, norm_seq)].add(page.name)

    # 構造報告
    lines = []
    lines.append("# Mayrhofer Band I — NFC 正規化診斷報告")
    lines.append("")
    lines.append(f"生成日期：2026-05-20  ")
    lines.append(f"掃描目錄：`{FINAL_DIR}`")
    lines.append("")
    lines.append("## 概覽")
    lines.append("")
    lines.append(f"- 總頁數（`page_*.md`）：**{total_pages}**")
    lines.append(f"- 含 non-NFC 字符序列的頁數：**{pages_with_diff}**")
    lines.append(f"- 不含 non-NFC 字符的頁數：**{total_pages - pages_with_diff}**")
    lines.append(f"- 全書 non-NFC 字符序列總出現次數：**{sum(global_seq_counter.values())}**")
    lines.append(f"- 不同的 non-NFC 字符序列種類數：**{len(global_seq_counter)}**")
    lines.append("")

    # 全書字符序列頻次表
    lines.append("## 全書 non-NFC 字符序列頻次（按出現次數降序）")
    lines.append("")
    if not global_seq_counter:
        lines.append("（無 non-NFC 字符序列。整本書已是 NFC 形式。）")
    else:
        lines.append("| # | 原序列 (codepoints) | NFC 後 (codepoints) | 出現次數 | 影響頁數 |")
        lines.append("|---|---|---|---:|---:|")
        for i, ((orig, norm), cnt) in enumerate(global_seq_counter.most_common(), 1):
            n_pages = len(pages_using_seq[(orig, norm)])
            orig_display = f"`{orig}` = {codepoint_repr(orig)}"
            norm_display = f"`{norm}` = {codepoint_repr(norm)}"
            lines.append(f"| {i} | {orig_display} | {norm_display} | {cnt} | {n_pages} |")
    lines.append("")

    # 各頁差異統計
    lines.append("## 各頁差異統計")
    lines.append("")
    if not pages_diff_counts:
        lines.append("（無頁面需要規範化。）")
    else:
        lines.append("| 頁面 | 差異字符序列數 |")
        lines.append("|---|---:|")
        for name in sorted(pages_diff_counts):
            lines.append(f"| `{name}` | {pages_diff_counts[name]} |")
    lines.append("")

    # 抽樣展示前 5 個有差異頁的具體上下文
    lines.append("## 抽樣示例（前 5 個有差異頁，每頁最多 3 處）")
    lines.append("")
    if pages_diff_counts:
        sample_pages = sorted(pages_diff_counts.keys())[:5]
        for name in sample_pages:
            lines.append(f"### `{name}`")
            lines.append("")
            content = (FINAL_DIR / name).read_text(encoding="utf-8")
            for orig_seq, norm_seq, idx in pages_sample_runs[name]:
                ctx = context_around(content, idx, len(orig_seq))
                lines.append(f"- 位置 {idx}：`{orig_seq}` → `{norm_seq}`")
                lines.append(f"  - 原 codepoints: {codepoint_repr(orig_seq)}")
                lines.append(f"  - NFC codepoints: {codepoint_repr(norm_seq)}")
                lines.append(f"  - 上下文：`…{ctx}…`")
                lines.append("")
    lines.append("")

    # 結論建議
    lines.append("## 建議")
    lines.append("")
    if not global_seq_counter:
        lines.append("整本書已是 NFC 形式，無需規範化。")
    else:
        lines.append("- 規範化是**無損**操作：NFC 只合併等價的 base+combining 序列為已預組合的單個 codepoint，不改變顯示形式")
        lines.append("- 規範化前必須備份 `final/` → `final_pre_nfc_backup/`")
        lines.append("- 規範化後做 verify pass：對每個文件確認 `content == unicodedata.normalize('NFC', content)`")
        lines.append("- 重點檢査表中出現次數最多的幾個序列，確保 NFC 後形式符合預期（特別是 IAST 變音字符如 ā́、ī̆ 等）")

    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"報告已寫入：{REPORT}")
    print(f"頁數：{total_pages}，含 non-NFC 頁數：{pages_with_diff}，"
          f"序列種類：{len(global_seq_counter)}，總出現次數：{sum(global_seq_counter.values())}")


if __name__ == "__main__":
    main()
