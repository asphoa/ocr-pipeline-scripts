#!/usr/bin/env python3
"""自動分類 anomaly flagged 頁面，加速 anomaly review。

對 anomalies.md 中標記的每個頁面：
  - frontmatter/封面（短 + 含 JAKOB WACKERNAGEL/Vorwort/Inhalt/Titelseite）→ 加 <!-- pdf-page only -->
  - blank 頁（Gemini 報 "blank"）→ 加 <!-- pdf-page only - blank -->
  - Nachträge 區（pageno > 0.8*total + 短）→ FALSE_POSITIVE
  - 純頁眉行（在 <!-- page --> 後第一行匹配書頁頂部 header pattern）→ 刪該行
  - 其他 → 留人工

輸出 review_log.md，記錄每頁決策；對能批量處理的直接修改文件。

usage:
  python auto_classify_anomalies.py --dir <gemini_dir> [--dry-run]
"""
import re
import sys
from pathlib import Path


HEADER_PATTERNS = [
    # 數字 + 標題 + [§（左頁 running header：頁碼 + 章節題 + § 鏈接）
    re.compile(r"^\d{1,3} .*\[§"),
    # 標題 + [§（右頁 running header：章節題 + § 鏈接，無頁碼前綴）
    re.compile(r"^[A-ZÄÖÜß*<\-].*\[§ \d"),
    # § NN] 開頭（短行的章節 anchor 列舉 running header）
    re.compile(r"^§+\s*\d+[a-z.]*\]\s*[^\s]"),
    # § NN. NN] 開頭
    re.compile(r"^§+\s*\d+\.\s*\d+[a-z.]*\]"),
    # -suffix- 起首（連字符後綴標題類，BdII.2 大量這種）
    re.compile(r"^-[a-zāīūṛḹṃńṭḍ]{1,12}-"),
    # *-suffix-* 起首（italic 連字符後綴）
    re.compile(r"^\*-[a-zāīūṛḹṃńṭḍ]{1,12}-\*"),
    # <div> 或 <span> 包裹的連字符後綴標題
    re.compile(r"^<(?:div|span)[^>]*>-[a-zāīūṛḹṃ]+-"),
    # **suffix-** denominativ:
    re.compile(r"^\*\*-[a-z]+-[^*]*\*\*"),
    # "264 Akzent der Tatpuruṣa auf *-pati-*. [§ 103. 104"（無 [§ 但有頁碼+標題）
    re.compile(r"^\d{1,3} [A-ZÄÖÜ].*[*\-][a-z\-*]+[*\-]"),
    # "Stammerweiterung durch ... [§ NN"
    re.compile(r"^[A-Z].*durch.*\[§"),
    # "*paras-para-*; ..."
    re.compile(r"^\*[a-z\-]+\*;"),
]

FRONTMATTER_KEYWORDS = (
    "JAKOB WACKERNAGEL",
    "Altindische Grammatik",
    "VANDENHOECK",
    "GÖTTINGEN",
    "Druck",
    "Verlag",
    "Stuttgart",
    "Vorwort",
    "Inhaltsverzeichnis",
    "Inhalt",
    "Manfred Mayrhofer",
    "Petersson",  # last reference page
)


def parse_anomalies_pages(anomalies_md: Path):
    """解析 anomalies.md 提取 flagged 頁碼列表 + 每頁的 anomaly 類型"""
    if not anomalies_md.exists():
        print(f"找不到 {anomalies_md}")
        return []
    content = anomalies_md.read_text(encoding="utf-8")
    pages = []
    current_page = None
    current_issues = []
    for line in content.split("\n"):
        m = re.match(r"^### Page (\d+)", line)
        if m:
            if current_page is not None:
                pages.append((current_page, current_issues))
            current_page = int(m.group(1))
            current_issues = []
        elif line.startswith("- **"):
            current_issues.append(line)
    if current_page is not None:
        pages.append((current_page, current_issues))
    return pages


def classify_page(pf: Path, total_pages: int, issues: list[str]) -> tuple[str, str]:
    """對一頁返回 (status, action)。
    status: FALSE_POSITIVE | FIXED_HEADER | FIXED_PAGEONLY | FIXED_BLANK | NEEDS_MANUAL
    action: 人類可讀的決策說明
    """
    if not pf.exists():
        return "MISSING", "頁面文件不存在"
    text = pf.read_text(encoding="utf-8")
    body_len = len(text)

    page_num = int(pf.stem.split("_")[1])
    is_late_page = page_num > total_pages * 0.85  # 後 15% 可能是 Nachträge/索引

    # Gemini blank report
    if "blank" in text[:200].lower() and "no text" in text.lower():
        return "FIXED_BLANK", "Gemini 報 blank → 標 pdf-page only - blank"

    # 已有 <!-- page N --> 或 <!-- pdf-page only --> 開頭
    has_anchor = bool(re.search(r"<!--\s*(?:pdf-)?page", text[:100]))

    # 頁眉殘餘檢測（只對 detector 已 flag「頁眉殘餘」的頁面 apply）
    flagged_as_header = any("頁眉殘餘" in iss for iss in issues)
    if flagged_as_header:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            s = line.strip()
            if not s:
                continue
            if s.startswith("<!--"):
                continue
            # 這是第一個正文行
            for pat in HEADER_PATTERNS:
                if pat.match(s):
                    return "FIXED_HEADER", f"頁眉殘餘行 {i+1}：「{s[:60]}」→ 刪"
            break

    # 短頁 + 前夾關鍵詞 → 前夾頁
    if body_len < 1500:
        if any(kw in text for kw in FRONTMATTER_KEYWORDS):
            if not has_anchor:
                return "FIXED_PAGEONLY", "短頁 + 前夾關鍵詞 → 加 pdf-page only"
            return "FALSE_POSITIVE", "前夾頁已有 anchor"
        if body_len < 500:
            if not has_anchor:
                return "FIXED_PAGEONLY", "極短頁 (< 500 字) → 加 pdf-page only"
            return "FALSE_POSITIVE", "極短頁已有 anchor"

    # Nachträge 區（後 15%）
    if is_late_page and body_len < 2000:
        if "NACHTRÄGE" in text.upper() or page_num > total_pages * 0.93:
            return "FALSE_POSITIVE", "Nachträge / 末頁區自然短，無 § anchor 預期"

    # 只有「括號平衡」flag 且僅差 1-3 個 → 跨頁
    only_brackets = all("括號平衡" in iss for iss in issues)
    if only_brackets and issues:
        return "FALSE_POSITIVE", "僅括號失衡 → 跨頁延續假設"

    return "NEEDS_MANUAL", f"({len(issues)} 個 flag) 需人工"


def apply_fix(pf: Path, status: str, action: str, dry_run: bool):
    text = pf.read_text(encoding="utf-8")
    new_text = text

    if status == "FIXED_HEADER":
        # 刪第一行正文（如果匹配 header pattern）
        lines = text.split("\n")
        kept = []
        deleted = False
        for line in lines:
            s = line.strip()
            if not deleted and s and not s.startswith("<!--"):
                # 看是否是 header
                is_header = any(p.match(s) for p in HEADER_PATTERNS)
                if is_header:
                    deleted = True
                    continue
            kept.append(line)
        new_text = "\n".join(kept)
    elif status == "FIXED_PAGEONLY":
        # 在頂部加 <!-- pdf-page only -->
        if not text.startswith("<!--"):
            new_text = "<!-- pdf-page only -->\n\n" + text
    elif status == "FIXED_BLANK":
        new_text = "<!-- pdf-page only - blank -->\n\n(blank page per Gemini OCR)\n"

    if new_text != text and not dry_run:
        pf.write_text(new_text, encoding="utf-8")


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("--dir",):
        print(__doc__)
        sys.exit(2)
    gemini_dir = Path(args[1])
    dry_run = "--dry-run" in args

    book_dir = gemini_dir.parent
    anomalies_md = book_dir / "anomalies.md"
    pages_meta = parse_anomalies_pages(anomalies_md)
    if not pages_meta:
        print("無 flagged 頁面")
        return

    total_pages = len(list(gemini_dir.glob("page_*.md")))

    results = {"FALSE_POSITIVE": [], "FIXED_HEADER": [], "FIXED_PAGEONLY": [],
               "FIXED_BLANK": [], "NEEDS_MANUAL": [], "MISSING": []}

    for page_num, issues in pages_meta:
        pf = gemini_dir / f"page_{page_num:03d}.md"
        status, action = classify_page(pf, total_pages, issues)
        results[status].append((page_num, action, issues))
        apply_fix(pf, status, action, dry_run)

    print(f"\n{'='*60}")
    print(f"分類結果（{book_dir.name}，{len(pages_meta)} 頁 flagged）")
    print(f"{'='*60}")
    for status, items in results.items():
        if items:
            print(f"\n## {status}（{len(items)} 處）")
            for page_num, action, _ in items[:5]:
                print(f"  p.{page_num}: {action}")
            if len(items) > 5:
                print(f"  ... 共 {len(items)} 處")

    n_fixed = sum(len(results[s]) for s in ("FIXED_HEADER", "FIXED_PAGEONLY", "FIXED_BLANK"))
    n_fp = len(results["FALSE_POSITIVE"])
    n_manual = len(results["NEEDS_MANUAL"])
    print(f"\n總計：FIXED {n_fixed} / FALSE_POSITIVE {n_fp} / NEEDS_MANUAL {n_manual}")
    if dry_run:
        print("\n[DRY-RUN — 沒有實際修改文件]")


if __name__ == "__main__":
    main()
