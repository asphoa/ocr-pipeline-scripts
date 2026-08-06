#!/usr/bin/env python3
"""SKT 1-5 練習句分歧 → agy(Gemini 3.1 Pro)批量初判。鏡像 gemini_review.py 調用約定。
輸出零信任:結果須過關三對抗核査才應用。"""
import json, subprocess, os, sys

RUND = os.path.expanduser('~/Claude/Spoken Sanskrit/_work/agy_rundir/')
AGY = os.path.expanduser('~/.local/bin/agy')
queue = json.load(open('/tmp/claude-501/skt15_divergences.json'))

items = '\n'.join(
    f'{i}. [Ex.{q["ex"]} #{q["no"]}] SKT-Thai-script: {q["skt_thai"][:80]} | '
    f'SKT-IAST: {q["skt_iast"]} | Perry: {q["perry"]}'
    for i, q in enumerate(queue))

prompt = f"""You are adjudicating divergences between a Thai Sanskrit textbook (SKT, a Thai adaptation of Perry's "A Sanskrit Primer", OCR output) and Perry's original (proofread OCR, mostly reliable but not perfect).

Each item has THREE witnesses of the same exercise sentence:
- SKT-Thai-script: Thai-script transliteration of the Sanskrit (independent OCR channel)
- SKT-IAST: the IAST line from SKT (OCR channel being repaired)
- Perry: Perry's Devanagari converted to IAST

Background rules:
- SKT deliberately uses Whitney-style āi/āu for ai/au; that is NOT an error.
- Nasal-dot-only differences were pre-filtered; ignore anusvāra style.
- The SKT author deliberately swaps vocabulary to match each lesson's word list (known cases: punaḥ→putraḥ, citra→kṣetra) and sometimes reorders/renumbers sentences.
- SKT OCR is known to drop diacritic consonants (ṣ ṭ ṇ) leaving gaps like "grhe u" for "gṛheṣu".
- Perry's proofread text occasionally has its own OCR errors (suspect e.g. dahāsi for dahasi) and inline annotations like "(abl.)" "(§ 123)" which are editorial, not text.

For EACH numbered item output a verdict object:
- "i": item index
- "verdict": one of "skt_ocr_error" (SKT-IAST is OCR-damaged; Perry/Thai-script show the true reading), "author_adaptation" (SKT genuinely differs from Perry by design), "perry_suspect" (Perry side is likely the corrupted one), "unclear"
- "skt_should_read": the corrected full SKT-IAST sentence as the printed book most likely reads (keep āi/āu style; null if verdict=author_adaptation and SKT-IAST is already correct)
- "reason": ONE short sentence citing the decisive witness (e.g. "Thai script ตตฺร = tatra supports SKT")
- "conf": "high"|"med"|"low"

Use the Thai-script witness actively: it usually preserves consonants the IAST channel lost.

Output ONLY a JSON array of these objects, no commentary, no markdown fence.

Items:
{items}
"""

r = subprocess.run([AGY, '--print-timeout', '300s', '--model', 'Gemini 3.1 Pro (High)',
                    '-p', prompt], cwd=RUND, capture_output=True, text=True, timeout=360)
open('/tmp/claude-501/agy_skt15_verdicts_raw.txt', 'w').write(r.stdout)
open('/tmp/claude-501/agy_skt15_verdicts_err.txt', 'w').write(r.stderr)
print('exit', r.returncode, 'stdout', len(r.stdout), 'chars')
print(r.stdout[:300])
