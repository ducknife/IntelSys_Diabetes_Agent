"""Web server: chat với các agent (stream sự kiện trực tiếp), đồ thị tri thức, xem nguồn PDF.

Chạy (ở thư mục project):  python web/server.py      rồi mở http://localhost:8000
"""
import json
import queue
import re
import sys
import threading
from functools import lru_cache
from pathlib import Path

import pymupdf
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from agents.supervisor import chat, phien_moi
from tools.knowledge_retrieval import KIEU_CANH
from tools.llm_client import embedding_cau_hoi, hoi_llm, rerank
from tools.neo4j_connection import chay_cypher
from tools.patient_record_lookup import get_patient_record

THU_MUC_PDF = GOC / "data" / "knowledge" / "raw" / "guidelines"
TINH = Path(__file__).resolve().parent / "static"
BENH_NHAN_MAU = ["KG-000016", "KG-000120", "KG-000695", "BR-01-2015000017"]

app = FastAPI(title="DiaGraph")
app.mount("/static", StaticFiles(directory=TINH), name="static")
PHIEN = {}  # mã phiên trình duyệt → trạng thái cuộc trò chuyện

NHAN_CANH = {"RECOMMENDED_FOR": "NÊN DÙNG", "LIMIT_FOR": "HẠN CHẾ", "CONTRAINDICATED_FOR": "KHÔNG NÊN",
             "CAUTION_WITH": "THẬN TRỌNG", "SUBSTITUTE_FOR": "THAY THẾ", "MAY_CAUSE": "CÓ THỂ GÂY",
             "INCREASES_RISK": "TĂNG NGUY CƠ", "SYMPTOM_OF": "TRIỆU CHỨNG", "SAME_AS": "CÙNG LÀ",
             "HAS_THRESHOLD": "CÓ NGƯỠNG", "INDICATES": "GỢI Ý", "MENTIONS": "NHẮC TỚI"}
TEN_YEU_TO = {"rf_hypertension": "Tăng huyết áp", "rf_smoking": "Hút thuốc lá"}


def khoi_dong():
    """Gọi thử các API một lần để mở sẵn kết nối: câu hỏi đầu tiên không bị chậm."""
    try:
        embedding_cau_hoi("khởi động")
        rerank("khởi động", ["khởi động"])
        hoi_llm("chào", toi_da=5)
        print("Đã khởi động kết nối DeepInfra")
    except Exception as loi:
        print("Khởi động lỗi (vẫn chạy được):", loi)


threading.Thread(target=khoi_dong, daemon=True).start()


def ten_nguon(nguon):
    """Tên ngắn của nguồn để hiện trên đồ thị."""
    for dau, ten in [("byt", "Bộ Y tế"), ("vinmec", "Vinmec"), ("longchau", "Long Châu"), ("tamanh", "Tâm Anh"),
                     ("hellobacsi", "Hello Bacsi"), ("msd", "Cẩm nang MSD")]:
        if nguon.startswith(dau):
            return ten
    return "ADA " + nguon[-3:].upper()


# ---------- Dựng đồ thị con cho câu trả lời (≤ ~30 nút) ----------
def dung_do_thi(cau_hoi, goi, ho_so, nguy_co):
    nut, canh = {}, []

    def them_nut(khoa_nut, ten_nut, loai_nut, gd, **them):
        if khoa_nut not in nut:
            nut[khoa_nut] = {"id": khoa_nut, "ten": ten_nut, "loai": loai_nut, "giai_doan": gd, **them}

    def them_canh(tu, toi, kieu_canh, gd, **them):
        canh.append({"id": f"e{len(canh)}", "source": tu, "target": toi, "kieu": kieu_canh,
                     "nhan": NHAN_CANH.get(kieu_canh, kieu_canh), "giai_doan": gd, **them})

    them_nut("q", cau_hoi, "CauHoi", 0)
    if ho_so:
        them_nut("p", ho_so.get("ma_ho_so") or "Bạn", "BenhNhan", 0,
                 chi_tiet={k: v for k, v in ho_so.items() if v is not None})
    for t in goi["thuc_the"]:
        them_nut(t["id"], t["ten"], t["loai"], 1)
        them_canh("q", t["id"], "NHAC_TOI", 1, nhan="NHẮC TỚI")
    for n in goi["nguong"]:
        them_nut(n["id_test"], f"{n['xet_nghiem']} = {n['gia_tri']:g} {n['don_vi']}", "Test", 1)
        them_canh("p", n["id_test"], "DO", 1, nhan="ĐO ĐƯỢC")
        them_nut(n["id_nguong"], n["nguong"], "Threshold", 2)
        them_canh(n["id_test"], n["id_nguong"], "HAS_THRESHOLD", 2)
        them_nut(n["id_goi_y"], n["goi_y"], n["loai_goi_y"], 2)
        them_canh(n["id_nguong"], n["id_goi_y"], "INDICATES", 2, ma=n["ma"], nguon=n["nguon"],
                  tai_lieu=n["tai_lieu"], trang=n["trang"], trich_dan=n["trich_dan"])
    for khoa, rf in [("tang_huyet_ap", "rf_hypertension"), ("hut_thuoc", "rf_smoking")]:
        if ho_so and ho_so.get(khoa):
            them_nut(rf, TEN_YEU_TO[rf], "RiskFactor", 1)
            them_canh("p", rf, "CO_YEU_TO", 1, nhan="CÓ YẾU TỐ")
    if nguy_co:
        them_nut("ml", f"Mô hình ML: nguy cơ {nguy_co['nhom']}", "MoHinh", 2,
                 chi_tiet={"nhom": nguy_co["nhom"], "ty_le_mac_that_cua_nhom": nguy_co["ty_le_mac_that_cua_nhom"],
                           "yeu_to": nguy_co["yeu_to"]})
        them_canh("p", "ml", "DU_DOAN", 2, nhan="DỰ ĐOÁN")
        them_nut("type2_diabetes", "Đái tháo đường típ 2", "Disease", 2)
        them_canh("ml", "type2_diabetes", "NGUY_CO", 2, nhan=f"NGUY CƠ {nguy_co['nhom'].upper()}", ma="R")
    for g in goi["su_that"][:14]:
        them_nut(g["id_a"], g["a"], g["loai_a"], 3)
        them_nut(g["id_b"], g["b"], g["loai_b"], 3)
        them_canh(g["id_a"], g["id_b"], g["kieu"], 3, ma=g["ma"], nguon=g["nguon"], ly_do=g.get("ly_do"),
                  tai_lieu=g["tai_lieu"], trang=g["trang"], trich_dan=g["trich_dan"])
    if "rf_hypertension" in nut and "hypertension" in nut:
        them_canh("rf_hypertension", "hypertension", "SAME_AS", 3)
    for d in goi["doan_van"]:
        ten_tl = ten_nguon(d["nguon"]) + (f" tr.{d['trang']}" if d.get("trang") else "")
        them_nut(d["id"], f"{d['ma']} · {ten_tl}", "Chunk", 4, ma=d["ma"], nguon=d["nguon"], url=d.get("url"),
                 tai_lieu=d["tai_lieu"], trang=d["trang"], noi_dung=d["noi_dung"],
                 diem_rerank=round(d.get("diem_rerank", 0), 3))
        noi = [e for e in d["nhac_toi"] if e in nut]
        for e in noi[:3]:
            them_canh(d["id"], e, "MENTIONS", 4)
        if not noi:
            them_canh(d["id"], "q", "TRA_LOI", 4, nhan="TRẢ LỜI CHO")
    return {"nut": list(nut.values()), "canh": canh}


# ---------- Chat: stream từng sự kiện (mỗi dòng một JSON) ----------
class TinNhan(BaseModel):
    phien_id: str
    tin_nhan: str
    ho_so_form: dict | None = None


@app.post("/api/chat")
def api_chat(tn: TinNhan):
    phien = PHIEN.setdefault(tn.phien_id, phien_moi())
    hang_doi = queue.Queue()

    def bao(**su_kien):
        hang_doi.put(su_kien)
        if su_kien["loai"] == "goi":
            hang_doi.put({"loai": "do_thi", **dung_do_thi(tn.tin_nhan, su_kien["goi"],
                                                         su_kien["ho_so"], su_kien["nguy_co"])})

    def chay():
        try:
            kq = chat(tn.tin_nhan, phien, tn.ho_so_form, bao)
            hang_doi.put({"loai": "xong", "tra_loi": kq["tra_loi"], "loai_cau_hoi": kq["loai"],
                          "nhat_ky": kq["nhat_ky"], "canh_bao": kq.get("canh_bao", []),
                          "loi_con_lai": kq.get("loi_con_lai", [])})
        except Exception as loi:
            hang_doi.put({"loai": "loi", "thong_bao": f"{type(loi).__name__}: {loi}"})
        hang_doi.put(None)

    threading.Thread(target=chay, daemon=True).start()

    def phat():
        while (su_kien := hang_doi.get()) is not None:
            yield json.dumps(su_kien, ensure_ascii=False, default=str) + "\n"

    return StreamingResponse(phat(), media_type="application/x-ndjson")


@app.post("/api/phien_moi/{phien_id}")
def api_phien_moi(phien_id: str):
    PHIEN[phien_id] = phien_moi()
    return {"ok": True}


@app.get("/api/benh_nhan_mau")
def api_benh_nhan_mau():
    return [get_patient_record(ma) for ma in BENH_NHAN_MAU]


# ---------- Nguồn: PDF gốc, ảnh trang có tô vàng câu trích ----------
def duong_dan_pdf(nguon):
    if nguon == "byt_5481_2020":
        return THU_MUC_PDF / "byt_5481_qd_2020_dtd_tip2.pdf"
    so = re.fullmatch(r"ada_soc_2026_s(\d{2})", nguon or "")
    if so:
        return THU_MUC_PDF / "ada_soc_2026" / f"dc26-s0{so.group(1)}.pdf"
    raise HTTPException(404, "Không có tài liệu này")


def _vung_khop(trang, tim):
    """Tìm vị trí câu trích trên trang: thử cả câu, không được thì dò từng cụm 6 chữ."""
    tim = re.sub(r"\s+", " ", tim or "").strip()
    if not tim:
        return []
    vung = trang.search_for(tim[:300])
    if vung:
        return vung
    chu = tim.split(" ")
    for i in range(0, max(len(chu) - 5, 1), 4):
        vung += trang.search_for(" ".join(chu[i:i + 6]))
    return vung


@lru_cache(maxsize=64)
def _anh_trang(nguon, so_trang, tim):
    tai_lieu = pymupdf.open(duong_dan_pdf(nguon))
    if not 1 <= so_trang <= len(tai_lieu):
        raise HTTPException(404, "Trang không tồn tại")
    trang = tai_lieu[so_trang - 1]
    vung = _vung_khop(trang, tim)
    for v in vung:
        trang.add_highlight_annot(v)
    anh = trang.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    return anh, len(vung), len(tai_lieu)


@app.get("/api/nguon/trang")
def api_anh_trang(nguon: str, trang: int, tim: str = ""):
    anh, so_khop, so_trang = _anh_trang(nguon, trang, tim[:600])
    return Response(anh, media_type="image/png",
                    headers={"X-So-Khop": str(so_khop), "X-So-Trang": str(so_trang),
                             "Access-Control-Expose-Headers": "X-So-Khop, X-So-Trang"})


@app.get("/api/nguon/pdf/{nguon}")
def api_pdf(nguon: str):
    return FileResponse(duong_dan_pdf(nguon), media_type="application/pdf",
                        headers={"Content-Disposition": "inline"})


# ---------- Khám phá KG (kiểu Neo4j Browser: bấm đúp để mở rộng) ----------
def _phan_tu(dong):
    nut, canh = {}, []
    for d in dong:
        for x in (d["a"], d["b"]):
            nut[x["id"]] = {"id": x["id"], "ten": x["ten"], "loai": x["loai"]}
        canh.append({"id": f"{d['a']['id']}-{d['kieu']}-{d['b']['id']}", "source": d["a"]["id"],
                     "target": d["b"]["id"], "kieu": d["kieu"], "nhan": NHAN_CANH.get(d["kieu"], d["kieu"]),
                     "ly_do": d["ly_do"], "tai_lieu": d["tai_lieu"], "trang": d["trang"],
                     "trich_dan": d["trich_dan"], "nguon": d["nguon"]})
    return {"nut": list(nut.values()), "canh": canh}


@app.get("/api/kg/lan_can")
def api_lan_can(id: str, gioi_han: int = 30):
    dong = chay_cypher("""
        MATCH (n {id: $id})-[r]-(m)
        WHERE NOT m:Chunk AND NOT m:Patient AND type(r) <> 'MENTIONS'
        WITH n, r, m LIMIT $gioi_han
        WITH startNode(r) AS a, r, endNode(r) AS b
        RETURN {id: a.id, ten: a.ten, loai: labels(a)[0]} AS a, type(r) AS kieu,
               {id: b.id, ten: b.ten, loai: labels(b)[0]} AS b, r.ly_do AS ly_do,
               r.tai_lieu AS tai_lieu, r.trang AS trang, r.trich_dan AS trich_dan, r.nguon AS nguon""",
                       id=id, gioi_han=gioi_han)
    ket_qua = _phan_tu(dong)
    if not ket_qua["nut"]:
        goc = chay_cypher("MATCH (n {id: $id}) RETURN n.id AS id, n.ten AS ten, labels(n)[0] AS loai", id=id)
        ket_qua["nut"] = goc
    return ket_qua


@app.get("/api/kg/toan_bo")
def api_toan_bo():
    """Toàn bộ đồ thị tri thức (bỏ đoạn văn, nguồn, bệnh nhân mẫu) để xem một lần."""
    dong = chay_cypher("""
        MATCH (a)-[r]->(b)
        WHERE NOT a:Chunk AND NOT b:Chunk AND NOT a:Patient AND NOT b:Patient AND NOT a:Source AND NOT b:Source
        RETURN {id: a.id, ten: a.ten, loai: labels(a)[0]} AS a, type(r) AS kieu,
               {id: b.id, ten: b.ten, loai: labels(b)[0]} AS b, r.ly_do AS ly_do,
               r.tai_lieu AS tai_lieu, r.trang AS trang, r.trich_dan AS trich_dan, r.nguon AS nguon""")
    ket_qua = _phan_tu(dong)
    co = {n["id"] for n in ket_qua["nut"]}
    ket_qua["nut"] += [n for n in chay_cypher("""
        MATCH (n) WHERE NOT n:Chunk AND NOT n:Patient AND NOT n:Source
        RETURN n.id AS id, n.ten AS ten, labels(n)[0] AS loai""") if n["id"] not in co]
    return ket_qua


@app.get("/api/kg/tim")
def api_tim(q: str):
    an_toan = re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', " ", q).strip()
    if not an_toan:
        return []
    return chay_cypher("""
        CALL db.index.fulltext.queryNodes('ten_nut', $q) YIELD node, score
        RETURN node.id AS id, node.ten AS ten, labels(node)[0] AS loai LIMIT 8""", q=an_toan)


@app.get("/api/kg/tong_quan")
def api_tong_quan():
    return {"nut": chay_cypher("MATCH (n) RETURN labels(n)[0] AS loai, count(*) AS so ORDER BY so DESC"),
            "canh": chay_cypher("MATCH ()-[r]->() RETURN count(r) AS so")[0]["so"],
            "kieu_canh": list(KIEU_CANH)}


@app.get("/")
def trang_chu():
    return FileResponse(TINH / "index.html")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
