#!/usr/bin/env python3
"""
Proofread A Sanskrit Primer_clean.md using Gemini.

Per 150-line chunk:
  - Default model: gemini-2.5-flash
  - Upgrade to gemini-2.5-pro if chunk has ⚠️ marks, >10 Devanagari chars,
    or >3 PIE reconstructed forms (*word)

Three simultaneous tasks per chunk:
  1. Symbol repair  (diplomatic – fix OCR, preserve uncertainty with [?])
  2. Transliteration normalisation (ṛ→r̥, ṝ→r̥̄, ḷ→l̥, ḹ→l̥̄, ँ→m̐, pluta→a³)
  3. Language tagging of non-English words ([[code]]word)

Outputs:
  ~/ocr/final_output/A Sanskrit Primer_proofread.md
  ~/ocr/final_output/proofread_log.md
  ~/ocr/final_output/.proofread_checkpoints/chunk_XXXX.json
"""

import json
import os
import re
import time
from pathlib import Path

# ── Load .env ─────────────────────────────────────────────────────────────────
_env = Path(__file__).parent / ".env"
if _env.exists():
    for _l in _env.read_text().splitlines():
        _l = _l.strip()
        if _l and not _l.startswith("#") and "=" in _l:
            k, v = _l.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

import google.genai as genai
from google.genai import types as gtypes

# ── Config ────────────────────────────────────────────────────────────────────
GCP_PROJECT  = os.environ.get("GCP_PROJECT", "project-89be3322-1873-4418-b5f")
GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-central1")

SRC          = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer_clean.md")
OUT          = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer_proofread.md")
LOG          = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/proofread_log.md")
CKPT_DIR     = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/.proofread_checkpoints")
CHUNK_LINES  = 150
MODEL_FLASH  = "gemini-2.5-flash"
MODEL_PRO    = "gemini-2.5-pro"
MAX_RETRIES  = 3
RETRY_SLEEP  = 10

client = genai.Client(vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION)

# ── Model selection ───────────────────────────────────────────────────────────
_DEVANAGARI = re.compile(r'[ऀ-ॿ]')
_PIE        = re.compile(r'\*[a-zA-Zāīūṛṝḷṃḥṭḍṇśṣñ]{2,}')

def choose_model(chunk: str) -> str:
    has_warn     = "⚠️" in chunk
    deva_count   = len(_DEVANAGARI.findall(chunk))
    pie_count    = len(_PIE.findall(chunk))
    if has_warn or deva_count > 10 or pie_count > 3:
        return MODEL_PRO
    return MODEL_FLASH

# ── Prompt ────────────────────────────────────────────────────────────────────
SYSTEM = """\
You are a specialist editor for Sanskrit philology with expertise in IAST transliteration,
Devanagari, and Indo-European linguistics. You will process a chunk of OCR-corrected text
from *A Sanskrit Primer* by Edward Delavan Perry (1885/1936).

Perform ALL THREE tasks simultaneously and return ONLY the corrected text — no commentary,
no code fences, no headers. Preserve all Markdown formatting, tables, and image references.

─── TASK 1: SYMBOL REPAIR (diplomatic) ───────────────────────────────────────
• Fix ⚠️…⚠️ flagged characters by examining context.
• Correct obvious OCR errors in IAST symbols (e.g. stray punctuation in Sanskrit words).
• If genuinely uncertain, remove ⚠️ markers and append ⟨?⟩ after the word.
• Never normalize or standardize; preserve the author's choices.
• Remove ⚠️ markers once resolved (keep ⟨?⟩ only where uncertain).

─── TASK 2: TRANSLITERATION SCHEME ──────────────────────────────────────────
Apply these project-specific rules:
• ṛ → r̥    ṝ → r̥̄
• ḷ → l̥    ḹ → l̥̄
• chandrabindu ँ in Devanagari → add m̐ to corresponding Latin transliteration
• Retain accent marks as-is: udātta á, anudātta a̱, svarita à
• Pluta vowel: write as a³ (or e³, i³, etc.)
• Do NOT alter Devanagari script itself.

─── TASK 3: LANGUAGE TAGGING ────────────────────────────────────────────────
Tag non-English linguistic forms with [[code]] immediately before the word/form.
Tag individual words or short phrases — not whole sentences.
English metalanguage and prose are never tagged.

Codes:
  [[sa-vedic]]  Vedic Sanskrit
  [[sa]]        Classical Sanskrit
  [[ae]]        Avestan
  [[peo]]       Old Persian
  [[ine-pro]]   PIE reconstructed form (*-prefixed)
  [[grc]]       Ancient Greek
  [[la]]        Latin
  [[got]]       Gothic
  [[hit]]       Hittite
  [[lt]]        Lithuanian
  [[txb]]       Tocharian B
  [[txa]]       Tocharian A
  [[cu]]        Old Church Slavonic
  [[goh]]       Old High German
  [[non]]       Old Norse

Rules:
• A *-prefixed reconstructed form always gets [[ine-pro]].
• Devanagari words: use [[sa]] or [[sa-vedic]] based on context.
• IAST transliterations of Sanskrit: tag with [[sa]] or [[sa-vedic]].
• Do not tag proper names of modern scholars or place names.
• Do not tag titles of modern or early-modern books in European languages (German, French, etc.).
• Do not double-tag; if already tagged, leave as-is.
"""

def proofread_chunk(chunk: str, model: str) -> str:
    prompt = (
        "Process the following text chunk according to all three tasks "
        "(symbol repair, transliteration scheme, language tagging). "
        "Return ONLY the corrected text:\n\n"
        + chunk
    )
    for attempt in range(MAX_RETRIES):
        try:
            thinking_budget = 1024 if model == MODEL_PRO else 0
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=gtypes.GenerateContentConfig(
                    system_instruction=SYSTEM,
                    temperature=0.1,
                    thinking_config=gtypes.ThinkingConfig(thinking_budget=thinking_budget),
                ),
            )
            return resp.text
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                print(f"    [warn] {e}, retry in {RETRY_SLEEP}s…", flush=True)
                time.sleep(RETRY_SLEEP)
            else:
                print(f"    [error] failed: {e}", flush=True)
                return chunk  # return original on failure

# ── Checkpoint helpers ────────────────────────────────────────────────────────
def ckpt_path(idx: int) -> Path:
    return CKPT_DIR / f"chunk_{idx:04d}.json"

def save_ckpt(idx: int, corrected: str, model: str, stats: dict):
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_path(idx).write_text(
        json.dumps({"corrected": corrected, "model": model, "stats": stats},
                   ensure_ascii=False),
        encoding="utf-8"
    )

def load_ckpt(idx: int):
    p = ckpt_path(idx)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None

# ── Stats helpers ─────────────────────────────────────────────────────────────
def diff_stats(original: str, corrected: str) -> dict:
    warn_before = original.count("⚠️") // 2
    warn_after  = corrected.count("⚠️") // 2
    lang_tags   = len(re.findall(r'\[\[(?:sa|sa-vedic|ae|peo|ine-pro|grc|la|got|hit|lt|txb|txa|cu|goh|non)\]\]', corrected))
    uncertain   = corrected.count("⟨?⟩")
    translit    = len(re.findall(r'r̥|r̥̄|l̥|l̥̄|m̐|m̥|n̥', corrected))
    return {
        "warn_resolved": warn_before - warn_after,
        "warn_remaining": warn_after,
        "lang_tags": lang_tags,
        "uncertain_kept": uncertain,
        "translit_changes": translit,
    }

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    lines = SRC.read_text(encoding="utf-8").splitlines(keepends=True)
    chunks = [lines[i:i+CHUNK_LINES] for i in range(0, len(lines), CHUNK_LINES)]
    total  = len(chunks)
    print(f"Total chunks: {total} ({CHUNK_LINES} lines each)", flush=True)

    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    log_entries = []

    for idx, chunk_lines in enumerate(chunks):
        ckpt = load_ckpt(idx)
        if ckpt:
            print(f"Chunk {idx+1}/{total} — skipping (done, model={ckpt['model']})", flush=True)
            log_entries.append((idx, ckpt["model"], ckpt["stats"]))
            continue

        chunk_text = "".join(chunk_lines)
        model      = choose_model(chunk_text)
        has_warn   = "⚠️" in chunk_text
        deva_ct    = len(_DEVANAGARI.findall(chunk_text))
        pie_ct     = len(_PIE.findall(chunk_text))

        print(
            f"Chunk {idx+1}/{total} — model={model.split('-')[-1]} "
            f"warn={'Y' if has_warn else 'N'} deva={deva_ct} pie={pie_ct}",
            flush=True
        )

        corrected = proofread_chunk(chunk_text, model)
        stats     = diff_stats(chunk_text, corrected)
        save_ckpt(idx, corrected, model, stats)
        log_entries.append((idx, model, stats))

        print(
            f"  → resolved={stats['warn_resolved']} tags={stats['lang_tags']} "
            f"translit={stats['translit_changes']} uncertain={stats['uncertain_kept']}",
            flush=True
        )

    # Assemble output
    print("\nAssembling output…", flush=True)
    parts = []
    for idx in range(total):
        ckpt = load_ckpt(idx)
        parts.append(ckpt["corrected"] if ckpt else "".join(chunks[idx]))
    OUT.write_text("".join(parts), encoding="utf-8")
    print(f"Written: {OUT}", flush=True)

    # Write log
    flash_ct = sum(1 for _, m, _ in log_entries if MODEL_FLASH in m)
    pro_ct   = sum(1 for _, m, _ in log_entries if MODEL_PRO in m)
    total_tags   = sum(s["lang_tags"]        for _, _, s in log_entries)
    total_res    = sum(s["warn_resolved"]    for _, _, s in log_entries)
    total_rem    = sum(s["warn_remaining"]   for _, _, s in log_entries)
    total_translit = sum(s["translit_changes"] for _, _, s in log_entries)
    total_uncert = sum(s["uncertain_kept"]  for _, _, s in log_entries)

    log_lines = [
        "# Proofread Log — A Sanskrit Primer\n\n",
        f"**Total chunks:** {total}  \n",
        f"**gemini-2.5-flash:** {flash_ct}  \n",
        f"**gemini-2.5-pro:** {pro_ct}  \n\n",
        "## Summary\n\n",
        f"| Metric | Count |\n|---|---|\n",
        f"| ⚠️ symbols resolved | {total_res} |\n",
        f"| ⚠️ symbols remaining | {total_rem} |\n",
        f"| Language tags added | {total_tags} |\n",
        f"| Transliteration changes (r̥/l̥/m̐) | {total_translit} |\n",
        f"| Uncertain ⟨?⟩ kept | {total_uncert} |\n\n",
        "## Per-chunk detail\n\n",
        "| Chunk | Model | Resolved | Tags | Translit | Uncertain |\n",
        "|---|---|---|---|---|---|\n",
    ]
    for idx, model, stats in log_entries:
        m = "flash" if MODEL_FLASH in model else "pro"
        log_lines.append(
            f"| {idx+1} | {m} | {stats['warn_resolved']} | "
            f"{stats['lang_tags']} | {stats['translit_changes']} | "
            f"{stats['uncertain_kept']} |\n"
        )

    LOG.write_text("".join(log_lines), encoding="utf-8")
    print(f"Log:     {LOG}", flush=True)
    print("Done.", flush=True)


if __name__ == "__main__":
    main()
