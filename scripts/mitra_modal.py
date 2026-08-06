#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MITRA 梵→英翻譯（buddhist-nlp/gemma-2-mitra-it，量化 GGUF Q8_0，9.83GB）部署到 Modal，L4。
用 llama.cpp（llama-cpp-python 編 CUDA 版）讀 GGUF，不是 transformers/vLLM——量化模型的標準做法。

部署: modal deploy mitra_modal.py
呼叫: POST {url}/translate {"text": "..."}
"""
import modal

app = modal.App("mitra-translate-server")

GGUF_REPO = "mradermacher/gemma-2-mitra-it-GGUF"
GGUF_FILE = "gemma-2-mitra-it.Q8_0.gguf"
MINUTES = 60

image = (
    modal.Image.from_registry("nvidia/cuda:12.9.0-devel-ubuntu22.04", add_python="3.12")
    .entrypoint([])
    .apt_install("git", "build-essential", "cmake")
    .env({"CMAKE_ARGS": "-DGGML_CUDA=on", "FORCE_CMAKE": "1", "CC": "gcc", "CXX": "g++"})
    .pip_install("huggingface_hub[hf_transfer]", "fastapi[standard]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
    .run_commands("pip install llama-cpp-python --no-cache-dir")
)

hf_cache = modal.Volume.from_name("mitra-hf-cache", create_if_missing=True)

# 官方模型卡(huggingface.co/buddhist-nlp/gemma-2-mitra-it):不是對話格式,是純接龍模板;
# 換行要換成🔽;停止符是'#'不是標準對話結束符——之前用 create_chat_completion 套錯模板,
# 導致模型學不會在哪裡停,一路生成到 max_tokens 為止,陷入重複迴圈。


@app.cls(
    image=image,
    gpu="L4",
    scaledown_window=5 * MINUTES,
    timeout=15 * MINUTES,
    volumes={"/root/.cache/huggingface": hf_cache},
)
class MitraServer:
    @modal.enter()
    def load(self):
        from huggingface_hub import hf_hub_download
        from llama_cpp import Llama

        path = hf_hub_download(GGUF_REPO, GGUF_FILE)
        self.llm = Llama(model_path=path, n_gpu_layers=-1, n_ctx=2048, verbose=False)

    @modal.asgi_app()
    def web(self):
        from fastapi import FastAPI
        from pydantic import BaseModel

        web_app = FastAPI()
        outer = self

        class Req(BaseModel):
            text: str
            target_language: str = "English"
            max_tokens: int = 512

        @web_app.get("/health")
        def health():
            return {"status": "ok"}

        @web_app.post("/translate")
        def translate(req: Req):
            cleaned = req.text.replace("\n", "🔽").replace("\r", "")
            prompt = f"Please translate into {req.target_language}: {cleaned} 🔽 Translation::"
            out = outer.llm.create_completion(
                prompt=prompt,
                max_tokens=req.max_tokens,
                temperature=0,
                stop=["#"],
                repeat_penalty=1.1,
            )
            return {"translation": out["choices"][0]["text"].strip()}

        return web_app
