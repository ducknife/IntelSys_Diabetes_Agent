"""Nhánh KG, bước 3: thêm Xét nghiệm, Ngưỡng (từ thresholds.yaml) và bệnh nhân mẫu (từ SQLite).

Chạy:  python code/add_thresholds_and_patients.py
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.diabetes_risk_predictor import predict_diabetes_risk
from tools.neo4j_connection import chay_cypher
from tools.patient_record_lookup import get_patient_record

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
BENH_NHAN_MAU = ["KG-000016", "KG-000120", "KG-000695", "BR-01-2015000017"]

du_lieu = yaml.safe_load(open(THU_MUC / "thresholds.yaml", encoding="utf-8"))
tai_lieu = du_lieu["sources"]

# 1. Ràng buộc id không trùng cho 3 loại nút mới
for nhan, khoa in [("Test", "id"), ("Threshold", "id"), ("Patient", "ma")]:
    chay_cypher(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{nhan}) REQUIRE n.{khoa} IS UNIQUE")

# 2. Nút Xét nghiệm, kèm các lưu ý trích từ hướng dẫn
for xn in du_lieu["tests"]:
    luu_y = [n["noi_dung"] for n in du_lieu["notes"] if xn["id"] in n["gan_vao"]]
    chay_cypher("MERGE (t:Test {id: $id}) SET t.ten = $ten, t.don_vi = $don_vi, "
                "t.ten_khac = $ten_khac, t.luu_y = $luu_y",
                id=xn["id"], ten=xn["ten"], don_vi=xn["don_vi"], ten_khac=xn["ten_khac"], luu_y=luu_y)

# 3. Nút Ngưỡng: (Xét nghiệm)-[CÓ NGƯỠNG]->(Ngưỡng)-[GỢI Ý]->(Bệnh hoặc Yếu tố nguy cơ)
for ng in du_lieu["thresholds"]:
    dich = ng["goi_y"]
    chay_cypher(f"""
        MATCH (t:Test {{id: $test}}), (b:{dich['label']} {{id: $id_dich}})
        MERGE (n:Threshold {{id: $id}})
        SET n.ten = $mo_ta, n.tu = $tu, n.den = $den, n.khong_ap_dung = $khong_ap_dung,
            n.nguon = $nguon, n.tai_lieu = $tai_lieu, n.trang = $trang, n.trich_dan = $trich_dan
        MERGE (t)-[:HAS_THRESHOLD]->(n)
        MERGE (n)-[:INDICATES]->(b)""",
        test=ng["test"], id_dich=dich["id"], id=ng["id"], mo_ta=ng["mo_ta"],
        tu=ng["tu"], den=ng["den"], khong_ap_dung=ng.get("khong_ap_dung"),
        nguon=ng["source_id"], tai_lieu=tai_lieu[ng["source_id"]]["title"],
        trang=ng["page"], trich_dan=ng["quote"])

# 4. Hai nút "Tăng huyết áp" (Yếu tố nguy cơ và Bệnh) là một khái niệm: nối bằng SAME_AS
chay_cypher("MATCH (a:RiskFactor {id: 'rf_hypertension'}), (b:Disease {id: 'hypertension'}) "
            "MERGE (a)-[:SAME_AS]->(b)")

# 5. Bệnh nhân mẫu: lấy từ SQLite, nối vào chỉ số đo, yếu tố nguy cơ và kết quả mô hình
for ma in BENH_NHAN_MAU:
    hs = get_patient_record(ma)
    chay_cypher("MERGE (p:Patient {ma: $ma}) SET p.ten = $ma, p.tuoi = $tuoi, p.gioi_tinh = $gioi",
                ma=ma, tuoi=hs["tuoi"], gioi=hs["gioi_tinh"])
    for test, gia_tri in [("test_hba1c", hs["hba1c"]), ("test_bmi", hs["bmi"])]:
        if gia_tri is not None:
            chay_cypher("MATCH (p:Patient {ma: $ma}), (t:Test {id: $test}) "
                        "MERGE (p)-[m:HAS_MEASUREMENT]->(t) SET m.gia_tri = $gia_tri",
                        ma=ma, test=test, gia_tri=gia_tri)
    for co, yeu_to in [(hs["tang_huyet_ap"], "rf_hypertension"), (hs["hut_thuoc"], "rf_smoking")]:
        if co:
            chay_cypher("MATCH (p:Patient {ma: $ma}), (r:RiskFactor {id: $rf}) "
                        "MERGE (p)-[:HAS_RISK_FACTOR]->(r)", ma=ma, rf=yeu_to)
    nguy_co = predict_diabetes_risk(hs)
    chay_cypher("MATCH (p:Patient {ma: $ma}), (d:Disease {id: 'type2_diabetes'}) "
                "MERGE (p)-[r:HAS_RISK_OF]->(d) SET r.nhom = $nhom, r.nguon = 'mô hình Logistic Regression'",
                ma=ma, nhom=nguy_co["nhom"])

# 6. Kiểm tra: link_DB, chỉ số của từng bệnh nhân vượt ngưỡng nào, gợi ý gì
print("Bệnh nhân vượt ngưỡng:")
for d in chay_cypher("""
    MATCH (p:Patient)-[m:HAS_MEASUREMENT]->(t:Test)-[:HAS_THRESHOLD]->(n:Threshold)-[:INDICATES]->(x)
    WHERE m.gia_tri >= n.tu AND (n.den IS NULL OR m.gia_tri < n.den)
    RETURN p.ma AS ma, t.ten AS xet_nghiem, m.gia_tri AS gia_tri, n.ten AS nguong, x.ten AS goi_y, n.trang AS trang
    ORDER BY ma"""):
    print(f"  {d['ma']:<17} {d['xet_nghiem']:<7} {d['gia_tri']:<6} vượt [{d['nguong']}] → {d['goi_y']} (tr.{d['trang']})")
print("Nguy cơ theo mô hình:")
for d in chay_cypher("MATCH (p:Patient)-[r:HAS_RISK_OF]->(d) RETURN p.ma AS ma, r.nhom AS nhom ORDER BY ma"):
    print(f"  {d['ma']:<17} {d['nhom']}")
