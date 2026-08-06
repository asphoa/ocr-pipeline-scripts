#!/usr/bin/env python3
"""SKT 1-5 名詞範式表「生成-對照」檢査:OCR 表格逐格 vs 規則生成的 Whitney 體例標準形。只讀。"""
import re, unicodedata

F = '/Users/asphodelus/Claude/ocr/06_completed/SKT_Thai_1-5/SKT_Thai_1-5_complete.md'
lines = open(F, encoding='utf-8').read().split('\n')

# ----- 生成器(Whitney/Taylor 體例:āi/āu,pausa 式 -s)-----
def a_masc(s):   # deva
    return {'Nom': [s+'as', s+'āu', s+'ās'], 'Acc': [s+'am', s+'āu', s+'ān'],
            'Ins': [s+'ena', s+'ābhyām', s+'āis'], 'Dat': [s+'āya', s+'ābhyām', s+'ebhyas'],
            'Abl': [s+'āt', s+'ābhyām', s+'ebhyas'], 'Gen': [s+'asya', s+'ayos', s+'ānām'],
            'Loc': [s+'e', s+'ayos', s+'eṣu'], 'Voc': [s+'a', s+'āu', s+'ās']}
def a_neut(s):   # phala
    p = a_masc(s)
    p['Nom'] = [s+'am', s+'e', s+'āni']; p['Acc'] = list(p['Nom']); p['Voc'] = [s+'a', s+'e', s+'āni']
    return p
def i_masc(s):   # agni
    return {'Nom': [s+'is', s+'ī', s+'ayas'], 'Acc': [s+'im', s+'ī', s+'īn'],
            'Ins': [s+'inā', s+'ibhyām', s+'ibhis'], 'Dat': [s+'aye', s+'ibhyām', s+'ibhyas'],
            'Abl': [s+'es', s+'ibhyām', s+'ibhyas'], 'Gen': [s+'es', s+'yos', s+'īnām'],
            'Loc': [s+'āu', s+'yos', s+'iṣu'], 'Voc': [s+'e', s+'ī', s+'ayas']}
def i_neut(s):   # vāri(詞幹 vār+i;ṇ 由 r 觸發)
    return {'Nom': [s+'i', s+'iṇī', s+'īṇi'], 'Acc': [s+'i', s+'iṇī', s+'īṇi'],
            'Ins': [s+'iṇā', s+'ibhyām', s+'ibhis'], 'Dat': [s+'iṇe', s+'ibhyām', s+'ibhyas'],
            'Abl': [s+'iṇas', s+'ibhyām', s+'ibhyas'], 'Gen': [s+'iṇas', s+'iṇos', s+'īṇām'],
            'Loc': [s+'iṇi', s+'iṇos', s+'iṣu'], 'Voc': [s+'i/'+s+'e', s+'iṇī', s+'īṇi']}
def u_masc(s):   # bhānu
    return {'Nom': [s+'us', s+'ū', s+'avas'], 'Acc': [s+'um', s+'ū', s+'ūn'],
            'Ins': [s+'unā', s+'ubhyām', s+'ubhis'], 'Dat': [s+'ave', s+'ubhyām', s+'ubhyas'],
            'Abl': [s+'os', s+'ubhyām', s+'ubhyas'], 'Gen': [s+'os', s+'vos', s+'ūnām'],
            'Loc': [s+'āu', s+'vos', s+'uṣu'], 'Voc': [s+'o', s+'ū', s+'avas']}

TABLES = [('deva(L2 三行)', 885, a_masc('dev')), ('phala(L2 三行)', 892, a_neut('phal')),
          ('deva(全表)', 1015, a_masc('dev')), ('phala(全表)', 1042, a_neut('phal')),
          ('agni', 1159, i_masc('agn')), ('vāri', 1189, i_neut('vār')),
          ('bhānu', 1298, u_masc('bhān'))]

LBL = {'nominative':'Nom','nom':'Nom','accusative':'Acc','acc':'Acc','instrumental':'Ins','ins':'Ins',
       'dative':'Dat','dat':'Dat','ablative':'Abl','abl':'Abl','genitive':'Gen','gen':'Gen',
       'locative':'Loc','loc':'Loc','vocative':'Voc','voc':'Voc'}

def norm(c):
    c = unicodedata.normalize('NFC', c.strip().lower())
    return re.sub(r'[\s\.]+', '', c)

bad = 0
for name, ln0, gold in TABLES:
    errs = []
    i = ln0 - 1
    nomrow = None
    while i < len(lines) and lines[i].startswith('|'):
        cells = [c.strip() for c in lines[i].strip('|').split('|')]
        if cells and not set(cells[0]) <= set(':- '):
            key = LBL.get(re.sub(r'[^a-z]', '', cells[0].lower()))
            if key and key in gold:
                got = cells[1:4] + [''] * (3 - len(cells[1:4]))
                if key == 'Nom': nomrow = got
                if 'same as nominative' in ' '.join(got).lower() and nomrow:
                    got = [got[0]] + nomrow[1:]   # Voc 行「Same as Nominative」按 Nom 補
                for j, (g, w) in enumerate(zip(got, gold[key])):
                    if not g: continue
                    if norm(g) not in {norm(x) for x in w.split('/')} and norm(g) != norm(w):
                        errs.append(f'    {key} 第{j+1}欄: OCR「{g}」 vs 標準「{w}」')
        i += 1
    status = '✓ 全格一致' if not errs else f'✗ {len(errs)} 格異常'
    print(f'{name:18s} {status}')
    for e in errs: print(e); bad += 1 if errs else 0

print(f'\n合計異常格:{bad}')
