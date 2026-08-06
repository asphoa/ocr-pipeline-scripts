#!/usr/bin/env python3
"""
Stage 1 of OCR pipeline v2: triage PDFs into A/B/C/T classes.

For each PDF in a folder (recursive):
  - Get page count via pdfinfo
  - Sample 10 pages at [5%, 15%, ..., 95%]
  - Render each at 200 DPI
  - Tesseract OSD → dominant script per page
  - Light Tesseract OCR → Unicode codepoint ratios
  - Classify per project-corpus-routing §1:
      A: Devanagari ≥60%
      T: Thai ≥50%
      C: Devanagari <10% and Latin ≥80%
      B: everything else (mixed)

Outputs:
  working/<book_stem>/triage.json   per book
  working/triage_report.md           aggregate table
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# Tesseract data path (Homebrew on macOS) — required for language + osd loading
TESSDATA = "/opt/homebrew/share/tessdata"
os.environ["TESSDATA_PREFIX"] = TESSDATA

# Codepoint ranges
DEVA = (0x0900, 0x097F)
THAI = (0x0E00, 0x0E7F)
LATIN_BASIC = (0x0020, 0x007E)
LATIN_EXT = (0x00A0, 0x024F)  # incl. Latin-1 Supp + Latin Extended A/B (IAST diacritics)


def run(cmd, timeout=60, capture=True):
    return subprocess.run(
        cmd,
        capture_output=capture,
        timeout=timeout,
        check=False,
    )


def get_page_count(pdf: Path) -> int:
    r = run(["pdfinfo", str(pdf)])
    m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else 0


def sample_indices(total: int, n: int = 10) -> list:
    if total <= n:
        return list(range(1, total + 1))
    return [max(1, int(total * (i + 0.5) / n)) for i in range(n)]


def render_page(pdf: Path, page: int, dpi: int, out_dir: Path):
    out_base = out_dir / f"p{page:05d}"
    r = run(
        [
            "pdftoppm", "-r", str(dpi),
            "-f", str(page), "-l", str(page),
            "-png", str(pdf), str(out_base),
        ],
        timeout=120,
    )
    if r.returncode != 0:
        return None
    pngs = list(out_dir.glob(f"p{page:05d}*.png"))
    return pngs[0] if pngs else None


def osd_script(img: Path) -> str:
    """Tesseract OSD — fast dominant-script detection."""
    r = run(
        ["tesseract", "--tessdata-dir", TESSDATA, str(img), "-", "--psm", "0"],
        timeout=30,
    )
    m = re.search(rb"Script:\s*(\w+)", r.stdout)
    return m.group(1).decode() if m else "Unknown"


def ocr_text(img: Path, langs: str = "eng+san+tha") -> str:
    """Light Tesseract pass for codepoint ratios."""
    r = run(
        [
            "tesseract", "--tessdata-dir", TESSDATA,
            str(img), "-", "-l", langs, "--psm", "6",
        ],
        timeout=90,
    )
    return r.stdout.decode(errors="ignore")


def codepoint_ratios(text: str) -> dict:
    c = {"deva": 0, "thai": 0, "latin": 0, "other": 0}
    for ch in text:
        cp = ord(ch)
        if DEVA[0] <= cp <= DEVA[1]:
            c["deva"] += 1
        elif THAI[0] <= cp <= THAI[1]:
            c["thai"] += 1
        elif LATIN_BASIC[0] <= cp <= LATIN_BASIC[1] or LATIN_EXT[0] <= cp <= LATIN_EXT[1]:
            c["latin"] += 1
        elif ch.isspace() or ch.isdigit():
            continue
        else:
            c["other"] += 1
    total = sum(c.values()) or 1
    return {k: v / total for k, v in c.items()}


def classify(deva: float, thai: float, latin: float) -> str:
    if deva >= 0.60:
        return "A"
    if thai >= 0.50:
        return "T"
    if deva < 0.10 and latin >= 0.80:
        return "C"
    return "B"


def triage_pdf(pdf: Path, dpi: int, n_samples: int, tmp_parent: Path) -> dict:
    pages = get_page_count(pdf)
    if pages == 0:
        return {"error": "could not read page count"}
    idxs = sample_indices(pages, n_samples)
    osd_scripts = []
    ratio_acc = Counter()
    n_ok = 0
    # Tesseract under macOS sandbox can't read /tmp — use a tempdir inside the project tree
    tmp_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="triage_", dir=str(tmp_parent)) as td:
        tmp = Path(td)
        for i in idxs:
            img = render_page(pdf, i, dpi, tmp)
            if not img:
                continue
            n_ok += 1
            osd_scripts.append(osd_script(img))
            r = codepoint_ratios(ocr_text(img))
            for k, v in r.items():
                ratio_acc[k] += v
    if n_ok == 0:
        return {"error": "could not render any page", "page_count": pages}
    avg = {k: ratio_acc[k] / n_ok for k in ("deva", "thai", "latin", "other")}
    cls = classify(avg["deva"], avg["thai"], avg["latin"])
    return {
        "page_count": pages,
        "sampled": idxs,
        "scripts_osd": osd_scripts,
        "ratios_avg": avg,
        "class": cls,
    }


def process_one(args_tuple):
    pdf, dpi, n_samples, tmp_parent, out_dir, skip_existing = args_tuple
    triage_json = out_dir / pdf.stem / "triage.json"
    if skip_existing and triage_json.exists():
        try:
            cached = json.loads(triage_json.read_text())
            if "error" not in cached and "ratios_avg" in cached:
                return pdf, cached, True  # True = cache hit
        except Exception:
            pass
    info = triage_pdf(pdf, dpi, n_samples, tmp_parent)
    triage_json.parent.mkdir(parents=True, exist_ok=True)
    triage_json.write_text(
        json.dumps({"pdf": str(pdf), **info}, indent=2, ensure_ascii=False)
    )
    return pdf, info, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path, help="Folder to triage (recursive)")
    ap.add_argument(
        "--out", type=Path,
        default=Path("/Users/asphodelus/Claude/ocr/03_working"),
        help="Output dir for triage.json + report",
    )
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-resume", action="store_true", help="Re-triage even if triage.json exists")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    tmp_parent = args.out / ".triage_tmp"
    pdfs = sorted(p for p in args.root.rglob("*.pdf") if p.is_file())
    print(f"Found {len(pdfs)} PDFs under {args.root}", flush=True)
    print(f"Workers: {args.workers}, DPI: {args.dpi}, samples: {args.samples}", flush=True)

    rows = []
    totals_by_class = Counter()
    pages_by_class = Counter()
    cached_count = 0

    tasks = [
        (pdf, args.dpi, args.samples, tmp_parent, args.out, not args.no_resume)
        for pdf in pdfs
    ]

    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(process_one, t): t[0] for t in tasks}
        for fut in as_completed(futures):
            pdf, info, was_cached = fut.result()
            completed += 1
            if was_cached:
                cached_count += 1
            rel = pdf.relative_to(args.root)
            tag = "(cached)" if was_cached else ""
            if completed % 10 == 0 or completed == len(pdfs):
                print(f"[{completed:4d}/{len(pdfs)}] last: {str(rel)[:60]} {tag}", flush=True)
            if "error" in info:
                rows.append((rel, "?", info.get("page_count", "?"), "?", "?", "?"))
            else:
                r = info["ratios_avg"]
                totals_by_class[info["class"]] += 1
                pages_by_class[info["class"]] += info["page_count"]
                rows.append(
                    (
                        rel,
                        info["class"],
                        info["page_count"],
                        f"{r['deva']:.0%}",
                        f"{r['thai']:.0%}",
                        f"{r['latin']:.0%}",
                    )
                )
    print(f"Cache hits: {cached_count}/{len(pdfs)}", flush=True)

    # Write aggregate report
    lines = ["# Triage Report\n\n"]
    lines.append(f"Source: `{args.root}`\n\n")
    lines.append("## Summary\n\n")
    lines.append("| Class | Books | Pages |\n|---|---|---|\n")
    for c in ("A", "B", "C", "T", "?"):
        if totals_by_class.get(c, 0):
            lines.append(f"| **{c}** | {totals_by_class[c]} | {pages_by_class[c]} |\n")
    lines.append("\n## Per-book\n\n")
    lines.append("| Class | Pages | Deva | Thai | Latin | File |\n")
    lines.append("|---|---|---|---|---|---|\n")
    for rel, cls, pages, d, t, l in sorted(rows, key=lambda x: (str(x[1]), str(x[0]))):
        lines.append(f"| {cls} | {pages} | {d} | {t} | {l} | `{rel}` |\n")
    report_path = args.out / "triage_report.md"
    report_path.write_text("".join(lines))
    print(f"\nReport: {report_path}")
    print(f"Class totals: {dict(totals_by_class)}")
    print(f"Page totals:  {dict(pages_by_class)}")


if __name__ == "__main__":
    main()
