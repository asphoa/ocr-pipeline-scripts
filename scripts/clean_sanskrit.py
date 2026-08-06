#!/usr/bin/env python3
"""
Clean up A Sanskrit Primer.md:
1. Remove all <figure>...</figure> blocks (OCR image artifacts)
2. Confirmed substitutions: $ → § (section refs) or ṣ, ₹ → ṛ, and other OCR char fixes
3. Mark remaining suspicious chars with ⚠️…⚠️
4. Clean up excess blank lines
"""

import re
from pathlib import Path

SRC  = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer.md")
DEST = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer_clean.md")

text = SRC.read_text(encoding="utf-8")

# ── 1. Remove <figure>…</figure> blocks (including content) ─────────────────
# Count before
fig_count = len(re.findall(r'<figure>', text))
text = re.sub(r'\n*<figure>.*?</figure>\n*', '\n\n', text, flags=re.DOTALL)
print(f"Removed {fig_count} <figure> blocks")

# ── 2. Confirmed character substitutions ─────────────────────────────────────
replacements = [
    # $ before a digit or space+digit → section sign §
    (r'\$ (\d)',  r'§ \1'),
    (r'\$(\d)',   r'§\1'),
    # Remaining $ → ṣ (the retroflex sibilant)
    (r'\$',       'ṣ'),
    # ₹ → ṛ (vocalic r)
    ('₹',         'ṛ'),
    # ş (Turkish) → ṣ
    ('ş',         'ṣ'),
    # ș (Romanian comma-below s) → ṣ
    ('ș',         'ṣ'),
    # ţ / ț (Romanian t) → ṭ (retroflex t)
    ('ţ',         'ṭ'),
    ('ț',         'ṭ'),
    # ņ (Latvian n) → ṇ (retroflex n)
    ('ņ',         'ṇ'),
    # ₴ (Ukrainian hryvnia) → ṣ
    ('₴',         'ṣ'),
    # ç / Ç → ś / Ś (old French-influenced romanization, used throughout this book)
    ('ç',         'ś'),
    ('Ç',         'Ś'),
]

sub_counts = {}
for pattern, repl in replacements:
    new_text, n = re.subn(pattern, repl, text)
    if n:
        sub_counts[pattern] = n
    text = new_text

for p, n in sub_counts.items():
    print(f"  Replaced {repr(p)} → {n}x")

# ── 3. Mark remaining suspicious characters ──────────────────────────────────
# Characters that are almost certainly wrong in a Sanskrit/English text:
# currency symbols, inverted punctuation, obscure diacritics,
# Hebrew, Arabic, CJK, unusual Greek, lone symbols

SUSPICIOUS = set([
    '¿', '¡',           # inverted punct
    '·',                # middle dot
    '€', '£', '°',      # currency / degree
    '™', '®',           # trademark
    '«', '»',           # guillemets (OK in French quotes, suspicious here)
    'ç', 'Ç',           # cedilla (OK in French, suspicious in Sanskrit context)
    'ė',                # Lithuanian e — likely ē or error
    'ů', 'ų', 'Į', 'į', 'ŕ', 'ń', 'ň', 'ķ', 'ĕ', 'ě', 'ę', 'ē',
    'å', 'æ',
    # Greek outside known contexts
    'ο', 'ι', 'κ', 'ρ', 'ς', 'ύ',
    # Hebrew
    'ו', 'ל',
    # Arabic
    'ت', 'ج',
    # CJK
    '列',
    # Other
    '◌', '•', 'ª', 'º',
    'ầ', 'ả', 'ẻ',       # Vietnamese-looking
    'Δ',
])

# Don't mark chars that appear in legitimate contexts:
# ä, ü, é, à, á, ó, ú → plausible in German/French citations (Bühler, etc.)
# ñ → legitimate IAST
# ē, ō → might be legitimate in non-IAST transliteration

marked = 0
def mark_suspicious(m):
    global marked
    c = m.group()
    marked += 1
    return f"⚠️{c}⚠️"

pattern_suspicious = '[' + re.escape(''.join(SUSPICIOUS)) + ']'
text = re.sub(pattern_suspicious, mark_suspicious, text)
print(f"Marked {marked} suspicious characters with ⚠️")

# ── 4. Clean up excess blank lines (max 2 consecutive) ───────────────────────
text = re.sub(r'\n{4,}', '\n\n\n', text)
text = text.strip() + '\n'

# ── 5. Write output ──────────────────────────────────────────────────────────
DEST.write_text(text, encoding="utf-8")
print(f"\nWritten to {DEST}")
print(f"Lines: {text.count(chr(10))}, Size: {len(text.encode())/1024:.0f} KB")
