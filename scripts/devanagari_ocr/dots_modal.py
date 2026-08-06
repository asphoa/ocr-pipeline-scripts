"""dots.ocr 天城體 OCR @ Modal L4 vLLM。env BOOK 指定書名，從 Volume deva-png 讀 PNG。
先上傳：modal volume put --force deva-png /tmp/claude-501/${BOOK}_png /pages
再跑：  BOOK=xxx modal run dots_modal.py
輸出：  03_ocr_raw/$BOOK/{dots_json,pages_txt}
"""
import modal

app = modal.App("dots-deva-ocr")

vllm_image = (
    modal.Image.from_registry("vllm/vllm-openai:v0.23.0")
    .entrypoint([])
    .run_commands(
        "ln -sf $(command -v python3) /usr/bin/python",
        "python -m pip install --no-cache-dir 'openai>=1.0'",
    )
    .env({"HF_HUB_DISABLE_XET": "1"})
)
hf_cache = modal.Volume.from_name("hf-cache", create_if_missing=True)
in_vol = modal.Volume.from_name("deva-png", create_if_missing=True)

MODEL = "rednote-hilab/dots.mocr"
PROMPT = """Please output the layout information from the image, including each layout element's bbox, its category, and the corresponding text content within the bbox.

1. Bbox format: [x1, y1, x2, y2]
2. Layout Categories: ['Caption','Footnote','Formula','List-item','Page-footer','Page-header','Picture','Section-header','Table','Text','Title'].
3. Text Extraction & Formatting Rules:
    - Picture: omit text.
    - Formula: LaTeX.
    - Table: HTML.
    - Others: Markdown.
4. Constraints:
    - Output the original text from the image, no translation.
    - All layout elements must be sorted according to human reading order.
5. Final Output: a single JSON object.
"""


@app.function(gpu="L4", image=vllm_image, timeout=5400,
              volumes={"/root/.cache/huggingface": hf_cache, "/in": in_vol})
def ocr_all() -> dict:
    import subprocess, time, base64, urllib.request, urllib.error, glob, os, traceback
    PORT = 8000
    cmd = ["vllm", "serve", MODEL, "--tensor-parallel-size", "1",
           "--gpu-memory-utilization", "0.9", "--chat-template-content-format", "string",
           "--trust-remote-code", "--port", str(PORT)]
    server = subprocess.Popen(cmd)
    health = f"http://localhost:{PORT}/health"
    t0 = time.time()
    ready = False
    while time.time() - t0 < 900:
        if server.poll() is not None:
            raise RuntimeError(f"vllm serve 提前退出 rc={server.returncode}")
        try:
            with urllib.request.urlopen(health, timeout=5) as r:
                if r.status == 200:
                    ready = True
                    break
        except (urllib.error.URLError, ConnectionError, OSError):
            pass
        time.sleep(5)
    if not ready:
        server.terminate()
        raise RuntimeError("vllm 900s 未就緒")
    print("vLLM(dots) 就緒 %.0fs" % (time.time() - t0), flush=True)
    from openai import OpenAI
    client = OpenAI(base_url=f"http://localhost:{PORT}/v1", api_key="EMPTY", timeout=600)
    imgs = sorted(glob.glob("/in/pages/*.png"))
    print(f"共 {len(imgs)} 頁", flush=True)
    out = {}
    for ip in imgs:
        name = os.path.basename(ip)
        try:
            b64 = base64.b64encode(open(ip, "rb").read()).decode()
            t = time.time()
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    {"type": "text", "text": PROMPT}]}],
                max_tokens=8192, temperature=0.0)
            out[name] = resp.choices[0].message.content or ""
            print("dots %-10s %.1fs len=%d" % (name, time.time() - t, len(out[name])), flush=True)
        except Exception:
            print("FAILED", name, flush=True)
            traceback.print_exc()
            out[name] = ""
    server.terminate()
    return out


@app.local_entrypoint()
def main():
    import pathlib, os, json
    BOOK = os.environ.get("BOOK", "book")
    res = ocr_all.remote()
    base = pathlib.Path(f"/Users/asphodelus/Claude/ocr/03_ocr_raw/{BOOK}")
    (base / "dots_json").mkdir(parents=True, exist_ok=True)
    (base / "pages_txt").mkdir(parents=True, exist_ok=True)
    n = 0
    for k, v in res.items():
        stem = k.replace(".png", "")
        (base / "dots_json" / f"{stem}.dots.json").write_text(v or "")
        try:
            d = json.loads(v)
            txt = "\n".join(b.get("text", "") for b in d) if isinstance(d, list) else (v or "")
        except Exception:
            txt = v or ""
        (base / "pages_txt" / f"{stem}.txt").write_text(txt)
        if v:
            n += 1
    print(f"dots {n}/{len(res)} 非空 → {base}")
