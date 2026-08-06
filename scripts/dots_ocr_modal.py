#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dots.mocr（rednote-hilab，dots.ocr-1.5 改名版，2026-03；生產用的是這個大版本，不是原始1.7B小版）
部署到 Modal，跑量計費 GPU、閒置自動縮到零。
用於 ocr-verification-pipeline Skill 的 Layer A 第二來源（全語種通用版面解析 VLM）。

沿用 Modal 官方 vLLM 部署範式(2026-08 版, modal-examples/06_gpu_and_ml/llm-serving/vllm_inference.py):
乾淨 CUDA devel 映像 + uv_pip_install vllm(不要套殼 vllm/vllm-openai Docker image，
Modal add_python 會把它自帶的 vllm 換掉，一路踩坑，詳見 260802 Handoff)。

前情提要(260613 Handoff)：「裸 transformers 跑遠端代碼」路線試過五輪，因 transformers/torch/
flash_attn 版本互相打架而放棄，當時已判定該走 vLLM docker 路線——這個腳本才是第一次真正走完它。

部署: modal deploy dots_ocr_modal.py
測試: modal run dots_ocr_modal.py（內建 local_entrypoint 會自動等 /health 就緒再送測試請求）
呼叫: 部署後的 URL 是標準 OpenAI-compatible /v1/chat/completions,用 dots_ocr_call.py 呼叫（同目錄）。

GPU 選 A100-40GB：T4(16GB)對這個大版本模型會 OOM(實測，14.5GB就爆了，那還是小版本);
若之後發現 A100-40GB 仍吃緊或想省錢降級，再依實測調整。
"""
import modal

app = modal.App("dots-ocr-server")

MODEL_NAME = "rednote-hilab/dots.ocr"  # 原始1.7B輕量版(<3GB VRAM);低價定位優先,大版本dots.mocr需要A100级GPU太貴,不用
VLLM_PORT = 8000
MINUTES = 60

vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.9.0-devel-ubuntu22.04", add_python="3.12")
    .entrypoint([])
    .uv_pip_install("vllm", "huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "VLLM_LOGGING_LEVEL": "INFO"})
)

hf_cache_vol = modal.Volume.from_name("dots-ocr-hf-cache", create_if_missing=True)
vllm_cache_vol = modal.Volume.from_name("dots-ocr-vllm-cache", create_if_missing=True)


@app.server(
    image=vllm_image,
    gpu="T4",  # Modal最便宜檔位;小版本模型<3GB VRAM,16GB T4綽綽有餘
    scaledown_window=5 * MINUTES,
    startup_timeout=10 * MINUTES,
    volumes={
        "/root/.cache/huggingface": hf_cache_vol,
        "/root/.cache/vllm": vllm_cache_vol,
    },
    port=VLLM_PORT,
    target_concurrency=4,
    unauthenticated=True,
)
class Server:
    @modal.enter()
    def start(self):
        import subprocess

        cmd = [
            "vllm", "serve", MODEL_NAME,
            "--served-model-name", "model",
            "--host", "0.0.0.0",
            "--port", str(VLLM_PORT),
            "--trust-remote-code",
            "--chat-template-content-format", "string",
            "--gpu-memory-utilization", "0.6",  # 0.9太激進,圖片視覺編碼會OOM;留空間給多模態激活值
            "--max-model-len", "8192",  # 模型預設131072上下文太長,KV cache撐不住;OCR單頁用不到這麼長
        ]
        print(*cmd)
        self.process = subprocess.Popen(cmd)

    @modal.exit()
    def stop(self):
        self.process.terminate()


@app.local_entrypoint()
async def test(content="What text is in this image?", image_path=None):
    """modal run dots_ocr_modal.py — 健康檢查+一次簡單測試請求，不用圖片測 general QA。"""
    import asyncio
    import time
    import aiohttp

    url = await Server.get_url.aio()
    print(f"testing server at {url}")

    async with aiohttp.ClientSession(base_url=url) as session:
        deadline = time.time() + 8 * MINUTES
        while time.time() < deadline:
            async with session.get("/health", timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    break
                await asyncio.sleep(2)
        else:
            raise RuntimeError("health check timed out")
        print("healthy, sending test request")

        payload = {
            "model": "model",
            "messages": [{"role": "user", "content": content}],
            "temperature": 0, "max_tokens": 500,
        }
        async with session.post("/v1/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            d = await resp.json()
            print(d["choices"][0]["message"]["content"])
