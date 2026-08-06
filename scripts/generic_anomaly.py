"""
通用 OCR 異常檢測（語種無關）。
適用 04_completed/ 下任何 pages/page_*.md 結構的書。

檢查項：
  - 括號 / 引號 平衡
  - U+FFFD replacement char
  - 空頁 / 超短頁 (< 50 chars)
  - 超長頁 (> 12000 chars, 可能拼接錯)
  - 未閉合 markdown (*, **, _, ~~, ```)
  - 多個 H1 (running header bleed-through)
  - 孤立 <figure> / 空 figure block
  - 連續非字母堆 (≥ 8 連續符號)
  - OCR 字符混淆嫌疑: 0/O, 1/l/I, 5/S 在字母上下文
  - markdown table 行 pipe count 不一致

用法：
  .venv/bin/python scripts/generic_anomaly.py <04_completed/book_dir>
  # → 寫 anomalies.md 到 book_dir 下
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path


def check_bracket_balance(text):
    """Proper bracket matching：追蹤 depth，flag 真正未閉合的 (。
    多餘 ) 不 flag（多半是 inline list markers 或學術引文如 (SIP 1–11)）。"""
    issues = []
    for o, c, name in [("(", ")", "()"), ("[", "]", "[]"), ("{", "}", "{}")]:
        depth = 0
        for ch in text:
            if ch == o:
                depth += 1
            elif ch == c:
                if depth > 0:
                    depth -= 1
        # depth 末了 = 真實未閉合的 開括號 數
        if depth >= 3:
            issues.append(f"{name} 未閉合 開括號 × {depth}")
    return issues


def check_replacement_char(text):
    n = text.count("�")
    if n > 0:
        return [f"U+FFFD 替換字符 × {n}"]
    return []


def check_empty_or_short(text):
    s = text.strip()
    if not s:
        return ["空頁"]
    if len(s) < 50:
        return [f"超短頁 ({len(s)} chars)"]
    return []


def check_too_long(text):
    if len(text) > 12000:
        return [f"超長頁 ({len(text)} chars, 可能拼接錯)"]
    return []


def check_unclosed_markdown(text):
    """準確 count stray *：依序剝離 horizontal rule、inscription markers、code、bold-italic、bold、italic。"""
    issues = []
    cleaned = re.sub(r'```[^`]*?```', '', text, flags=re.DOTALL)
    cleaned = re.sub(r'\\\*', '', cleaned)
    # 行首 horizontal rule (*** 或 --- 樣式)
    cleaned = re.sub(r'(?m)^\*{3,}\s*$', '', cleaned)
    # 碑刻 / 詩節 編輯標記 [*/], [*1], [*23] 等
    cleaned = re.sub(r'\[\*[/\d]+\]', '', cleaned)
    # 列表項
    cleaned = re.sub(r'^\* ', '', cleaned, flags=re.MULTILINE)
    # 注意順序：先剝最長的 ***bolditalic***
    cleaned = re.sub(r'\*\*\*[^*]+?\*\*\*', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\*\*[^*]+?\*\*', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\*[^*]+?\*', '', cleaned, flags=re.DOTALL)
    stray = cleaned.count('*')
    if stray >= 5:
        issues.append(f"stray italic markers × {stray}")

    fence_count = len(re.findall(r'```', text))
    if fence_count % 2 != 0:
        issues.append(f"未閉合 ``` code fence")
    return issues


def check_h1_proliferation(text):
    h1_lines = [l for l in text.split('\n') if re.match(r'^# [^#]', l)]
    if len(h1_lines) >= 3:
        return [f"多個 H1 標題 ({len(h1_lines)} 個, 可能 running header 誤判)"]
    return []


def check_figure_blocks(text):
    issues = []
    open_n = text.count('<figure>')
    close_n = text.count('</figure>')
    if open_n != close_n:
        issues.append(f"<figure> 不配對: {open_n} 開 vs {close_n} 閉")
    # 空 figure
    empty_figs = re.findall(r'<figure>\s*</figure>', text)
    if empty_figs:
        issues.append(f"空 <figure> block × {len(empty_figs)}")
    return issues


def check_symbol_runs(text):
    """連續 ≥ 8 個非字母非空白非 markdown 標記字符。"""
    pattern = re.compile(r'[^\w\sऀ-ॿ฀-๿ -ɏա-ֿ*_\-#>|:.,;!?\'\"\(\)\[\]/&%‐-‰<>={}]{8,}')
    matches = pattern.findall(text)
    if matches:
        return [f"連續非字母堆 × {len(matches)}: 例「{matches[0][:30]}」"]
    return []


def check_ocr_confusion(text):
    """數字混入字母單詞中（可能 OCR 把 O→0, l→1 等錯）。"""
    issues = []
    # 字母 + 0 + 字母 (常見 OCR O→0)
    candidates = re.findall(r'[a-zA-Z]0[a-zA-Z]', text)
    if len(candidates) >= 3:
        issues.append(f"字母中嵌 `0` × {len(candidates)}: 例 {candidates[:3]}")
    # 字母 + 1 + 字母 (常見 OCR I/l → 1)
    candidates = re.findall(r'[a-zA-Z]1[a-zA-Z]', text)
    if len(candidates) >= 3:
        issues.append(f"字母中嵌 `1` × {len(candidates)}: 例 {candidates[:3]}")
    return issues


def check_table_pipes(text):
    """markdown table 行 pipe 數一致性。"""
    table_lines = [l for l in text.split('\n') if l.strip().startswith('|') and l.count('|') >= 2]
    if len(table_lines) < 3:
        return []
    pipe_counts = Counter(l.count('|') for l in table_lines)
    if len(pipe_counts) >= 3:  # 三種以上不同 pipe 數
        return [f"table pipe 數不一致: {dict(pipe_counts)}"]
    return []


def check_residual_hyphen(text):
    """行末 hyphen 沒有 rejoin。只算拉丁/希臘字母兩側的，排除 Devanagari/Thai/數字。"""
    matches = re.findall(r'[a-zA-Zα-ωΑ-Ωäöüßàâéèêïôûç]+-\n\s*[a-zA-Zα-ωΑ-Ωäöüßàâéèêïôûç]+', text)
    if matches:
        return [f"殘留行末連字符 × {len(matches)}: 例「{matches[0][:40]}」"]
    return []


CHECKS = [
    check_bracket_balance,
    check_replacement_char,
    check_empty_or_short,
    check_too_long,
    check_unclosed_markdown,
    check_h1_proliferation,
    check_figure_blocks,
    check_symbol_runs,
    check_ocr_confusion,
    check_table_pipes,
    check_residual_hyphen,
]


def audit_book(book_dir):
    pages_dir = book_dir / "pages"
    if not pages_dir.is_dir():
        return None

    pages = sorted(pages_dir.glob("page_*.md"))
    flagged = []  # list of (page_no, [issue, ...])
    type_counts = Counter()

    for p in pages:
        text = p.read_text(encoding="utf-8")
        all_issues = []
        for check in CHECKS:
            issues = check(text)
            all_issues.extend(issues)
            for i in issues:
                type_counts[check.__name__] += 1
        if all_issues:
            flagged.append((p.name, all_issues))

    report = [f"# Anomaly Report — {book_dir.name}\n"]
    report.append(f"- 總頁數：{len(pages)}")
    report.append(f"- 標記頁數：{len(flagged)} ({100*len(flagged)//max(len(pages),1)}%)")
    report.append(f"- 標記 / 總 = {len(flagged)} / {len(pages)}\n")
    report.append("## 按類型統計\n")
    for check_name, count in type_counts.most_common():
        short = check_name.replace("check_", "")
        report.append(f"- `{short}`: {count}")
    report.append("")
    report.append("## 逐頁明細\n")
    for page_name, issues in flagged:
        report.append(f"### {page_name}")
        for i in issues:
            report.append(f"- {i}")
        report.append("")

    out = book_dir / "anomalies.md"
    out.write_text("\n".join(report), encoding="utf-8")
    return {
        "book": book_dir.name,
        "total": len(pages),
        "flagged": len(flagged),
        "flagged_pct": 100 * len(flagged) / max(len(pages), 1),
        "type_counts": dict(type_counts),
        "report_path": str(out),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book_dir", type=Path)
    args = ap.parse_args()
    result = audit_book(args.book_dir)
    if result is None:
        print(f"No pages/ in {args.book_dir}", file=sys.stderr)
        sys.exit(1)
    print(f"{result['book']}: {result['flagged']}/{result['total']} flagged ({result['flagged_pct']:.1f}%)")
    print(f"  Report: {result['report_path']}")


if __name__ == "__main__":
    main()
