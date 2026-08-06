"""Mayrhofer EWAia Band I — 批次 3 修復腳本

修 10 處 combining-mark OCR 錯誤。
- A 類（6 處）：刪冗餘 U+0301
- B 類（1 處）：t (U+0074) + U+0301 → ṭ (U+1E6D)
- C 類（2 處）：刪冗餘 U+0307
- D 類（1 處）：j + U+0301 + i → j + u（同 token 雙錯：冗餘 acute + i 該為 u）

執行邏輯：
1. 先全部 sanity check（讀文件，驗證 idx 處 codepoint 序列跟預期完全一致）
2. 任一處對不上 → abort，不寫任何文件
3. 全部對上 → 寫回，打印 before/after

支持 --dry-run：只做 sanity check，不寫回。
"""
import argparse
import sys
from pathlib import Path

BASE = Path("/Users/asphodelus/Claude/ocr/03_working/Mayrhofer_BandI/final")

# 每條：(file, idx, expected_seq, replacement, category, note)
# idx 是 expected_seq 的起始位置（0-based）
FIXES = [
    # A 類 — 刪冗餘 U+0301，base 字符不變
    ("page_328.md", 1969, "ǵ́", "ǵ", "A", "ǵ + U+0301 → ǵ"),
    ("page_328.md", 2119, "ǵ́", "ǵ", "A", "ǵ + U+0301 → ǵ"),
    ("page_328.md", 2245, "ǵ́", "ǵ", "A", "ǵ + U+0301 → ǵ"),
    ("page_741.md",   41, "ć́", "ć", "A", "ć + U+0301 → ć"),
    ("page_707.md",  398, "ć́", "ć", "A", "ć + U+0301 → ć (用戶 PDF 對照更正)"),
    ("page_707.md", 1283, "ć́", "ć", "A", "ć + U+0301 → ć (用戶 PDF 對照更正)"),
    # B 類 — 換 base + 刪 U+0301
    ("page_823.md",  427, "t́", "ṭ", "B", "t + U+0301 → ṭ (retroflex)"),
    # C 類 — 刪冗餘 U+0307
    ("page_217.md", 1616, "ę̇", "ę", "C", "ę + U+0307 → ę"),
    ("page_250.md", 1601, "i̇", "i", "C", "i + U+0307 → i"),
    # D 類 — 同 token 雙錯：刪冗餘 U+0301 + base 字符 i→u
    # 書上 *juhū́-* (j-u-h-ū-with-acute)，OCR 成 *j́ihū́-*
    ("page_646.md", 1701, "j́i", "ju", "D",
     "j + U+0301 + i → j + u (PIE 重建 *juhū́- 的雙錯 token)"),
]


def codepoint_seq(s: str) -> str:
    return " ".join(f"U+{ord(c):04X}" for c in s)


def sanity_check(file_contents: dict[str, str]) -> list[tuple]:
    """返回每個 fix 的 (ok, file, idx, found_seq, expected_seq, replacement, category, note)"""
    results = []
    for fname, idx, expected, repl, cat, note in FIXES:
        content = file_contents[fname]
        found = content[idx:idx + len(expected)]
        ok = (found == expected)
        results.append((ok, fname, idx, found, expected, repl, cat, note))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只做 sanity check，不寫回")
    args = ap.parse_args()

    # 收集所有要動的文件，一次讀進來
    files_needed = sorted(set(f[0] for f in FIXES))
    file_contents = {}
    for fname in files_needed:
        p = BASE / fname
        if not p.exists():
            print(f"FATAL: file not found: {p}", file=sys.stderr)
            sys.exit(2)
        file_contents[fname] = p.read_text(encoding="utf-8")

    # Step 1: sanity check 全部 9 處
    print(f"=== Sanity check ({len(FIXES)} 處) ===\n")
    results = sanity_check(file_contents)
    all_ok = True
    for ok, fname, idx, found, expected, repl, cat, note in results:
        status = "OK " if ok else "FAIL"
        print(f"[{status}] {cat} {fname} @ idx {idx}")
        print(f"       expected: {codepoint_seq(expected)}  ({expected!r})")
        print(f"       found   : {codepoint_seq(found)}  ({found!r})")
        print(f"       repl    : {codepoint_seq(repl)}  ({repl!r})")
        print(f"       note    : {note}")
        # 額外打印前後上下文 20 字符
        ctx_s = max(0, idx - 20)
        ctx_e = min(len(file_contents[fname]), idx + len(expected) + 20)
        ctx = file_contents[fname][ctx_s:ctx_e]
        print(f"       context : ...{ctx!r}...")
        print()
        if not ok:
            all_ok = False

    if not all_ok:
        print("=== ABORT: 至少一處 sanity check 失敗，不寫任何文件 ===", file=sys.stderr)
        sys.exit(1)

    print(f"=== Sanity check 全部通過（{len(FIXES)}/{len(FIXES)}）===\n")

    if args.dry_run:
        print("=== Dry-run 模式：未寫文件，等待批准 ===")
        return

    # Step 2: 全部應用（按 codepoint 操作，從每個文件後往前替換以保 idx 穩定）
    # 但因為我們 sanity check 用的是原始 idx，且每個文件可能有多處 fix，
    # 應用時需要按文件分組、按 idx 倒序應用，這樣前面的 idx 不會被位移影響。
    by_file: dict[str, list] = {}
    for fname, idx, expected, repl, cat, note in FIXES:
        by_file.setdefault(fname, []).append((idx, expected, repl, cat, note))

    print("=== 應用替換 ===\n")
    for fname, items in by_file.items():
        content = file_contents[fname]
        # 倒序：先改 idx 大的，避免位移影響後面（其實這裏前面的）的 idx
        items_sorted = sorted(items, key=lambda x: -x[0])
        for idx, expected, repl, cat, note in items_sorted:
            # 再次驗證（極致謹慎）
            if content[idx:idx + len(expected)] != expected:
                print(f"FATAL: 應用時 idx {idx} 對不上（應在 sanity check 截獲）", file=sys.stderr)
                sys.exit(3)
            content = content[:idx] + repl + content[idx + len(expected):]
            print(f"[APPLIED] {cat} {fname} @ idx {idx}: "
                  f"{codepoint_seq(expected)} → {codepoint_seq(repl)}")
        # 寫回
        p = BASE / fname
        p.write_text(content, encoding="utf-8")
        print(f"  └─ 寫回 {p}")
        print()

    print(f"=== 完成：{len(FIXES)} 處全部寫回 ===")


if __name__ == "__main__":
    main()
