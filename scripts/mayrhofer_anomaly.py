"""
Mayrhofer Gemini 輸出異常檢測
掃描 Gemini 轉錄產出，標記需要 Opus 覆核的高風險頁
用法：.venv/bin/python scripts/mayrhofer_anomaly.py [--dir OUTPUT_DIR]
輸出：working/Mayrhofer_BandI/anomalies.md
"""

import re
import sys
import statistics
from pathlib import Path
from collections import Counter

DEFAULT_DIR = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI/gemini"

# 設置從命令行讀
if len(sys.argv) > 1 and sys.argv[1] == "--dir":
    OUTPUT_DIR = Path(sys.argv[2])
else:
    OUTPUT_DIR = DEFAULT_DIR

REPORT = OUTPUT_DIR.parent / "anomalies.md"


# ---------- 檢測函式 ----------

def check_bracket_balance(text: str):
    """檢查 () [] 平衡。Mayrhofer 風格通常段內閉合，差 ≥1 即可疑（可能丟文字）"""
    issues = []
    for pair_open, pair_close, name in [("(", ")", "圓括號"), ("[", "]", "方括號")]:
        opens = text.count(pair_open)
        closes = text.count(pair_close)
        diff = opens - closes
        if diff != 0:
            severity = "嚴重" if abs(diff) >= 2 else "輕微"
            issues.append(f"{name}失衡（{severity}）：{opens} 開 vs {closes} 閉")
    return issues


def check_pie_asterisk(text: str):
    """檢查喉音 h₁ h₂ h₃ 周圍 50 字內是否有 *（PIE 重建形式）。
    寬鬆檢查，因爲 PIE 形式可能含括號 (h₂) 跨越 token 邊界。
    """
    issues = []
    laryngeal_pattern = re.compile(r'h[₁₂₃]')
    sentence_breaks = re.compile(r'[.;]\s')
    for match in laryngeal_pattern.finditer(text):
        # 向前看 50 字符，找 *；如果中途遇到句末標點則停
        window = text[max(0, match.start()-50):match.start()]
        # 從後往前找 * 或句末標點
        last_break = max(window.rfind('.'), window.rfind(';'))
        check_region = window[last_break+1:] if last_break >= 0 else window
        if '*' not in check_region:
            line_num = text[:match.start()].count('\n') + 1
            ctx = text[max(0, match.start()-25):match.end()+15]
            issues.append(f"L{line_num}: 喉音附近無 *：…{ctx}…")
    return issues[:5]


def check_greek_purity(text: str):
    """檢查疑似希臘詞是否混入拉丁字符。
    排除：(1) Avestan 轉寫慣用字符；(2) PIE 重建慣例 F (digamma)/Q (koppa)/j/f inside Greek
    """
    issues = []
    # Bartholomae Avestan：δ θ ϑ γ ŋ η β χ φ ϕ å ə ɣ ω
    avestan_chars = set('δθϑγŋηβχφϕåəɣω')
    # IE 重建慣例：F=digamma ϝ, Q=koppa ϟ, j=Schulze IE-*y, f=lowercase digamma, h=隸 rough/Avestan
    archaic_greek_latin = set('FQjfh')
    greek_pattern = re.compile(r'[Ͱ-Ͽἀ-῿]+[a-zA-Z]+|[a-zA-Z]+[Ͱ-Ͽἀ-῿]+')
    for match in greek_pattern.finditer(text):
        token = match.group()
        if len(token) <= 2:
            continue
        greek_chars = [c for c in token if 'Ͱ' <= c <= 'Ͽ' or 'ἀ' <= c <= '῿']
        latin_chars = [c for c in token if c.isascii() and c.isalpha()]
        # 全希臘字符在 Avestan whitelist → 跳過
        if all(c in avestan_chars for c in greek_chars):
            continue
        # 全拉丁字符在 IE archaic 慣例（F/Q/j/f/h）→ 跳過
        if all(c in archaic_greek_latin for c in latin_chars):
            continue
        line_num = text[:match.start()].count('\n') + 1
        issues.append(f"L{line_num}: 希拉混雜：「{token}」")
    return issues[:5]


def check_page_marker(text: str):
    """檢查是否有 <!-- page N --> 或 Azure 格式 <!-- PageNumber="N" --> 標記"""
    patterns = [
        r'<!--\s*(?:pdf-)?page\s+\S+\s*-->',
        r'<!--\s*PageNumber\s*=\s*"[^"]+"\s*-->',
    ]
    if not any(re.search(p, text) for p in patterns):
        return ["缺頁碼註釋 <!-- page N -->"]
    return []


def check_unclosed_sentence(text: str):
    """檢查頁面末尾是否異常截斷"""
    stripped = text.rstrip()
    if not stripped:
        return ["空頁"]
    last_char = stripped[-1]
    # 正常結尾：. ! ? : ; , – ) ] " ' 或字母（跨頁延續）
    abnormal = '({[«„‚<'
    if last_char in abnormal:
        return [f"末尾字符可疑：「{last_char}」（可能丟內容）"]
    return []


def check_suspicious_quotes(text: str):
    """檢查替代符號：°/" 混淆、*/° 混淆"""
    issues = []
    # 場景：在 Mayrhofer 約定裏，` 和 " 不應出現在連續位置
    # 找 `egn"` 這種模式（雙引號跟在拉丁字母後且後續是斜槓）
    if re.search(r'[a-zA-Z]"[/-]', text):
        issues.append("發現 letter+\"+/- 模式，可能應是 °")
    # 找 P^h 這種看起來不對的縮寫
    if re.search(r'\b[A-Z]ʰ[a-z]', text):
        issues.append("發現 P^h 模式，可能字符識別錯")
    return issues


def check_italic_balance(text: str):
    """粗略檢查 * 是否成對。允許 ° 和 PIE 形式裏的單 * """
    # 移除 ° 後計數
    # 簡化：每行 * 數應該偶數（PIE 形式 *xxx- 計爲一個 token，可能造成奇數）
    # 這個檢查太弱，先跳過，改用其他線索
    return []


def check_page_length(text: str, median_len: float):
    """檢查頁長相對中位數是否異常。Mayrhofer 各頁長度相近，5–15% 偏差也值得標記。"""
    issues = []
    L = len(text)
    if L < median_len * 0.5:
        issues.append(f"頁長嚴重短：{L} 字（中位 {median_len:.0f}, -{(1-L/median_len)*100:.0f}%）")
    elif L < median_len * 0.85:
        issues.append(f"頁長偏短：{L} 字（中位 {median_len:.0f}, -{(1-L/median_len)*100:.0f}%）— 可能丟內容")
    elif L > median_len * 2.0:
        issues.append(f"頁長異常長：{L} 字（中位 {median_len:.0f}）")
    return issues


def check_lemma_pair_symmetry(text: str):
    """檢查相鄰陰陽性詞條配對的字符結構。
    Gemini 已知錯誤：把 ***ághnyā-, aghnyá-*** f. 寫成 ***ághnya-, aghnyā́-*** f.
    （順序對調 + 加錯 macron）。檢測：移除所有 diacritic 後，
    f. 和 m. 兩組 lemma 對應位置的核心輔音骨架應一致。
    """
    import unicodedata
    def strip_diacritics(s):
        nfd = unicodedata.normalize('NFD', s)
        return ''.join(c for c in nfd if unicodedata.category(c) != 'Mn')

    issues = []
    # 允許 ***...*** 或 *...* （Gemini 對第二配對常只用單斜體）
    # 兩配對之間可能含 * （斜體引文）— 用 .*? 允許跨越
    pattern = re.compile(
        r'\*+([^*\n]+?)-,\s*([^*\n]+?)-\*+\s*(f|m|n)\..*?\*+([^*\n]+?)-,\s*([^*\n]+?)-\*+\s*(f|m|n)\.',
        re.DOTALL
    )
    for match in pattern.finditer(text):
        l1a, l1b, g1, l2a, l2b, g2 = match.groups()
        # 兩配對的第一/第二元素去 diacritic 後應該相同（同詞根不同性）
        s1a, s2a = strip_diacritics(l1a), strip_diacritics(l2a)
        s1b, s2b = strip_diacritics(l1b), strip_diacritics(l2b)
        if s1a != s2a or s1b != s2b:
            line_num = text[:match.start()].count('\n') + 1
            issues.append(f"L{line_num}: 配對骨架不一致：{l1a}-/{l1b}- ({g1}.) vs {l2a}-/{l2b}- ({g2}.)")
        # 另一檢查：f. 和 m. 兩組的第一 lemma 若 diacritic 完全相同，可疑
        # （f. 通常 -ā 結尾，m. 通常 -a 結尾，diacritic 不同）
        if l1a == l2a and g1 != g2:
            line_num = text[:match.start()].count('\n') + 1
            issues.append(f"L{line_num}: 陰陽性首詞條完全相同（可疑）：{l1a}- ({g1}.) = {l2a}- ({g2}.)")
    return issues


# ---------- 主檢測迴圈 ----------

def get_bracket_imbalance(text: str):
    """返回 (paren_diff, bracket_diff)，正值代表開多於閉"""
    return (text.count('(') - text.count(')'), text.count('[') - text.count(']'))


def analyze_page(page_num: int, text: str, median_len: float, neighbor_compensates: bool):
    all_issues = []
    for name, func, args in [
        ("PIE 星號", check_pie_asterisk, []),
        ("希拉混雜", check_greek_purity, []),
        ("頁碼註釋", check_page_marker, []),
        ("末尾截斷", check_unclosed_sentence, []),
        ("可疑替代", check_suspicious_quotes, []),
        ("詞條配對", check_lemma_pair_symmetry, []),
        ("頁長異常", check_page_length, [median_len]),
    ]:
        try:
            issues = func(text, *args)
            for issue in issues:
                all_issues.append((name, issue))
        except Exception as e:
            all_issues.append(("檢測錯誤", f"{name}: {e}"))
    # 括號檢查：如果鄰頁有相反補償，視爲跨頁正常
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

    # 第一遍：算頁長中位數
    lengths = [len(f.read_text(encoding="utf-8")) for f in files]
    median_len = statistics.median(lengths)
    print(f"頁長中位數：{median_len:.0f} 字")

    # 預計算每頁括號失衡，用於跨頁補償判斷
    page_data = {}
    for f in files:
        page_num = int(f.stem.split("_")[1])
        text = f.read_text(encoding="utf-8")
        paren_d, bracket_d = get_bracket_imbalance(text)
        page_data[page_num] = (f, text, paren_d, bracket_d)

    # 第二遍：逐頁檢測
    flagged = {}
    for page_num, (f, text, paren_d, bracket_d) in page_data.items():
        # 跨頁補償判斷：當前頁開多1，下一頁閉多1（或相反）→ 視爲跨頁正常
        neighbor_compensates = False
        if abs(paren_d) == 1:
            next_page = page_data.get(page_num + 1)
            prev_page = page_data.get(page_num - 1)
            if next_page and next_page[2] == -paren_d:
                neighbor_compensates = True
            if prev_page and prev_page[2] == -paren_d:
                neighbor_compensates = True
        issues = analyze_page(page_num, text, median_len, neighbor_compensates)
        if issues:
            flagged[page_num] = issues

    # 寫報告
    lines = [
        "# Mayrhofer Band I — Gemini 輸出異常檢測報告",
        "",
        f"- 掃描目錄：{OUTPUT_DIR}",
        f"- 總頁數：{len(files)}",
        f"- 標記頁數：{len(flagged)}（{100*len(flagged)/len(files):.1f}%）",
        f"- 頁長中位數：{median_len:.0f} 字",
        "",
        "## 標記頁明細",
        "",
    ]
    # 按異常數量排序，最嚴重在前
    sorted_pages = sorted(flagged.items(), key=lambda x: -len(x[1]))
    for page_num, issues in sorted_pages:
        lines.append(f"### Page {page_num}（{len(issues)} 個異常）")
        lines.append("")
        for name, issue in issues:
            lines.append(f"- **{name}**：{issue}")
        lines.append("")

    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n報告寫入：{REPORT}")
    print(f"標記 {len(flagged)}/{len(files)} 頁需覆核")


if __name__ == "__main__":
    main()
