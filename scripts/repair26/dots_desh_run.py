import os, glob, json, time, subprocess, sys, traceback

os.environ["HF_HUB_DISABLE_XET"] = "1"  # 避免 Kaggle 上 xet 下載卡死

def sh(cmd):
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=False)

# --- 依賴 ---
sh(f"{sys.executable} -m pip install -q qwen_vl_utils accelerate")

import torch
print("torch", torch.__version__, "cuda?", torch.cuda.is_available(),
      torch.cuda.get_device_name(0) if torch.cuda.is_available() else "", flush=True)

# P100 保險絲(手冊模板第 1 條)
if torch.cuda.is_available() and "P100" in torch.cuda.get_device_name(0):
    print("拿到 P100,早退重試", flush=True)
    raise SystemExit(0)

from huggingface_hub import snapshot_download
MODEL_DIR = "/kaggle/temp/DotsOCR"   # 目錄名不能帶點;temp 不入輸出,免得拉回 6G 權重
print("下載 dots.ocr 權重(約 6G)...", flush=True)
snapshot_download("rednote-hilab/dots.ocr", local_dir=MODEL_DIR)
print("下載完成:", os.listdir(MODEL_DIR), flush=True)

from transformers import AutoModelForCausalLM, AutoProcessor
from qwen_vl_utils import process_vision_info

# dots 視覺塔內部把輸入轉 bfloat16(T4 上 torch2.10 報 bf16 supported),
# fp16 權重會 dtype 失配 → 整模型 bf16 載入(2026-06-12 v2 實證)
t0 = time.time()
model = AutoModelForCausalLM.from_pretrained(
    MODEL_DIR, dtype=torch.bfloat16, device_map={"": 0},   # 單卡:雙卡 auto 切分反而擠爆激活(v3 OOM 實證)
    attn_implementation="sdpa", trust_remote_code=True)
processor = AutoProcessor.from_pretrained(MODEL_DIR, trust_remote_code=True)
print("模型加載 %.1fs" % (time.time() - t0), flush=True)
p_dtype = next(model.parameters()).dtype
print("實際 dtype:", p_dtype, "| GPU0 已佔 %.1f GB" % (torch.cuda.memory_allocated(0)/1e9), flush=True)
if p_dtype != torch.bfloat16:          # 自定義代碼無視 dtype 參數的兜底(v4 OOM 嫌疑)
    model = model.to(torch.bfloat16)
    torch.cuda.empty_cache()
    print("強制轉 bf16 後 GPU0 佔 %.1f GB" % (torch.cuda.memory_allocated(0)/1e9), flush=True)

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

OUT = "/kaggle/working"
sh("find /kaggle/input -maxdepth 3 | head -40")   # 診斷:看數據集實際掛載在哪
imgs = sorted(glob.glob("/kaggle/input/**/*.png", recursive=True))
print("images:", imgs, flush=True)

for ip in imgs:
    name = os.path.splitext(os.path.basename(ip))[0]
    try:
        torch.cuda.empty_cache()
        messages = [{"role": "user", "content": [
            {"type": "image", "image": ip, "max_pixels": 1280 * 28 * 28},  # ~1.0M px(v4 的 1.6M 仍緊)
            {"type": "text", "text": PROMPT}]}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = processor(text=[text], images=image_inputs, videos=video_inputs,
                           padding=True, return_tensors="pt").to("cuda")
        for k in list(inputs.keys()):           # 原地轉 dtype,保住 BatchFeature(v5 教訓:dict 推導丟 .input_ids 屬性)
            if torch.is_floating_point(inputs[k]):
                inputs[k] = inputs[k].to(model.dtype)
        t = time.time()
        gen = model.generate(**inputs, max_new_tokens=8192, do_sample=False)
        dt = time.time() - t
        trimmed = [o[len(i):] for i, o in zip(inputs.input_ids, gen)]
        out = processor.batch_decode(trimmed, skip_special_tokens=True,
                                     clean_up_tokenization_spaces=False)[0]
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
            f.write(out)
        print("dots.ocr %-12s %.1fs  len=%d" % (name, dt, len(out)), flush=True)
        print("---- 前 400 字 ----\n", out[:400], flush=True)
    except Exception:
        print("FAILED", name, flush=True)
        traceback.print_exc()
        torch.cuda.empty_cache()   # 防 OOM 級聯到後續頁

print("=== DESH_TEST_v6_DONE ===; output:", sorted(os.listdir(OUT)), flush=True)
