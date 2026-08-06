#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
呼叫部署在 Modal 上的 dots.mocr（見 dots_ocr_modal.py）。
OpenAI-compatible /v1/chat/completions 端點，走 vLLM。

⚠ 冷啟動：閒置 5 分鐘後容器會關閉（省錢），下次呼叫要重新下載/載入模型，
  首次呼叫可能要等 1-3 分鐘，屬正常現象，不是掛掉；timeout 預設抓寬一點。

用法:
    python dots_ocr_call.py <image_path> [--prompt "..."]
"""
import base64
import argparse
import httpx

ENDPOINT = "https://asphoa--dots-ocr-server-server.us-east.modal.direct/v1/chat/completions"
DEFAULT_PROMPT = "Extract all text from this image exactly as printed. Output plain text only, no commentary."


def ocr(image_path, prompt=DEFAULT_PROMPT, timeout=240, cold_start_wait=300):
    """@app.server 型態的端點沒有容器在跑時直接回 503(不像舊版 @modal.web_server 會自動冷啟動等待),
    要自己輪詢重試觸發/等待 scale-up。"""
    import time
    b64 = base64.b64encode(open(image_path, "rb").read()).decode()
    body = {
        "model": "model",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}
        ]}],
        "temperature": 0,
        "max_tokens": 4000,
    }
    deadline = time.monotonic() + cold_start_wait
    last_exc = None
    while time.monotonic() < deadline:
        try:
            r = httpx.post(ENDPOINT, json=body, timeout=timeout, follow_redirects=True)
            if r.status_code == 503:
                time.sleep(5)
                continue
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except httpx.TransportError as e:
            last_exc = e
            time.sleep(5)
    raise RuntimeError(f"dots.ocr server did not become ready within {cold_start_wait}s") from last_exc


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("image_path")
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    args = ap.parse_args()
    print(ocr(args.image_path, args.prompt))
