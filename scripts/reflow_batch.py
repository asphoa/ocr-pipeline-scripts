"""
Batch reflow: walk all raw/page_*.md in a sub-project, write reflowed/page_*.md.

Uses scripts/reflow_text.py:unwrap_paragraphs() for each page.

Usage:
  python scripts/reflow_batch.py working/thai_etymology
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from reflow_text import unwrap_paragraphs


def main():
    if len(sys.argv) < 2:
        print("Usage: reflow_batch.py <working/<subproject>>")
        sys.exit(1)
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        print(f"Not a directory: {root}")
        sys.exit(1)

    books = sorted(d for d in root.iterdir() if d.is_dir())
    total_pages = 0
    for book in books:
        raw_dir = book / "raw"
        if not raw_dir.is_dir():
            continue
        reflowed_dir = book / "reflowed"
        reflowed_dir.mkdir(exist_ok=True)
        pages = sorted(raw_dir.glob("page_*.md"))
        for p in pages:
            text = p.read_text(encoding="utf-8")
            try:
                result = unwrap_paragraphs(text)
            except Exception as e:
                print(f"  FAIL {p.name}: {e}")
                continue
            (reflowed_dir / p.name).write_text(result, encoding="utf-8")
        print(f"  {book.name[:65]}: {len(pages)} pages reflowed")
        total_pages += len(pages)
    print(f"\nDone: {total_pages} pages across {len(books)} books")


if __name__ == "__main__":
    main()
