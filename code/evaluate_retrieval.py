"""RAG, bước A4: đo chất lượng tìm đoạn văn, có rerank và không rerank.

Bộ đề: 20 câu hỏi, đáp án = trang chứa câu gốc của luật trong rules.yaml / thresholds.yaml
(câu nào có 2 trang cùng trả lời rõ thì chấp nhận cả hai).
Chỉ số: "đúng top 1" (đoạn đầu tiên đúng trang) và "đúng top 5" (có trang đúng trong 5 đoạn đầu).

Kết quả đã đo (2026-11-13), dùng để chọn model:
  embedding / rerank     không    0.6B    4B      8B
  0.6B   (top 5)         15/20    16/20   18/20   17/20
  4B     (top 5)         18/20    17/20   18/20   17/20
  8B     (top 5)         18/20    16/20   18/20   17/20     (8B embedding chậm, ~4 s)
  → chọn embedding 4B + rerank 4B: top 1 = 14/20, top 5 = 18/20, ~0,9 s

Chạy:  python code/evaluate_retrieval.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.llm_client import embedding_cau_hoi, rerank
from tools.neo4j_connection import chay_cypher

BYT, S = "byt_5481_2020", "ada_soc_2026_s"
BO_DE = [
    ("Người tiểu đường uống rượu bia được không, uống bao nhiêu?", {(BYT, 33)}),
    ("Mỗi tuần nên tập thể dục bao nhiêu phút?", {(S + "05", 14)}),
    ("Dùng thuốc lá điện tử để cai thuốc lá có được không?", {(S + "05", 20)}),
    ("Uống quế hay nha đam có giúp hạ đường huyết không?", {(S + "05", 5)}),
    ("Bị bệnh võng mạc thì có nên tập thể dục nặng không?", {(S + "05", 19), (BYT, 29)}),
    ("Ngồi làm việc cả ngày thì bao lâu nên đứng dậy đi lại?", {(BYT, 30), (S + "05", 16)}),
    ("Người thừa cân nên giảm bao nhiêu cân để phòng tiểu đường?", {(S + "03", 2), (BYT, 29)}),
    ("Khi nào cần khám biến chứng thần kinh ngoại biên?", {(S + "12", 5), (BYT, 52)}),
    ("Mỗi ngày được ăn bao nhiêu muối?", {(BYT, 33), (S + "10", 6)}),
    ("HbA1c bao nhiêu thì được chẩn đoán đái tháo đường?", {(BYT, 11), (S + "02", 2)}),
    ("Đang tiêm insulin thì tập thể dục cần chú ý gì?", {(S + "05", 17), (BYT, 29)}),
    ("Khát nước nhiều có phải dấu hiệu tiểu đường không?", {(S + "02", 2), (BYT, 11)}),
    ("Có nên ăn bánh kẹo, mứt khi bị tiểu đường không?", {(BYT, 31)}),
    ("Nên ăn bánh mì trắng hay bánh mì đen?", {(BYT, 31)}),
    ("Người tiểu đường ăn xoài được không?", {(BYT, 33)}),
    ("Có nên nấu ăn bằng dầu cọ không?", {(BYT, 32)}),
    ("Bị biến chứng thận thì nên ăn bao nhiêu đạm mỗi ngày?", {(BYT, 32)}),
    ("Một tuần nên tập tạ mấy buổi?", {(S + "05", 14)}),
    ("Ít vận động có làm tăng nguy cơ tiểu đường không?", {(S + "02", 11)}),
    ("Đi tập thể dục thì nên đi giày thế nào?", {(BYT, 29)}),
]


def tim_vector(cau_hoi, so_luong=30):
    return chay_cypher("""CALL db.index.vector.queryNodes('chunk_embedding', $k, $v) YIELD node
                          RETURN node.nguon AS nguon, node.trang AS trang, node.noi_dung AS noi_dung""",
                       k=so_luong, v=embedding_cau_hoi(cau_hoi))


def cham(ket_qua, dap_an):
    dung = [(d["nguon"], d["trang"]) in dap_an for d in ket_qua[:5]]
    return dung[0], any(dung)


tong = {"vector": [0, 0, 0.0], "vector + rerank": [0, 0, 0.0]}
for cau_hoi, dap_an in BO_DE:
    t = time.time()
    ung_vien = tim_vector(cau_hoi)
    t_vector = time.time() - t
    diem = rerank(cau_hoi, [d["noi_dung"] for d in ung_vien])
    sau_rerank = [d for _, d in sorted(zip(diem, ung_vien), key=lambda x: -x[0])]
    t_rerank = time.time() - t
    dong = []
    for ten, kq, tg in [("vector", ung_vien, t_vector), ("vector + rerank", sau_rerank, t_rerank)]:
        top1, top5 = cham(kq, dap_an)
        tong[ten][0] += top1
        tong[ten][1] += top5
        tong[ten][2] += tg
        dong.append(f"{'✓' if top1 else '·'}{'✓' if top5 else '✗'}")
    print("  ".join(dong), " ", cau_hoi)

n = len(BO_DE)
print(f"\n{'Cách':<20}{'đúng top 1':>12}{'đúng top 5':>12}{'thời gian TB':>14}")
for ten, (t1, t5, tg) in tong.items():
    print(f"{ten:<20}{t1:>8}/{n}{t5:>9}/{n}{tg / n:>12.2f}s")
