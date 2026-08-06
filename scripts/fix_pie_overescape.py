#!/usr/bin/env python3
"""清理 W2 fix_pie_markdown 過度 escape 引入的 `*\\*\\*\\*word***` 模式。

原始 OCR `***word***` (bold-italic) 被 W2 識別為 PIE markdown 並 escape，
但實際是 italic + bold-italic 包圍 → 結果變成 `*\\*\\*\\*word***`（多 2 個 escape）。

修法：`*\\*\\*\\*<word>***` → `*\\*<word>*`（italic + PIE * + word + italic）

usage:
  python3 scripts/fix_pie_overescape.py --dir <pages_dir>
  python3 scripts/fix_pie_overescape.py --dir <pages_dir> --apply
"""
import sys
import re
from pathlib import Path

# Pattern: *\*\*\*<word>*** 或 *\*\*\*<word>*\*\*
# 開頭：星 + 三個 escaped 星 (共 4 個 char-level "*")
# word：非 * 非空白
# 結尾：三個星（可能後一個是 escaped）
# Pattern 1: `*\*\*\*<word>***` (4-open / 3-close)
PATTERN1 = re.compile(r'\*\\\*\\\*\\\*([^\s*\\][^*\\]*?)(?:\*\*\*|\*\\\*\\\*)')

# Pattern 2: `***<word>*\*\*` (3-open / 3-close over-escaped)
PATTERN2 = re.compile(r'\*\*\*([^\s*\\][^*\\]*?)\*\\\*\\\*')

# Pattern 3: `*\*\*<word>**` (3-open over-escaped / 2-close mismatched) → `*\*<word>*`
PATTERN3 = re.compile(r'\*\\\*\\\*([^\s*\\][^*\\]*?)\*\*')


def fix_text(text):
    n = 0
    def replacer1(m):
        nonlocal n
        n += 1
        return f"*\\*{m.group(1)}*"
    def replacer2(m):
        nonlocal n
        n += 1
        return f"***{m.group(1)}***"
    def replacer3(m):
        nonlocal n
        n += 1
        return f"*\\*{m.group(1)}*"
    text = PATTERN1.sub(replacer1, text)
    text = PATTERN2.sub(replacer2, text)
    text = PATTERN3.sub(replacer3, text)
    return text, n


def main():
    args = sys.argv[1:]
    if "--dir" not in args:
        print(__doc__)
        sys.exit(2)
    idx = args.index("--dir")
    pages_dir = Path(args[idx + 1])
    apply = "--apply" in args

    print(f"=== Fix PIE over-escape in {pages_dir} {'(WRITE)' if apply else '(DRY)'} ===\n")

    total_files = 0
    total_fixes = 0
    for pf in sorted(pages_dir.glob("page_*.md")):
        text = pf.read_text(encoding="utf-8")
        new_text, n = fix_text(text)
        if n > 0:
            total_files += 1
            total_fixes += n
            if apply:
                pf.write_text(new_text, encoding="utf-8")
            print(f"  {pf.name}: {n} 處")

    print(f"\n標記頁: {total_files} / 總修正: {total_fixes}")
    if not apply:
        print("(dry-run。加 --apply 真寫)")


if __name__ == "__main__":
    main()
