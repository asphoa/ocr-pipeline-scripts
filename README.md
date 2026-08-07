# OCR Pipeline Scripts

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21831849.svg)](https://doi.org/10.5281/zenodo.21831849)

Scripts for a scanned-document OCR pipeline used across several Sanskrit/Buddhist/Pali
text digitization projects. Standard flow for a non-born-digital PDF:

1. **MinerU** — local layout analysis (no cloud cost) → `scripts/mineru_block_ocr.py`
   auto-detects born-digital vs scanned PDFs; scanned pages go through MinerU layout
   analysis → crop by block → Azure OCR. Born-digital PDFs skip MinerU and extract the
   text layer directly.
2. **Cross-collation** — dual-source OCR (primary engine + a second independent engine)
   diffed deterministically, then a language model reads through for coherence, with a
   final adjudication pass on flagged spans only (`collate_diff.py`, `collate_consensus.py`).
3. **Reflow / provenance** — page-image OCR output gets reflowed into clean running text
   with provenance tracking back to source page/block (`reflow_text.py`,
   `compute_provenance.py`, `aggregate_provenance.py`).

Book-specific scripts (`mayrhofer_*.py`, `wackernagel_*.py`, `perry_*.py`, etc.) are
included as worked examples of the pipeline applied to specific multi-volume reference
works, not general-purpose tools.

No API keys, credentials, or scanned source material are included — code only.
