#!/usr/bin/env python3
"""剝離 Gemini OCR 輸出殘留的 ```markdown ... ``` 外層 fence。

對指定目錄下所有 page_*.md：
  - 若 stripped() 後第一行 == ```markdown 或 ```、最後一行 == ```
    且文件中總共只有 2 個 fence 標記 → 剝掉這兩行
  - 否則跳過並警告（內部 code block 也含 fence 的情況需手工）

usage:
  python strip_md_fences.py --dir <pages_dir>
"""
import sys
from pathlib import Path


def strip_fence(text: str) -> tuple[str, str]:
    """嘗試剝離外層 fence。返回 (new_text, status)。

    status: 'stripped' | 'no_fence' | 'malformed'
    """
    lines = text.split("\n")
    # 找頭尾非空 fence 行
    while lines and lines[-1].strip() == "":
        lines.pop()
    if not lines:
        return text, "no_fence"

    fence_indices = [i for i, l in enumerate(lines) if l.strip().startswith("```")]
    if len(fence_indices) == 0:
        return text, "no_fence"
    if len(fence_indices) != 2:
        return text, "malformed"

    first, last = fence_indices
    # 第一個 fence 必須在頂部（前面只有空行）
    if any(lines[i].strip() != "" for i in range(0, first)):
        return text, "malformed"
    # 第二個 fence 必須在末尾
    if last != len(lines) - 1:
        return text, "malformed"
    # 第一個 fence 必須是 ```markdown 或 ```
    fc = lines[first].strip()
    if fc not in ("```", "```markdown", "```md"):
        return text, "malformed"
    # 第二個 fence 必須是 ```
    if lines[last].strip() != "```":
        return text, "malformed"

    inner = "\n".join(lines[first + 1 : last]).rstrip() + "\n"
    return inner, "stripped"


def main():
    args = sys.argv[1:]
    if len(args) < 2 or args[0] != "--dir":
        print(__doc__)
        sys.exit(2)
    pages_dir = Path(args[1])
    if not pages_dir.is_dir():
        print(f"目錄不存在：{pages_dir}")
        sys.exit(1)

    stripped, malformed, no_fence = [], [], 0
    for pf in sorted(pages_dir.glob("page_*.md")):
        text = pf.read_text(encoding="utf-8")
        if "```" not in text:
            no_fence += 1
            continue
        new_text, status = strip_fence(text)
        if status == "stripped":
            pf.write_text(new_text, encoding="utf-8")
            stripped.append(pf.name)
        elif status == "malformed":
            malformed.append(pf.name)
        else:
            no_fence += 1

    print(f"{pages_dir}")
    print(f"  ✓ 已剝 fence：{len(stripped)} 頁")
    if stripped:
        print(f"    {', '.join(stripped[:10])}{'...' if len(stripped) > 10 else ''}")
    if malformed:
        print(f"  ⚠ 不是純外層 fence（跳過手工）：{len(malformed)} 頁")
        print(f"    {', '.join(malformed)}")
    print(f"  · 無 fence 跳過：{no_fence} 頁")


if __name__ == "__main__":
    main()
