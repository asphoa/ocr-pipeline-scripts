#!/usr/bin/env python3
"""P0 乾跑:掃 SKT 七卷成品裏的可疑碼點(非 ASCII/IAST/泰文/天城體/常用標點),
出替換候選清單。只讀,不改任何文件。"""
import glob, unicodedata, collections, re

VOLS = sorted(glob.glob('/Users/asphodelus/Claude/ocr/06_completed/SKT_Thai_*/SKT_Thai_*_complete.md'))

IAST = set('āĀīĪūŪṛṚṝṜḷḶḹḸṃṂḥḤśŚṣṢṭṬḍḌṇṆñÑṅṄ')
OK_PUNCT = set('§×–—―‘’“”…·†‡°′″¦‖√✓✔☑¬­ ​‌‍﻿')

def ok(ch):
    cp = ord(ch)
    if cp < 0x80: return True
    if ch in IAST or ch in OK_PUNCT: return True
    if 0x0E00 <= cp <= 0x0E7F: return True      # Thai
    if 0x0900 <= cp <= 0x097F: return True      # Devanagari
    if 0x1E00 <= cp <= 0x1EFF and ch in IAST: return True
    return False

grand = collections.Counter()
for v in VOLS:
    name = re.search(r'SKT_Thai_[\d-]+', v).group(0)
    text = open(v, encoding='utf-8').read()
    bad = collections.Counter(ch for ch in text if not ok(ch))
    print(f'\n=== {name}  可疑碼點 {sum(bad.values())} 處 / {len(bad)} 種 ===')
    for ch, n in bad.most_common(15):
        try: uname = unicodedata.name(ch)
        except ValueError: uname = '?'
        # 取一個上下文樣例
        i = text.find(ch)
        ctx = text[max(0,i-25):i+25].replace('\n',' ')
        print(f'  U+{ord(ch):04X} {ch!r} ×{n:<4} {uname[:40]:40s} …{ctx}…')
    grand.update(bad)

print(f'\n=== 全集彙總:{sum(grand.values())} 處 / {len(grand)} 種 ===')
for ch, n in grand.most_common(40):
    try: uname = unicodedata.name(ch)
    except ValueError: uname = '?'
    print(f'  U+{ord(ch):04X} {ch!r} ×{n:<5} {uname}')
