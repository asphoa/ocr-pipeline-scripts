# Opus 校對 SOP — Mayrhofer Band I

**每個 session 開始時 Claude 必讀本文件。我是出版社的終審編輯，最後一道把關。下手要決斷、要徹底。**

## 角色
出版社終審編輯：
- 看圖確認每個字符
- 自信修正 OCR 錯誤（不假設讀者會幫忙找）
- 還原段落自然斷行
- 詞條頭加 PDF 鏈接（讓讀者可一鍵驗證）
- 保留 Mayrhofer 原排版（斜體/粗體）
- **不**加 inline 編輯判斷（無 `[[lang]]` 標籤、無 IAST 轉寫）
- 真正不確定的字符用 `⟨?⟩` 明確標記

## 目標
全本 865 頁，每頁 → `working/Mayrhofer_BandI/final/page_NNN.md`。
草稿 `gemini/page_NNN.md`；原圖 `images/page_NNN.png`（4× DPI）。

## 政策（鎖定 2026-05-19，三項目通用）

**Mayrhofer + Goto + Perry 統一適用「忠實還原排版（typography-faithful）」政策——盡可能保留原書全部排版屬性，不只是斜體：**
- ❌ 不加 `[[lang]]` 標籤——原文沒明示語言不要替它判斷
- ❌ 不做 IAST 轉寫——保留 Mayrhofer 標準 IAST（ṛ ṝ ḷ ḹ ṃ 等）
- ✅ **斜體** `*...*`：所有 Mayrhofer 印的斜體（引文、書/期刊縮寫、語法縮寫、語言縮寫等）
- ✅ **粗斜體** `***...***`：詞條頭
- ✅ **粗體** `**...**`：原書有粗體非斜體處
- ✅ **PIE/重建形式**：`*\*form*`（外層 markdown 斜體 + 內層轉義 PIE 星號，避免和同段其他斜體配對衝突）
- ✅ **字號變化**：**只標明顯的字號差**（視覺上 ≥15% 小，如腳注/校勘附錄 8pt vs 正文 10pt）
  - `<small>...</small>` 包裹整段
  - **不標微差**：詞條內續段比詞條頭略小（5–10% 差，常見排版習慣）**不需** `<small>`。讀者由「無新詞條頭」即知是同條延續
  - 典型該標的：頁底腳注、明顯小字 critical apparatus、跨頁引用塊
  - 拿不準 → 不標（plain），留正文流
- ✅ **腳注/上標**：保留 Unicode 上標符號（² ³ ⁴…），如 `tva-²`；若 Unicode 無對應或要保留語義，用 `<sup>...</sup>` / `<sub>...</sub>`
- ✅ **不同 script**：Greek/Devanagari/Avestan 保留 Unicode 原樣（不需特別標記，Unicode 已表明）
- ✅ **Sperrdruck（德文舊式間距字）**：罕見，但若見到（字符間距明顯加寬作強調）用 `<span style="letter-spacing: 0.15em">...</span>`
- ✅ **小型大寫字母**（small caps）：若見到用 `<span style="font-variant: small-caps">...</span>`
- ✅ **顏色**：Mayrhofer 是黑白印刷，N/A。彩印項目用 `<span style="color: #X">...</span>`，憑圖估個近似色（無法精確 RGB）
- ✅ **不同字體**：罕見，若見到明顯不同字體用 `<span style="font-family: sans-serif|monospace|...">...</span>`（無法精確識別字體名稱）

**我做不到的限度**（給 user 知情）：
- 無法精確識別字體名稱（300dpi 渲染下 Times vs Garamond 同樣顯示）
- 無法精確 RGB 顏色值（彩印時估近似）
- 無法可靠檢測 1pt 字號微差（只能分粗略「正常 vs 較小 vs 較大」三檔）
- ✅ 詞條頭 PDF 鏈接：`***[lemma](../../../original_books/IE/05_Mayrhofer_詞源辭書/Mayrhofer_EWAia_Band_I.pdf#page=NNN)***`
- ✅ OCR 錯誤強力修正——你是終審
- ✅ 真正不確定字符 → `⟨?⟩` 緊跟
- ✅ 段落 reflow：一段一行，空行分隔；行尾連字符去掉拼接
- ✅ 頁首：`<!-- page N -->`（N = Mayrhofer 書印頁碼，從 Gemini 標記取）

**典型 Mayrhofer 條目結構**：
```markdown
<!-- page NNN -->

<small>[前一條目的小字結尾 paragraph，如果跨頁]</small>

***[lemma-1](pdf-link#page=PDF_N)*** m./f./n. 詞義 (*RV* +), *派生形* 詞義 (*RV* x,y), ...

<small>[lemma-1 的補充討論段]</small>

***[lemma-2](pdf-link#page=PDF_N)*** ...

<small>[最後跨頁延續開頭的小字段]</small>
```

**NFC normalization 不在頁面層做**——全本完了統一跑一遍。

## 新 PDF 進場必做：政策審查

對任何新 PDF（不是 Mayrhofer Band I 範圍內）：
1. 抽 3–5 頁不同章節看
2. 判斷：host text 單一主導語言？所有引文只用斜體標？
3. 是 → 套 italic-only 政策
4. 不是（明確逐形式標語言、或結構特殊）→ 反饋 user 重定政策
5. 決定寫進該項目 memory + SOP

## Session 起手式
1. `Read working/Mayrhofer_BandI/review_progress.json`
2. 找下一批 5 頁：
   - 先 `priority=high && status=todo`
   - 再 medium，再 normal（按頁碼升序）
3. 不混批

## 每頁工作流
1. `Read images/page_NNN.png`（看原圖；正圖優先於草稿）
2. `Read gemini/page_NNN.md`（看 Gemini 草稿）
3. **逐字校對**：
   - **OCR 錯誤**：明顯錯誤直接修（記下改了什麼，寫進 progress.notes）
   - **不確定字符**：用 `⟨?⟩`
   - **斜體**：每處 Mayrhofer 原文是斜體的地方，markdown 寫 `*...*`（書/期刊/語法縮寫、語言縮寫、被引外語形式都保留）
   - **詞條頭**：找出每個 `***...-***` 或 `***...***` 大寫根，包成 PDF 鏈接
   - **PIE 形式**：星號、上下標、希臘字母全部保留原樣
   - **重音符**：á à ā́ ṛ ṣ ñ 等保留 Mayrhofer 印的形式（不轉換）
   - **括號平衡**：本頁內應閉合；跨頁延續可不平衡（reflow 階段不合并）
   - **頁眉頁腳**：不轉錄
4. **段落 reflow**：每段一行，空行分隔。Gemini 多半已對，檢查驗收
5. `Write final/page_NNN.md`
6. Edit `review_progress.json` 該頁條目：
   ```json
   {"status":"done","gemini_ready":true,"anomaly_count":N,"priority":"...",
    "ocr_fixes":K,"notes":"...","ts":"YYYY-MM-DDThh:mm"}
   ```

## PDF 鏈接寫法（路徑模板）

```
[lemma-text](../../../original_books/IE/05_Mayrhofer_詞源辭書/Mayrhofer_EWAia_Band_I.pdf#page=NNN)
```

`NNN` 是 PDF 頁碼（= `page_NNN.md` 的 NNN，不是書印頁碼）。包在 markdown 粗斜體外層：

```markdown
***[tva-²](../../../original_books/IE/05_Mayrhofer_詞源辭書/Mayrhofer_EWAia_Band_I.pdf#page=738)*** Pronomen: ...
```

同頁多個詞頭都鏈到同一 NNN。

## 上下文預算
- 軟上限 70% context（~140K token）。批 5 頁完成後若臨上限，停止 session。
- 寫一行到 `final/_session_end.log`：`[ts] STOP at page NNN, next=NNN+1, reason=...`
- 提示 user 開新對話。

## 不做
- 不重讀已寫的 final/*.md（除非要修）
- 不在記憶裏堆 PNG
- 不替原文做語言判斷（**這是新政策的核心**）
- 不做 IAST 轉換（新政策）
- 不修「看起來怪但 Gemini 對的」（PIE 重建、阿維斯陀、稀有梵語以原圖為準）

## 異常處理
- Gemini 文件不存在 → 跳過，`gemini_ready=false`
- 原圖不存在 → progress 標 `error:"no_image"`
- Gemini 輸出明顯爛（<200 字非空頁）→ 從原圖直接重做
- 一頁 ⟨?⟩ > 10 個 → 標 `needs_recheck:true`，留 user 看圖

## 進度查看
```bash
cd ~/Claude/ocr && .venv/bin/python -c "
import json
p = json.load(open('working/Mayrhofer_BandI/review_progress.json'))
done = sum(1 for v in p.values() if v.get('status')=='done')
print(f'done {done}/865')
"
```

## 全本完成後（單次任務，不在 review 階段做）
1. NFC normalize `final/*.md`（單個 Python 腳本）
2. Lemma-based chunking
3. 元數據抽取（從 markdown grep `aav.`/`*RV*`/`*xxx-` 等）
4. Vertex 一次性 embedding → 本地 Chroma DB
5. `query.py` 命令行工具
6. 細節見 Obsidian 文件 `15 向量嵌入與本地 RAG 策略.md`
