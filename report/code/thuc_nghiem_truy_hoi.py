import json
import sys
import time
from pathlib import Path

import numpy as np

GOC = Path(__file__).resolve().parents[1]
PROJECT = GOC.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "code"))
from tools.llm_client import KEY, LOI_DAN, client, phien

KET_QUA = GOC / "results" / "thuc_nghiem_truy_hoi.json"
BO_NHO = GOC / "results" / "emb_cache"
DOAN = [json.loads(d) for d in open(PROJECT / "data" / "knowledge" / "chunks.jsonl", encoding="utf-8")]
EMBEDDING = ["Qwen3-Embedding-0.6B", "Qwen3-Embedding-4B", "Qwen3-Embedding-8B"]
RERANK = [None, "Qwen3-Reranker-0.6B", "Qwen3-Reranker-4B", "Qwen3-Reranker-8B"]
SO_UNG_VIEN = 20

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


def ma_tran_doan(ten):
    tep = BO_NHO / f"{ten}.npy"
    if not tep.exists():
        BO_NHO.mkdir(parents=True, exist_ok=True)
        vec = []
        for i in range(0, len(DOAN), 64):
            vec += [d.embedding for d in client.embeddings.create(
                model="Qwen/" + ten, input=[x["noi_dung"] for x in DOAN[i:i + 64]]).data]
        np.save(tep, np.array(vec, dtype=np.float32))
    m = np.load(tep)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def rerank(ten, cau_hoi, van_ban):
    t = time.time()
    r = phien.post(f"https://api.deepinfra.com/v1/inference/Qwen/{ten}", headers={"Authorization": f"Bearer {KEY}"},
                   json={"queries": [cau_hoi], "documents": van_ban}, timeout=90)
    return r.json()["scores"], time.time() - t


def cham(thu_tu, dap_an):
    trung = [(DOAN[i]["nguon"], DOAN[i]["trang"]) in dap_an for i in thu_tu[:5]]
    return bool(trung[0]), bool(any(trung))


if __name__ == "__main__":
    tong = {}
    for ten_emb in EMBEDDING:
        m = ma_tran_doan(ten_emb)
        for cau_hoi, dap_an in BO_DE:
            t = time.time()
            v = np.array(client.embeddings.create(model="Qwen/" + ten_emb, input=[LOI_DAN + cau_hoi]).data[0].embedding,
                         dtype=np.float32)
            t_emb = time.time() - t
            ung_vien = list(np.argsort(-(m @ (v / np.linalg.norm(v))))[:SO_UNG_VIEN])
            for ten_rr in RERANK:
                if ten_rr is None:
                    thu_tu, t_rr = ung_vien, 0.0
                else:
                    diem, t_rr = rerank(ten_rr, cau_hoi, [DOAN[i]["noi_dung"] for i in ung_vien])
                    thu_tu = [ung_vien[i] for i in np.argsort(-np.array(diem))]
                top1, top5 = cham(thu_tu, dap_an)
                k = f"{ten_emb}|{ten_rr or 'khong'}"
                a = tong.setdefault(k, {"embedding": ten_emb, "rerank": ten_rr or "không", "top1": 0, "top5": 0,
                                        "t_emb": 0.0, "t_rr": 0.0, "truot_top5": []})
                a["top1"] += top1
                a["top5"] += top5
                a["t_emb"] += t_emb / len(BO_DE)
                a["t_rr"] += t_rr / len(BO_DE)
                if not top5:
                    a["truot_top5"].append(cau_hoi)
        print(ten_emb, "xong", flush=True)
    ket_qua = {"so_cau": len(BO_DE), "so_ung_vien": SO_UNG_VIEN, "so_doan": len(DOAN),
               "bo_de": [{"cau_hoi": q, "dap_an": sorted(f"{a} tr.{b}" for a, b in d)} for q, d in BO_DE],
               "cau_hinh": list(tong.values()), "thoi_diem": time.strftime("%Y-%m-%d %H:%M")}
    KET_QUA.write_text(json.dumps(ket_qua, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in ket_qua["cau_hinh"]:
        print(f"{c['embedding']:<22}{c['rerank']:<22}{c['top1']:>3}{c['top5']:>4}  {c['t_emb']:.2f}s {c['t_rr']:.2f}s")
