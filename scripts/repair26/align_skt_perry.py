#!/usr/bin/env python3
"""SKT⇄Perry 練習句對齊器 v0(SKT 1-5 卷)。只讀,輸出分歧報告。
三見証:SKT 泰文轉寫層 / SKT IAST 層 / Perry 天城體(轉 IAST)。"""
import re, sys, unicodedata
from indic_transliteration import sanscript

SKT = '/Users/asphodelus/Claude/ocr/06_completed/SKT_Thai_1-5/SKT_Thai_1-5_complete.md'
PERRY = ('/Users/asphodelus/Documents/Obsidian/Asphodelus/000_Claude/'
         '10_梵語數字化/OCR成品/_校註版/Perry_A_Sanskrit_Primer/A Sanskrit Primer_proofread.md')

ROMAN = {1:'I',2:'II',3:'III',4:'IV',5:'V'}
DEVA_DIG = str.maketrans('०१२३४५६७८९', '0123456789')

# ---------- Perry 側 ----------
perry_text = open(PERRY, encoding='utf-8').read()

def perry_exercise(n):
    """取 Exercise <roman>. 塊裏的天城體句子 {題號: IAST}"""
    rom = ROMAN[n]
    m = re.search(rf'^#+\s*Exercise {rom}\.(.*?)(?=^#+\s|\Z)', perry_text,
                  re.M | re.S)
    if not m: return {}
    block = m.group(1)
    out = {}
    # 句子 = 天城體串 + danda(s) + 天城體數字 + danda(s)
    for sent, num in re.findall(r'([ऀ-ॿ][^।॥]*?)\s*[।॥]+\s*([०-९]+)', block):
        iast = sanscript.transliterate(sent.strip(), sanscript.DEVANAGARI, sanscript.IAST)
        out[int(num.translate(DEVA_DIG))] = iast.strip()
    return out

# ---------- SKT 側 ----------
skt_text = open(SKT, encoding='utf-8').read()

def skt_exercise(n):
    """取 แบบฝึกหัดที่ n 塊裏的 {題號: (泰轉寫, IAST)}"""
    m = re.search(rf'^#*\s*แบบฝึกหัดที่\s*{n}\s*$(.*?)(?=^#+\s|\Z)', skt_text,
                  re.M | re.S)
    if not m: return {}
    block = m.group(1)
    # 按題號切
    parts = re.split(r'(?:(?<=^)|(?<=[\s]))(\d{1,2})\.\s', block)
    out = {}
    for i in range(1, len(parts) - 1, 2):
        num, body = int(parts[i]), parts[i + 1]
        body = body.split('\n\n')[0]
        thai = ' '.join(re.findall(r'[฀-๿]+', body))
        lat = ' '.join(re.findall(r"[a-zA-ZāĀīĪūŪṛṚṝṜḷḶḹṂṃḥḤśŚṣṢṭṬḍḌṇṆñÑṅṄ'’]+", body))
        if len(lat) >= 3:                      # ก 部(梵語句);純泰文題(ข 部)跳過
            out[num] = (thai.strip(), lat.strip())
    return out

# ---------- 歸一化 ----------
def clean(s):
    return re.sub(r'\s+', ' ', s.replace('[[sa]]', ' ').replace('|', ' ')).strip()

def norm(s, fold_nasal=False):
    s = unicodedata.normalize('NFC', clean(s).lower())
    s = s.replace('āi', 'ai').replace('āu', 'au')      # Taylor → 標準(僅供比對)
    s = s.replace('ṁ', 'ṃ').replace('’', "'")
    if fold_nasal:
        s = s.replace('ṃ', 'm')                        # 鼻音點折疊(1-5 卷印本慣例待印証)
    s = re.sub(r'[^a-zāīūṛṝḷḹṃḥśṣṭḍṇñṅ]', '', s)       # 只留字母
    return s

# 泰文轉寫層 → IAST(粗轉,只用於三見証投票)
TH2IAST = [('กฺษ','kṣ'),('ตฺร','tr'),('ศฺ','ś'),('ษฺ','ṣ'),('สฺ','s'),('ํ','ṃ'),('ะ','ḥ')]

import difflib, json

def best_perry(s_norm, pe):
    """在本課 Perry 句裏找最像的(抓題號錯位)"""
    best, bk = 0.0, None
    for k2, p2 in pe.items():
        r = difflib.SequenceMatcher(None, s_norm, norm(p2)).ratio()
        if r > best: best, bk = r, k2
    return bk, best

def report(n, queue):
    pe, se = perry_exercise(n), skt_exercise(n)
    nums = sorted(set(pe) | set(se))
    same = nasal = chr_ = lex = shift = 0
    lines = []
    for k in nums:
        p, s = pe.get(k), se.get(k)
        if p is None or s is None:
            lines.append(f'  {k:>2}  [單側] SKT={s and s[1]} Perry={p and clean(p)}')
            continue
        if norm(p) == norm(s[1]): same += 1; continue
        if norm(p, True) == norm(s[1], True):
            nasal += 1; continue                      # 僅鼻音點差,單獨成桶
        # 題號錯位檢測
        bk, br = best_perry(norm(s[1]), pe)
        if bk != k and br > 0.92:
            shift += 1
            lines.append(f'  {k:>2}  [錯位→Perry#{bk}] {s[1][:50]}')
            continue
        r = difflib.SequenceMatcher(None, norm(p, True), norm(s[1], True)).ratio()
        kind = 'chr' if r > 0.85 else 'lex'
        if kind == 'chr': chr_ += 1
        else: lex += 1
        lines.append(f'  {k:>2} [{kind} {r:.2f}] SKT : {s[1]}')
        lines.append(f'              Perry: {clean(p)}')
        queue.append({'ex': n, 'no': k, 'skt_thai': s[0], 'skt_iast': s[1],
                      'perry': clean(p), 'sim': round(r, 3)})
    print(f'\n===== Ex.{n}: {len(nums)} 句 | 全同 {same} | 僅鼻音 {nasal} | 錯位 {shift} | 字符級 {chr_} | 詞彙級 {lex} =====')
    print('\n'.join(lines))

queue = []
for n in range(1, 6):
    report(n, queue)
json.dump(queue, open('/tmp/claude-501/skt15_divergences.json', 'w'),
          ensure_ascii=False, indent=1)
print(f'\n##### 裁決隊列 {len(queue)} 句 → /tmp/claude-501/skt15_divergences.json #####')
