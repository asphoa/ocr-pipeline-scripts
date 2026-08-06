#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ByT5 梵語語法分析（chronbmm/sanskrit5-multitask，2.33GB）部署到 Modal，T4（模型很小，用不到更大的卡）。
用於 ocr-verification-pipeline 之外的另一條管線：句意/語法分析（segmentation + lemma + morphosyntax）。

官方推理範式照抄自 github.com/dharmamitra/byt5-sanskrit-analyzers
（applications/segmentation-lemma-tagging/inf/model.py）：標準 T5ForConditionalGeneration，
用任務前綴區分模式（"SLM " = segmentation-lemma-morphosyntax 三合一，最常用）。

部署: modal deploy byt5_modal.py
呼叫: POST {url}/analyze {"texts": ["..."], "mode": "segmentation-lemma-morphosyntax"}
"""
import modal

app = modal.App("byt5-sanskrit-server")

MODEL_NAME = "chronbmm/sanskrit5-multitask"
MINUTES = 60

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch", "transformers", "fastapi[standard]", "huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)

hf_cache = modal.Volume.from_name("byt5-hf-cache", create_if_missing=True)

PREFIX = {
    "segmentation": "S ",
    "segmentation-morphosyntax": "SM ",
    "lemma": "L ",
    "lemma-morphosyntax": "LM ",
    "segmentation-lemma-morphosyntax": "SLM ",
}


@app.cls(
    image=image,
    gpu="T4",
    scaledown_window=5 * MINUTES,
    volumes={"/root/.cache/huggingface": hf_cache},
)
class ByT5Server:
    @modal.enter()
    def load(self):
        import torch
        from transformers import T5ForConditionalGeneration, AutoTokenizer

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = T5ForConditionalGeneration.from_pretrained(MODEL_NAME).to(self.device)
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

    @modal.asgi_app()
    def web(self):
        import torch
        from fastapi import FastAPI
        from pydantic import BaseModel

        web_app = FastAPI()
        outer = self

        class Req(BaseModel):
            texts: list[str]
            mode: str = "segmentation-lemma-morphosyntax"

        @web_app.get("/health")
        def health():
            return {"status": "ok"}

        @web_app.post("/analyze")
        def analyze(req: Req):
            prefix = PREFIX[req.mode]
            input_texts = [f"{prefix}{t}" for t in req.texts]
            inputs = outer.tokenizer(
                input_texts, return_tensors="pt", padding=True, truncation=True, max_length=512
            ).to(outer.model.device)
            with torch.no_grad():
                outputs = outer.model.generate(**inputs, max_length=512)
            results = outer.tokenizer.batch_decode(outputs, skip_special_tokens=True)
            return {"results": results}

        return web_app
