#!/usr/bin/env python3
"""
重排文字行（消除 PDF 硬換行）。

規則：
  - 空行 → 段落分隔符，保留
  - Markdown 結構行（標題/列表/表格/圖片/水平線）→ 保留
  - 含 >2 個語言標籤 [[xx]] 的行 → 圖表/字母表格，保留
  - 短行（< 25 字符，無終結標點）→ 標籤行，保留
  - 其餘：合并爲自然段落；行尾連字符→去掉連字符直接合并

用法：
  python3 reflow_text.py <file.md>           原地修改
  python3 reflow_text.py <file.md> -o <out>  輸出到另一個文件
  python3 reflow_text.py --preview <file.md> 只打印前 60 行對比
"""

import re
import sys
import argparse
from pathlib import Path


def _is_structural(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if s.startswith('#'):
        return True
    if s.startswith('!['):
        return True
    if s.startswith('|'):
        return True
    if s.startswith('>'):
        return True
    if s.startswith('```'):
        return True
    if s in ('---', '***', '___'):
        return True
    if re.match(r'^[-*+] ', s):       # 無序列表
        return True
    # Dictionary lemma entry (e.g. ***Dāyo*** a gift; ...): bold-italic at line start
    # marks an independent entry — must not be merged into prior paragraph.
    if re.match(r'^\*{3}\S', s):
        return True
    return False


def _is_chart_row(line: str) -> bool:
    """
    語言標籤密度高的行是字母表/語法表，不應被合并。
    密度 = [[tag]] 個數 / 行長度 >= 0.06（約每 17 字符一個標籤）
    散文中也可能有多個標籤，但密度遠低于圖表行。
    """
    count = len(re.findall(r'\[\[', line))
    if count < 3:
        return False
    return count / max(len(line), 1) >= 0.06


def _is_short_label(line: str) -> bool:
    """短標籤行（< 25 字符，無終結標點）：Mutes、Sibilants: 等。"""
    s = line.strip()
    return len(s) < 25 and not re.search(r'[.?!]\s*$', s)


def unwrap_paragraphs(text: str) -> str:
    # ── 第一遍：段落內合并 ────────────────────────────────────────────────────
    lines = text.split('\n')
    out   = []
    buf   = None   # 正在積累的段落文字

    def flush():
        nonlocal buf
        if buf is not None:
            out.append(buf)
            buf = None

    for line in lines:
        stripped = line.strip()

        # 空行 → 刷新緩衝，輸出空行
        if not stripped:
            flush()
            out.append('')
            continue

        # 結構行 → 刷新緩衝，原樣輸出
        if _is_structural(line) or _is_chart_row(line) or _is_short_label(line):
            flush()
            out.append(line)
            continue

        # 散文行：積累
        if buf is None:
            buf = stripped
        elif buf.endswith('-'):
            # 連字符斷行：去掉連字符，直接拼
            buf = buf[:-1] + stripped
        else:
            buf = buf + ' ' + stripped

    flush()

    # ── 第二遍：跨段落連字符合并 ──────────────────────────────────────────────
    # 如果一個段落以連字符結尾，且下一個非空段落以小寫字母（或泰文/天城文）開頭
    # → 跨段合并，去掉連字符和中間的空行
    paragraphs = '\n'.join(out).split('\n\n')
    merged = [paragraphs[0]] if paragraphs else []
    for para in paragraphs[1:]:
        prev = merged[-1] if merged else ''
        prev_stripped = prev.strip()
        next_stripped = para.strip()
        if (prev_stripped.endswith('-') and
                next_stripped and
                # 下一段以小寫字母、泰文或天城文開頭（即不是新段落起始的大寫、標題等）
                re.match(r'^[a-z฀-๿ऀ-ॿ]', next_stripped)):
            merged[-1] = prev_stripped[:-1] + next_stripped
        else:
            merged.append(para)

    # 清理多餘空行（連續多個空行 → 最多兩個）
    result = re.sub(r'\n{3,}', '\n\n', '\n\n'.join(merged))
    return result


def preview(original: str, reflowed: str, n: int = 60):
    orig_lines  = original.split('\n')
    reflow_lines = reflowed.split('\n')
    print("═" * 60)
    print("BEFORE（前）")
    print("─" * 60)
    for l in orig_lines[:n]:
        print(repr(l) if len(l) > 120 else l)
    print("═" * 60)
    print("AFTER（後）")
    print("─" * 60)
    for l in reflow_lines[:n]:
        print(repr(l) if len(l) > 120 else l)


def main():
    parser = argparse.ArgumentParser(description="消除 PDF 硬換行")
    parser.add_argument("input", help="輸入 Markdown 文件")
    parser.add_argument("-o", "--output", help="輸出文件（默認：原地修改）")
    parser.add_argument("--preview", action="store_true", help="只打印對比，不寫入")
    args = parser.parse_args()

    src  = Path(args.input)
    text = src.read_text(encoding="utf-8")
    result = unwrap_paragraphs(text)

    if args.preview:
        preview(text, result)
        return

    out_path = Path(args.output) if args.output else src
    out_path.write_text(result, encoding="utf-8")

    orig_lines   = len(text.split('\n'))
    result_lines = len(result.split('\n'))
    print(f"完成：{orig_lines} 行 → {result_lines} 行（減少 {orig_lines - result_lines} 行）")
    print(f"輸出：{out_path}")


if __name__ == "__main__":
    main()
