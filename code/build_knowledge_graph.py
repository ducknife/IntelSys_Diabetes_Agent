"""Nhánh KG, bước 2: nạp nút (vi_aliases.csv) và cạnh (rules.yaml) vào Neo4j kb-diabetes.

Chạy:  python code/build_knowledge_graph.py
"""
import csv
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.neo4j_connection import chay_cypher

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
NHAN = ["Disease", "RiskFactor", "Symptom", "Complication",
        "Food", "Exercise", "Recommendation", "Drug"]

# 1. Ràng buộc: trong mỗi loại nút, không được có hai nút trùng id
for nhan in NHAN:
    chay_cypher(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{nhan}) REQUIRE n.id IS UNIQUE")

# 2. Tạo nút: mỗi dòng của vi_aliases.csv là một nút
#    recommendation_names.csv: tên tiếng Việt cho các khuyến nghị (bước 3a, LLM đặt, người duyệt)
cac_nut = []
for ten_tep in ["vi_aliases.csv", "recommendation_names.csv"]:
    cac_nut += list(csv.DictReader(open(THU_MUC / ten_tep, encoding="utf-8")))
for nut in cac_nut:
    chay_cypher(f"MERGE (n:{nut['label']} {{id: $id}}) "
                "SET n.ten = $ten, n.ten_en = $ten_en, n.ten_khac = $ten_khac",
                id=nut["id"], ten=nut["name_vi"], ten_en=nut["name_en"],
                ten_khac=nut["aliases_vi"].split("|"))

# 3. Tạo cạnh: mỗi luật đã duyệt là một cạnh
#    rules.yaml: 154 luật có sẵn · complications.yaml: 12 cạnh bệnh → biến chứng bổ sung
for ten_tep in ["rules.yaml", "complications.yaml"]:
    du_lieu = yaml.safe_load(open(THU_MUC / ten_tep, encoding="utf-8"))
    tai_lieu = du_lieu["sources"]
    for luat in du_lieu["rules"]:
        if not luat.get("verified"):
            continue
        di, den = luat["from"], luat["to"]
        chay_cypher(f"""
            MERGE (a:{di['label']} {{id: $id_di}})
            MERGE (b:{den['label']} {{id: $id_den}})
            MERGE (a)-[c:{luat['type']} {{ma: $ma}}]->(b)
            SET c.nguon = $nguon, c.tai_lieu = $tai_lieu, c.trang = $trang,
                c.muc = $muc, c.trich_dan = $trich_dan, c.ly_do = $ly_do""",
            id_di=di["id"], id_den=den["id"], ma=luat["id"],
            nguon=luat["source_id"], tai_lieu=tai_lieu[luat["source_id"]]["title"],
            trang=luat["page"], muc=luat.get("section", ""),
            trich_dan=luat["quote"],
            # câu tiếng Việt diễn giải luật: gói dữ liệu dùng 1 trong 3 tên trường
            ly_do=luat.get("reason_vi") or luat.get("text_vi") or luat.get("note_vi") or "")

# 4. Nút nào còn thiếu tên thì tạm lấy mã làm tên
chay_cypher("MATCH (n) WHERE n.ten IS NULL SET n.ten = n.id")

# 5. Fulltext index: tìm nút theo tên và tên khác (người dùng gõ "tiểu đường" → nút Đái tháo đường típ 2)
chay_cypher("CREATE FULLTEXT INDEX ten_nut IF NOT EXISTS "
            "FOR (n:" + "|".join(NHAN + ["Test"]) + ") ON EACH [n.ten, n.ten_khac]")

# 6. Kiểm tra lại: đếm nút theo loại, cạnh theo kiểu
print("Nút:")
for dong in chay_cypher("MATCH (n) RETURN labels(n)[0] AS loai, count(*) AS so ORDER BY so DESC"):
    print(f"  {dong['loai']:<15}{dong['so']}")
print("Cạnh:")
for dong in chay_cypher("MATCH ()-[c]->() RETURN type(c) AS kieu, count(*) AS so ORDER BY so DESC"):
    print(f"  {dong['kieu']:<22}{dong['so']}")
