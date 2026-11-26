"""Nhánh KG, bước 3a: đặt tên tiếng Việt cho các nút Khuyến nghị (đang chỉ có mã).

Gọi LLM một lần, ghi ra data/knowledge/recommendation_names.csv (cùng định dạng vi_aliases.csv)
để người duyệt đọc lại; build_knowledge_graph.py sẽ đọc tệp này.

Chạy:  python code/name_recommendations.py
"""
import csv
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.llm_client import LLM, hoi_llm_json

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"

# 1. Gom mỗi khuyến nghị kèm các câu diễn giải của luật có dính tới nó
luat = yaml.safe_load(open(THU_MUC / "rules.yaml", encoding="utf-8"))["rules"]
khuyen_nghi = {}
for r in luat:
    for dau in (r["from"], r["to"]):
        if dau["label"] == "Recommendation":
            dien_giai = r.get("reason_vi") or r.get("text_vi") or r.get("note_vi") or r["quote"]
            khuyen_nghi.setdefault(dau["id"], []).append(dien_giai)

# 2. Gọi LLM một lần cho tất cả
cau_hoi = f"""Dưới đây là các khuyến nghị y khoa về đái tháo đường, mỗi cái có mã và câu diễn giải.
Với mỗi mã, đặt:
- "ten": tên tiếng Việt ngắn gọn (3-8 chữ), dễ hiểu với người bệnh
- "ten_khac": 2-4 cách gọi khác mà người dùng có thể gõ khi hỏi
Chỉ dựa vào câu diễn giải, không thêm ý mới.
Trả về JSON dạng {{"<mã>": {{"ten": "...", "ten_khac": ["...", "..."]}}}}

{json.dumps(khuyen_nghi, ensure_ascii=False, indent=1)}"""
ket_qua = hoi_llm_json(cau_hoi)

# 3. Ghi CSV để người duyệt đọc lại (verified=false cho tới khi duyệt)
with open(THU_MUC / "recommendation_names.csv", "w", encoding="utf-8", newline="") as f:
    ghi = csv.writer(f)
    ghi.writerow(["id", "label", "name_vi", "name_en", "aliases_vi", "source", "verified"])
    for ma in khuyen_nghi:
        ten = ket_qua.get(ma, {"ten": ma, "ten_khac": []})
        ghi.writerow([ma, "Recommendation", ten["ten"],
                      ma.removeprefix("rec_").replace("_", " "),
                      "|".join(ten["ten_khac"]), f"llm_{LLM}", "false"])
        print(f"{ma:<45} → {ten['ten']}")
print(f"Đã ghi {len(khuyen_nghi)} khuyến nghị vào recommendation_names.csv")
