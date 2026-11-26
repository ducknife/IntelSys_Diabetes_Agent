"""Kết nối DeepInfra (chuẩn OpenAI): gọi LLM, tạo embedding, rerank.

Key đọc từ .env (DEEP_INFRA_KEY), không ghi trong code.
Chọn model theo số đo thật (2026-11-13, code/evaluate_retrieval.py, 20 câu hỏi):
  LLM        Qwen3-Next-80B-A3B-Instruct  xong ~1,3-1,8 s
  embedding  Qwen3-Embedding-4B           ~0,4 s, vector 2560 số   (đúng top 5: 18/20; bản 0.6B: 15/20)
  rerank     Qwen3-Reranker-4B            ~0,5 s cho 30 đoạn       (đúng top 1: 9 → 14/20)
"""
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
KEY = os.getenv("DEEP_INFRA_KEY")

client = OpenAI(base_url="https://api.deepinfra.com/v1/openai", api_key=KEY)
phien = requests.Session()  # giữ kết nối mở, gọi lần sau nhanh hơn

LLM = "Qwen/Qwen3-Next-80B-A3B-Instruct"
LLM_DU_PHONG = "Qwen/Qwen3-235B-A22B-Instruct-2507"
EMBEDDING = "Qwen/Qwen3-Embedding-4B"
SO_CHIEU = 2560  # độ dài vector của EMBEDDING
RERANK = "Qwen/Qwen3-Reranker-4B"
# Qwen3-Embedding khuyên thêm lời dẫn trước câu hỏi (không thêm vào đoạn văn)
LOI_DAN = "Instruct: Given a medical question, retrieve guideline passages that answer it\nQuery: "


def hoi_llm(cau_hoi, he_thong="Bạn là trợ lý y khoa, trả lời bằng tiếng Việt.", toi_da=600):
    """Gửi một câu hỏi, nhận về chữ. Model chính lỗi thì thử model dự phòng."""
    for model in (LLM, LLM_DU_PHONG):
        try:
            tra_loi = client.chat.completions.create(
                model=model, temperature=0, max_tokens=toi_da,
                messages=[{"role": "system", "content": he_thong},
                          {"role": "user", "content": cau_hoi}])
            return tra_loi.choices[0].message.content
        except Exception:
            if model == LLM_DU_PHONG:
                raise


def hoi_llm_stream(cau_hoi, he_thong, toi_da=600):
    """Như hoi_llm nhưng trả chữ về dần dần (stream) để giao diện hiện ngay khi LLM đang viết."""
    for ch in client.chat.completions.create(
            model=LLM, temperature=0, max_tokens=toi_da, stream=True,
            messages=[{"role": "system", "content": he_thong},
                      {"role": "user", "content": cau_hoi}]):
        if ch.choices and ch.choices[0].delta.content:
            yield ch.choices[0].delta.content


def hoi_llm_json(cau_hoi, he_thong="Chỉ trả về JSON hợp lệ, không giải thích.", toi_da=4000):
    """Gửi một câu hỏi, nhận về JSON (dict)."""
    chu = hoi_llm(cau_hoi, he_thong, toi_da)
    return json.loads(chu[chu.find("{"): chu.rfind("}") + 1])


def tao_embedding(cac_doan):
    """Biến danh sách đoạn văn thành danh sách vector (mỗi vector SO_CHIEU số)."""
    ket_qua = client.embeddings.create(model=EMBEDDING, input=cac_doan)
    return [d.embedding for d in ket_qua.data]


def embedding_cau_hoi(cau_hoi):
    """Vector của câu hỏi: thêm lời dẫn trước khi embedding."""
    return tao_embedding([LOI_DAN + cau_hoi])[0]


def rerank(cau_hoi, cac_doan):
    """Chấm mức liên quan của từng đoạn với câu hỏi (0 → 1)."""
    tra_loi = phien.post(f"https://api.deepinfra.com/v1/inference/{RERANK}",
                         headers={"Authorization": f"Bearer {KEY}"},
                         json={"queries": [cau_hoi], "documents": cac_doan}, timeout=30)
    return tra_loi.json()["scores"]
