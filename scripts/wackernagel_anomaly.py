"""
Wackernagel-Debrunner AiG Gemini 輸出異常檢測
適用 Bd. I/II.1/II.2/III（論述文體）。Hauschild Register 是兩欄索引，需另一個腳本。
用法：
  .venv/bin/python scripts/wackernagel_anomaly.py --dir <gemini_output_dir>
  默認：working/Wackernagel_BandI/gemini
輸出：同目錄上一層的 anomalies.md
"""

import re
import sys
import statistics
from pathlib import Path

DEFAULT_DIR = Path.home() / "Claude/ocr/03_working/Wackernagel_BandI/gemini"

if len(sys.argv) > 1 and sys.argv[1] == "--dir":
    OUTPUT_DIR = Path(sys.argv[2])
else:
    OUTPUT_DIR = DEFAULT_DIR

REPORT = OUTPUT_DIR.parent / "anomalies.md"


# ---------- 通用檢測（從 mayrhofer_anomaly 繼承） ----------

def check_bracket_balance(text: str):
    """Wackernagel 大量用 `a) b) c) α) β) 211.` 列舉，這些是孤立的 `)` 無配對 `(`。
    扣除這些 enumeration markers 後再算平衡。
    閾値定爲 15：Batch 1-3 review 顯示 ±10 範圍多為 false positive（散文體跨段引文
    + 邊欄 N.) 標號 + 多級腳註的自然失衡）；只 flag 真正極端値。"""
    # 移除單字母 + ) 和數字 + ) 的 enumeration markers
    # negative lookbehind 含 (: 避免把詞內 *kram(i)-*、*van(i)-* 中的 i) 當 enum marker
    cleaned = re.sub(r'(?<![a-zA-Zα-ωΑ-Ω0-9(])[a-zα-ωA-Zα-ωΑ-Ω0-9]{1,3}\)', '', text)
    issues = []
    for o, c, name in [("(", ")", "圓括號"), ("[", "]", "方括號")]:
        opens, closes = cleaned.count(o), cleaned.count(c)
        diff = abs(opens - closes)
        if diff >= 15:
            issues.append(f"{name}失衡（極端）：{opens} 開 vs {closes} 閉 — 可能 OCR 丟內容")
    return issues


def check_greek_purity(text: str):
    """檢查希臘詞混入拉丁。排除：
    - Avestan 轉寫常用字符（δ θ γ ŋ 等）— 拉丁上下文合法
    - 古希臘失字母 digamma F / koppa Q — 印歐學家用 Latin F 代表 ϝ digamma
    - § 子小節編號（α β γ δ ε + Latin A/a/b/c/d/e/B/C/D/E）— Wackernagel 子小節 + Anmerkung
      例：「§ 68αδ ααA.」中的「ααA」= 子小節 α + α + Anmerkung A
    """
    issues = []
    # Bartholomae Avestan 轉寫常見的希臘字母（含 ϑ U+03D1 italic theta、χ U+03C7、φ U+03C6、ϕ U+03D5）
    avestan_chars = set('δθγŋåəɣϑχφϕ')
    # IE 重建慣例：F=digamma ϝ, Q=koppa ϟ, j=consonantal i (Schulze IE-*y), f=lowercase digamma
    archaic_greek_latin = set('FQjf')
    section_greek = set('αβγδεΑΒΓΔΕ')  # § 子小節編號用的希臘小寫/大寫
    section_latin = set('ABCDEabcde')  # 對應 Latin 子小節 + Anmerkung A
    greek_pattern = re.compile(r'[Ͱ-Ͽἀ-῿]+[a-zA-Z]+|[a-zA-Z]+[Ͱ-Ͽἀ-῿]+')
    for match in greek_pattern.finditer(text):
        token = match.group()
        if len(token) <= 2:
            continue
        latin_chars = [c for c in token if c.isascii() and c.isalpha()]
        greek_chars = [c for c in token if 'Ͱ' <= c <= 'Ͽ' or 'ἀ' <= c <= '῿']
        # 古希臘字母 F/Q 跳過
        if all(c in archaic_greek_latin for c in latin_chars):
            continue
        # Avestan 轉寫跳過
        if all(c in avestan_chars for c in greek_chars):
            continue
        # § 子小節編號跳過（短串 + 全在 section 字母表內）
        if (len(token) <= 6 and
                all(c in section_greek for c in greek_chars) and
                all(c in section_latin for c in latin_chars)):
            continue
        line_num = text[:match.start()].count('\n') + 1
        issues.append(f"L{line_num}: 希拉混雜：「{token}」")
    return issues[:5]


def check_page_marker(text: str):
    # 接受 <!-- page N -->、<!-- pdf-page N -->、<!-- PageNumber="N" -->（Azure 格式）三種
    patterns = [
        r'<!--\s*(?:pdf-)?page\s+\S+\s*-->',
        r'<!--\s*PageNumber\s*=\s*"[^"]+"\s*-->',
    ]
    if not any(re.search(p, text) for p in patterns):
        return ["缺頁碼註釋 <!-- page N --> 或 <!-- PageNumber=\"N\" -->"]
    return []


def check_unclosed_sentence(text: str):
    stripped = text.rstrip()
    if not stripped:
        return ["空頁"]
    last_char = stripped[-1]
    abnormal = '({[«„‚<'
    if last_char in abnormal:
        return [f"末尾字符可疑：「{last_char}」（可能丟內容）"]
    return []


def check_page_length(text: str, median_len: float):
    issues = []
    L = len(text)
    if L < median_len * 0.4:
        issues.append(f"頁長嚴重短：{L} 字（中位 {median_len:.0f}, -{(1-L/median_len)*100:.0f}%）")
    elif L < median_len * 0.75:
        issues.append(f"頁長偏短：{L} 字（中位 {median_len:.0f}, -{(1-L/median_len)*100:.0f}%）— 可能丟內容")
    elif L > median_len * 2.5:
        issues.append(f"頁長異常長：{L} 字（中位 {median_len:.0f}）")
    return issues


# ---------- Wackernagel-specific 新增 ----------

def check_forbidden_combining(text: str):
    """typography-faithful 檢測。
    PIE 重建慣例（Brugmann 1880s+）對 syllabic n/m/r/l 用環下，所以 U+0325 接
    n/m/r/l 在 Wackernagel 中 *合法且必要*，不報警（typography-faithful 預期行為）。
    只報：
      - U+0325 接其他 letter → ⛔ 違規（Sanskrit 應用 U+0323 dot-below）
      - U+0310 (m̐ chandrabindu) → ⚠️ Vedic nasalization 可能合法（沉默報以供確認）
    """
    issues = []
    pie_letters = set('nmrl')  # syllabic resonants
    bad_count = 0
    first_bad = None
    for i, ch in enumerate(text):
        if ch == '̥':
            prev = text[i-1] if i > 0 else ''
            if prev.lower() not in pie_letters:
                bad_count += 1
                if first_bad is None:
                    first_bad = i
    if bad_count > 0:
        ctx = text[max(0, first_bad-15):first_bad+5]
        issues.append(f"⛔ {bad_count} 個 U+0325 接非 PIE-syllabic letter（typography-faithful 違規）。首例：「…{ctx}…」")
    n0310 = text.count('̐')
    if n0310 > 0:
        idx = text.find('̐')
        ctx = text[max(0, idx-15):idx+5]
        issues.append(f"⚠️ {n0310} 個 U+0310 (m̐ chandrabindu)，Vedic nasalization 可能合法。首例：「…{ctx}…」")
    return issues


def check_header_artifact(text: str):
    """
    頁眉殘餘 detection：緊接 <!-- ... --> comment block 之後、第一個真實段落之前
    出現一個看似頁眉的短行。
    特徵：
      - 短（< 60 字）
      - 不以句末標點收尾（. ! ? : — –）
      - 不以章節標記開頭（§, 211., a), b), α), β), 1), 2)）
      - 通常是斜體後綴列表（-ura-, -uri-）或德文章節指示
    """
    # 找 comment block 結尾
    m_list = list(re.finditer(r'<!--[^>]+-->', text))
    if not m_list:
        return []
    # comment block 後第一個非空行
    after = text[m_list[-1].end():].lstrip('\n ')
    lines = after.split('\n', 2)
    first_line = lines[0].strip()
    if not first_line:
        return []
    # 啟發式：可能是頁眉
    if (len(first_line) < 60 and
            not first_line.endswith(('.', '!', '?', ':', '—', '–', '”', '"')) and
            not re.match(r'^(§|\d+[a-z]?\.|\d+\)|[abcdαβγδ]\))', first_line)):
        # 進一步：含 italic 後綴模式或章節指示語
        if re.search(r'-[a-zāīūṛḹḷḥṃṅñśṣṭḍ]+-', first_line) or \
           re.search(r'\bvor\b|\bnach\b|\bnach.*\bSibilant\b|\b[A-ZÄÖÜ][a-zäöü]+\s+(vor|nach)', first_line):
            return [f"⚠️ 疑似頁眉殘餘：「{first_line[:80]}」"]
    return []


def check_margin_line_numbers(text: str):
    """邊欄行號 5/10/15/20/... 不該出現在 markdown 正文。
    檢測：連續 2 行以上純小整數，差值為 5，範圍 [5,50]"""
    pure_int_lines = []
    for i, line in enumerate(text.split('\n')):
        s = line.strip()
        if re.fullmatch(r'\d{1,2}', s):
            n = int(s)
            if 5 <= n <= 50:
                pure_int_lines.append((i, n))
    # 找連續遞增 5 的鏈
    if len(pure_int_lines) < 2:
        return []
    for k in range(len(pure_int_lines) - 1):
        _, n1 = pure_int_lines[k]
        _, n2 = pure_int_lines[k + 1]
        if n2 - n1 == 5:
            return [f"⚠️ 邊欄行號疑似殘留：發現純整數行 {n1}/{n2}（差 5，符合邊欄行號模式）"]
    return []


def check_section_anchor(text: str):
    """§ 章節編號是 Wackernagel 學術引用 anchor。
    跳過：(1) HTML comment header 包含 §§（如 <!-- §§ 31-33 -->）— 仍是有效 anchor
         (2) 前夾頁面（< 1500 字 或 含 Vorwort/Inhalt/Einleitung/Titelseite 等關鍵字）
         (3) 章節題本身就是 § 的頁（已含 §）"""
    # 先看完整 text（含 HTML comment）是否有 § — 算合法 anchor
    if '§' in text:
        return []
    body = re.sub(r'<!--[^>]+-->', '', text)
    body = re.sub(r'```[^`]+```', '', body, flags=re.DOTALL)
    body_strip = body.strip()
    if len(body_strip) < 1500:
        return []  # 前夾或空頁，正常
    front_matter_keywords = ['Vorwort', 'Inhaltsverzeichnis', 'Einleitung',
                              'Bemerkungen zum Neudruck', 'Zur Einführung',
                              'Nachträge', 'Verzeichnis der Abkürzungen']
    if any(kw in body for kw in front_matter_keywords):
        return []
    return ["缺 § 章節編號（正文超過 1500 字但無 § 引用 anchor，且非已知前夾類型）"]


def check_pie_asterisk_relaxed(text: str):
    """PIE 喉音 h₁ h₂ h₃ 附近 80 字內找 *（Wackernagel 用 PIE 比較較少，放寬窗口）"""
    issues = []
    laryngeal_pattern = re.compile(r'h[₁₂₃]')
    for match in laryngeal_pattern.finditer(text):
        window = text[max(0, match.start()-80):match.start()]
        last_break = max(window.rfind('. '), window.rfind('; '))
        check_region = window[last_break+1:] if last_break >= 0 else window
        if '*' not in check_region:
            line_num = text[:match.start()].count('\n') + 1
            ctx = text[max(0, match.start()-25):match.end()+15]
            issues.append(f"L{line_num}: 喉音附近無 *：…{ctx}…")
    return issues[:3]


# ---------- 跨頁括號補償 ----------

def get_bracket_imbalance(text: str):
    return (text.count('(') - text.count(')'), text.count('[') - text.count(']'))


# ---------- 主檢測 ----------

def analyze_page(text: str, median_len: float, neighbor_compensates: bool):
    all_issues = []
    detectors = [
        ("禁用組合符", check_forbidden_combining, []),
        ("頁眉殘餘", check_header_artifact, []),
        ("邊欄行號殘留", check_margin_line_numbers, []),
        ("§ anchor 缺失", check_section_anchor, []),
        ("希拉混雜", check_greek_purity, []),
        ("頁碼註釋", check_page_marker, []),
        ("末尾截斷", check_unclosed_sentence, []),
        ("PIE 星號", check_pie_asterisk_relaxed, []),
        ("頁長異常", check_page_length, [median_len]),
    ]
    for name, func, args in detectors:
        try:
            for issue in func(text, *args):
                all_issues.append((name, issue))
        except Exception as e:
            all_issues.append(("檢測錯誤", f"{name}: {e}"))
    if not neighbor_compensates:
        for issue in check_bracket_balance(text):
            all_issues.append(("括號平衡", issue))
    return all_issues


def main():
    files = sorted(OUTPUT_DIR.glob("page_*.md"))
    if not files:
        print(f"無文件可掃：{OUTPUT_DIR}")
        return

    print(f"掃描 {len(files)} 頁...")

    lengths = [len(f.read_text(encoding="utf-8")) for f in files]
    median_len = statistics.median(lengths)
    print(f"頁長中位數：{median_len:.0f} 字")

    page_data = {}
    for f in files:
        page_num = int(f.stem.split("_")[1])
        text = f.read_text(encoding="utf-8")
        paren_d, _ = get_bracket_imbalance(text)
        page_data[page_num] = (f, text, paren_d)

    flagged = {}
    for page_num, (f, text, paren_d) in page_data.items():
        neighbor_compensates = False
        if abs(paren_d) == 1:
            for adj in (page_num + 1, page_num - 1):
                if adj in page_data and page_data[adj][2] == -paren_d:
                    neighbor_compensates = True
                    break
        issues = analyze_page(text, median_len, neighbor_compensates)
        if issues:
            flagged[page_num] = issues

    # 按嚴重度排序：含 ⛔ 的優先，再按異常數
    def severity_key(item):
        page, issues = item
        critical = sum(1 for _, msg in issues if '⛔' in msg)
        return (-critical, -len(issues), page)

    sorted_pages = sorted(flagged.items(), key=severity_key)

    lines = [
        "# Wackernagel — Gemini 輸出異常檢測報告",
        "",
        f"- 掃描目錄：{OUTPUT_DIR}",
        f"- 總頁數：{len(files)}",
        f"- 標記頁數：{len(flagged)}（{100*len(flagged)/len(files):.1f}%）",
        f"- 頁長中位數：{median_len:.0f} 字",
        "",
        "排序：含 ⛔（typography-faithful 違規）的頁優先，再按異常數遞減。",
        "",
        "## 標記頁明細",
        "",
    ]
    for page_num, issues in sorted_pages:
        critical = sum(1 for _, msg in issues if '⛔' in msg)
        marker = " ⛔ CRITICAL" if critical else ""
        lines.append(f"### Page {page_num}（{len(issues)} 個異常{marker}）")
        lines.append("")
        for name, issue in issues:
            lines.append(f"- **{name}**：{issue}")
        lines.append("")

    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n報告寫入：{REPORT}")
    print(f"標記 {len(flagged)}/{len(files)} 頁需覆核")
    crit_count = sum(1 for _, issues in flagged.items() if any('⛔' in msg for _, msg in issues))
    if crit_count:
        print(f"⛔ 其中 {crit_count} 頁含 typography-faithful 違規")


if __name__ == "__main__":
    main()
