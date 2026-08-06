#!/usr/bin/env python3
"""修 OCR 後 markdown 中 PIE 重建符號 `*` 沒 escape 的問題。

OCR 把 PIE 重建形（如 「*bhara-a-ti」）誤寫為「**bhara-a-ti*」：
- 開頭 `**` 被識別為 bold marker（實際是 italic + PIE *）
- 結尾單 `*` 被識別為 italic 結束（實際少配對）
- 結果 markdown 解析器看到「unclosed bold」

修法：`**word*` → `*\*word*`（italic + escaped PIE *）

不誤改：
- `**bold**` （正常 bold）
- `***bold-italic***`（正常 bold-italic）
- `text **bold** text`

usage:
  python3 scripts/fix_pie_markdown.py --dir <pages_dir>           # dry-run
  python3 scripts/fix_pie_markdown.py --dir <pages_dir> --apply
"""
import sys
import re
from pathlib import Path

# Pattern: 雙星開頭 + 字母/連字符序列 + 單星結尾（不是雙星，不是三星）
# 前面不能有星，後面不能有星，內容不能含星
PATTERN = re.compile(r'(?<!\*)\*\*([^\s*][^*]*?)\*(?!\*)')


def fix_text(text):
    """修一個文件的文本。返回 (new_text, n_fixed)"""
    n = 0
    def replacer(m):
        nonlocal n
        n += 1
        return f"*\\*{m.group(1)}*"
    new_text = PATTERN.sub(replacer, text)
    return new_text, n


def main():
    args = sys.argv[1:]
    if "--dir" not in args:
        print(__doc__)
        sys.exit(2)
    idx = args.index("--dir")
    pages_dir = Path(args[idx + 1])
    apply = "--apply" in args

    if not pages_dir.is_dir():
        print(f"✗ {pages_dir} 不存在")
        sys.exit(1)

    print(f"=== Fix PIE markdown in {pages_dir} {'(WRITE)' if apply else '(DRY)'} ===\n")

    total_files = 0
    total_fixes = 0
    fixed_pages = []
    for pf in sorted(pages_dir.glob("page_*.md")):
        text = pf.read_text(encoding="utf-8")
        new_text, n = fix_text(text)
        if n > 0:
            total_files += 1
            total_fixes += n
            fixed_pages.append((pf.name, n))
            if apply:
                pf.write_text(new_text, encoding="utf-8")

    print(f"標記頁: {total_files}")
    print(f"總修正: {total_fixes}")
    print()
    print("前 20 個受影響頁：")
    for name, n in fixed_pages[:20]:
        print(f"  {name}: {n} 處")
    if len(fixed_pages) > 20:
        print(f"  ... 共 {len(fixed_pages)} 頁")

    if not apply:
        print(f"\n(dry-run。加 --apply 真寫)")


if __name__ == "__main__":
    main()
