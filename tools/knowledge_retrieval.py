"""Tay chân của agent Knowledge: 4 tool truy xuất + hàm gộp gói bằng chứng.

  tim_thuc_the(cau_hoi)        B1+B2  dò tên / tên khác trong câu hỏi → nút trong KG
  lay_canh(cac_id, cau_hoi)    C1     đi theo cạnh 1 bước → sự thật có nguồn
  tim_doan_van(cau_hoi)        C2     vector 20 đoạn → rerank → 5 đoạn (RAG)
  doi_chieu_nguong(ho_so)      C3     chỉ số → ngưỡng → gợi ý (link_DB)
  goi_bang_chung(cau_hoi, ho_so)      chạy C1, C2, C3 song song, đánh số [G1] [D1] [N1]
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.llm_client import embedding_cau_hoi, rerank
from tools.neo4j_connection import chay_cypher

DUNG_RERANK = True     # tắt (False) thì nhanh hơn ~0,5 s nhưng đúng top 1 giảm 14 → 9/20
SO_UNG_VIEN = 20       # số đoạn lấy bằng vector để rerank
SO_DOAN = 5            # số đoạn giữ lại
SO_SU_THAT = 25        # số sự thật từ đồ thị giữ lại

# Cạnh dùng làm bằng chứng, kèm cách đọc tiếng Việt
KIEU_CANH = {
    "RECOMMENDED_FOR": "nên dùng cho", "LIMIT_FOR": "nên hạn chế với",
    "CONTRAINDICATED_FOR": "không nên dùng khi có", "CAUTION_WITH": "cần thận trọng với",
    "SUBSTITUTE_FOR": "có thể thay thế cho", "MAY_CAUSE": "có thể gây",
    "INCREASES_RISK": "làm tăng nguy cơ", "SYMPTOM_OF": "là triệu chứng của",
}

# Chủ đề câu hỏi → loại nút được ưu tiên (khớp NGUYÊN TỪ, "ăn" không khớp vào "căn")
CHU_DE = {
    "Food": ["ăn", "uống", "kiêng", "thực phẩm", "thức ăn", "món", "bữa", "trái cây", "đồ ngọt"],
    "Exercise": ["tập", "vận động", "thể dục", "thể thao", "đi bộ", "chạy", "bơi"],
    "Complication": ["biến chứng", "hậu quả", "nguy hiểm", "gây", "gây ra"],
    "Symptom": ["triệu chứng", "dấu hiệu", "biểu hiện"],
    "RiskFactor": ["nguy cơ", "yếu tố", "nguyên nhân"],
    "Recommendation": ["nên làm", "khám", "xét nghiệm", "kiểm tra", "phòng ngừa", "tầm soát"],
}
# Chủ đề → loại cạnh cũng tính là đúng chủ đề (vd "biến chứng": mọi cạnh CÓ THỂ GÂY, kể cả tới Bệnh mạch vành)
CANH_THEO_CHU_DE = {"Complication": {"MAY_CAUSE"}, "Symptom": {"SYMPTOM_OF"}, "RiskFactor": {"INCREASES_RISK"}}
SO_TOI_THIEU_DUNG_CHU_DE = 3  # có từ 3 cạnh đúng chủ đề trở lên thì bỏ hẳn cạnh lạc đề


def _co_tu(tu, chu):
    """Khớp nguyên từ: 'ăn' có trong 'tôi nên ăn gì' nhưng không có trong 'căn bệnh'."""
    return re.search(r"(?<!\w)" + re.escape(tu) + r"(?!\w)", chu) is not None

# Hồ sơ → xét nghiệm trong KG
CHI_SO = {"hba1c": "test_hba1c", "bmi": "test_bmi", "duong_huyet_doi": "test_fpg",
          "duong_huyet_2h": "test_ogtt_2h", "huyet_ap_tam_thu": "test_bp_systolic",
          "huyet_ap_tam_truong": "test_bp_diastolic"}
# Hồ sơ → yếu tố nguy cơ trong KG
YEU_TO = {"tang_huyet_ap": "rf_hypertension", "hut_thuoc": "rf_smoking"}


def _chuan(chu):
    return re.sub(r"\s+", " ", chu.lower()).strip()


# Nạp danh sách tên một lần khi khởi động: [(cách gọi, id nút, tên chuẩn, loại)], cách gọi dài trước
_TU_DIEN = []
for _n in chay_cypher("""MATCH (n) WHERE n.id IS NOT NULL AND NOT n:Chunk AND NOT n:Threshold
                         RETURN n.id AS id, n.ten AS ten, labels(n)[0] AS loai,
                                coalesce(n.ten_khac, []) AS ten_khac"""):
    for _goi in {_n["ten"], *_n["ten_khac"]}:
        if _goi and len(_goi) >= 2:
            _TU_DIEN.append((_chuan(_goi), _n["id"], _n["ten"], _n["loai"]))
_TU_DIEN.sort(key=lambda x: -len(x[0]))


def tim_thuc_the(cau_hoi):
    """B1 + B2: tìm tên/tên khác xuất hiện trong câu hỏi, cụm dài được ưu tiên.
    'tiểu đường uống bia' → [Đái tháo đường típ 2, Rượu bia]"""
    con_lai = _chuan(cau_hoi)
    ket_qua = {}
    for goi, ma, ten, loai in _TU_DIEN:
        mau = r"(?<!\w)" + re.escape(goi) + r"(?!\w)"
        if re.search(mau, con_lai):
            ket_qua.setdefault(ma, {"id": ma, "ten": ten, "loai": loai, "khop": goi})
            con_lai = re.sub(mau, " ", con_lai)  # đã dùng thì xoá, cụm ngắn không khớp lại vào đó
    return list(ket_qua.values())


def lay_canh(cac_id, cau_hoi=""):
    """C1: sự thật quanh các nút (đi 1 bước, cả 2 chiều; nút SAME_AS tính là một)."""
    if not cac_id:
        return []
    cac_id = list(cac_id) + [d["id"] for d in chay_cypher(
        "MATCH (n)-[:SAME_AS]-(m) WHERE n.id IN $ids RETURN m.id AS id", ids=list(cac_id))]
    dong = chay_cypher("""
        MATCH (a)-[r]->(b) WHERE (a.id IN $ids OR b.id IN $ids) AND type(r) IN $kieu
        RETURN a.id AS id_a, a.ten AS a, type(r) AS kieu, b.id AS id_b, b.ten AS b,
               labels(a)[0] AS loai_a, labels(b)[0] AS loai_b, r.nguon AS nguon,
               r.ly_do AS ly_do, r.tai_lieu AS tai_lieu, r.trang AS trang, r.trich_dan AS trich_dan""",
                       ids=cac_id, kieu=list(KIEU_CANH))
    cau = _chuan(cau_hoi)
    chu_de = {loai for loai, tu in CHU_DE.items() if any(_co_tu(t, cau) for t in tu)}
    tu_chu_de = [t for loai in chu_de for t in CHU_DE[loai]]
    canh_chu_de = set().union(*(CANH_THEO_CHU_DE.get(loai, set()) for loai in chu_de)) if chu_de else set()

    def dung_chu_de(d):
        # tên KHUYẾN NGHỊ là câu mô tả hành động → tên chứa từ chủ đề thì đúng chủ đề
        # ("Chế độ ăn có bằng chứng khoa học" đúng chủ đề "ăn"); nút loại khác không xét tên
        ten_khuyen_nghi = " ".join(d[k] for k, l in (("a", "loai_a"), ("b", "loai_b"))
                                   if d[l] == "Recommendation")
        return (d["loai_a"] in chu_de or d["loai_b"] in chu_de          # nút đúng loại
                or d["kieu"] in canh_chu_de                             # cạnh đúng loại
                or any(_co_tu(t, _chuan(ten_khuyen_nghi)) for t in tu_chu_de))

    def uu_tien(d):
        if d["id_a"] in cac_id and d["id_b"] in cac_id:
            return 0                                   # nối 2 thực thể cùng có trong câu hỏi
        return 1 if dung_chu_de(d) else 2              # đúng chủ đề / lạc đề

    for d in dong:
        d["cau"] = f"{d['a']} {KIEU_CANH[d['kieu']]} {d['b']}"
    noi_thang = [d for d in dong if uu_tien(d) == 0]
    dung = [d for d in dong if uu_tien(d) == 1]
    lac_de = [d for d in dong if uu_tien(d) == 2]

    # 1. Có cạnh nối thẳng các thực thể trong câu → đó là câu trả lời chính, thêm ≤5 cạnh ngữ cảnh
    #    (ngữ cảnh lấy cạnh đúng chủ đề trước; câu hỏi có chủ đề thì không lấy cạnh lạc đề)
    if noi_thang:
        ngu_canh = dung if (dung or chu_de) else lac_de
        return noi_thang + ngu_canh[:5]
    # 2. Câu hỏi có chủ đề rõ và đủ cạnh đúng chủ đề → CHỈ giữ cạnh đúng chủ đề, bỏ hẳn cạnh lạc đề
    if chu_de and len(dung) >= SO_TOI_THIEU_DUNG_CHU_DE:
        return dung[:SO_SU_THAT]
    # 3. Không rõ chủ đề (hoặc quá ít cạnh đúng chủ đề) → đúng chủ đề trước, rồi tới các cạnh khác
    return (dung + lac_de)[:SO_SU_THAT]


def tim_doan_van(cau_hoi):
    """C2 (RAG): vector lấy SO_UNG_VIEN đoạn gần nghĩa → rerank → giữ SO_DOAN đoạn."""
    ung_vien = chay_cypher("""
        CALL db.index.vector.queryNodes('chunk_embedding', $k, $v) YIELD node, score
        OPTIONAL MATCH (node)-[:MENTIONS]->(e)
        RETURN node.id AS id, node.nguon AS nguon, node.tai_lieu AS tai_lieu, node.trang AS trang, node.url AS url,
               node.noi_dung AS noi_dung, score AS diem_vector, collect(e.id) AS nhac_toi""",
                           k=SO_UNG_VIEN, v=embedding_cau_hoi(cau_hoi))
    if DUNG_RERANK and ung_vien:
        diem = rerank(cau_hoi, [d["noi_dung"] for d in ung_vien])
        for d, s in zip(ung_vien, diem):
            d["diem_rerank"] = s
        ung_vien.sort(key=lambda d: -d["diem_rerank"])
    return ung_vien[:SO_DOAN]


def doi_chieu_nguong(ho_so):
    """C3 (link_DB): so chỉ số trong hồ sơ với ngưỡng trong KG. Không ghi gì vào KG."""
    ket_qua = []
    for khoa, test in CHI_SO.items():
        gia_tri = (ho_so or {}).get(khoa)
        if gia_tri is None:
            continue
        ket_qua += chay_cypher("""
            MATCH (t:Test {id: $test})-[:HAS_THRESHOLD]->(n:Threshold)-[:INDICATES]->(x)
            WHERE $gia_tri >= n.tu AND (n.den IS NULL OR $gia_tri < n.den)
            RETURN t.id AS id_test, t.ten AS xet_nghiem, $gia_tri AS gia_tri, t.don_vi AS don_vi,
                   n.id AS id_nguong, n.ten AS nguong, x.id AS id_goi_y, x.ten AS goi_y,
                   labels(x)[0] AS loai_goi_y, n.khong_ap_dung AS khong_ap_dung, t.luu_y AS luu_y,
                   n.nguon AS nguon, n.tai_lieu AS tai_lieu, n.trang AS trang, n.trich_dan AS trich_dan""",
                              test=test, gia_tri=float(gia_tri))
    return ket_qua


def _im_lang(**_):
    pass


def goi_bang_chung(cau_hoi, ho_so=None, viec_doan=None, bao=_im_lang):
    """Gộp 3 đường truy xuất thành một gói bằng chứng có đánh số để trích dẫn.
    viec_doan: việc tìm đoạn văn đã được chạy sẵn từ trước (Supervisor khởi động sớm cho nhanh).
    bao: hàm nhận sự kiện "đang chạy hàm gì, tham số gì" để giao diện hiện trực tiếp."""
    bat_dau = time.time()
    with ThreadPoolExecutor() as may:
        viec_doan = viec_doan or may.submit(tim_doan_van, cau_hoi)  # C2 song song (chậm nhất, ~1 s)

        t = time.time()
        bao(agent="Knowledge", ham="tim_thuc_the", tham_so={"cau_hoi": cau_hoi})
        thuc_the = tim_thuc_the(cau_hoi)                       # B1 + B2
        bao(agent="Knowledge", ham="tim_thuc_the", xong=True, giay=time.time() - t,
            ket_qua=", ".join(x["ten"] for x in thuc_the) or "không có")

        nguong = []
        if ho_so:                                              # C3
            t = time.time()
            chi_so = {k: ho_so[k] for k in CHI_SO if ho_so.get(k) is not None}
            bao(agent="Knowledge", ham="doi_chieu_nguong", tham_so=chi_so)
            nguong = doi_chieu_nguong(ho_so)
            bao(agent="Knowledge", ham="doi_chieu_nguong", xong=True, giay=time.time() - t,
                ket_qua="; ".join(f"{n['xet_nghiem']} → {n['goi_y']}" for n in nguong) or "không vượt ngưỡng")

        # điểm xuất phát trên đồ thị: thực thể trong câu + gợi ý từ ngưỡng + yếu tố nguy cơ trong hồ sơ
        cac_id = [t["id"] for t in thuc_the] + [n["id_goi_y"] for n in nguong]
        cac_id += [rf for khoa, rf in YEU_TO.items() if (ho_so or {}).get(khoa)]
        cac_id = list(dict.fromkeys(cac_id))
        t = time.time()
        bao(agent="Knowledge", ham="lay_canh", tham_so={"ids": cac_id})
        su_that = lay_canh(cac_id, cau_hoi)                    # C1
        bao(agent="Knowledge", ham="lay_canh", xong=True, giay=time.time() - t,
            ket_qua=f"{len(su_that)} sự thật")
        doan_van = viec_doan.result()
    for i, x in enumerate(nguong, 1):
        x["ma"] = f"N{i}"
    for i, x in enumerate(su_that, 1):
        x["ma"] = f"G{i}"
    for i, x in enumerate(doan_van, 1):
        x["ma"] = f"D{i}"
    return {"cau_hoi": cau_hoi, "thuc_the": thuc_the, "nguong": nguong,
            "su_that": su_that, "doan_van": doan_van,
            "thoi_gian": round(time.time() - bat_dau, 2)}


def in_goi(goi):
    """In gói bằng chứng cho người đọc (dùng để thử)."""
    print(f"Câu hỏi: {goi['cau_hoi']}   ({goi['thoi_gian']} s)")
    print("Thực thể:", ", ".join(f"{t['ten']} ({t['loai']})" for t in goi["thuc_the"]) or "—")
    for n in goi["nguong"]:
        print(f"  [{n['ma']}] {n['xet_nghiem']} {n['gia_tri']} vượt [{n['nguong']}] → {n['goi_y']} "
              f"({n['tai_lieu'][:22]}…, tr.{n['trang']})")
    for g in goi["su_that"]:
        print(f"  [{g['ma']}] {g['cau']}  (tr.{g['trang']})")
    for d in goi["doan_van"]:
        print(f"  [{d['ma']}] {d['tai_lieu'][:30]}…, tr.{d['trang']} "
              f"(rerank {d.get('diem_rerank', 0):.2f}): {d['noi_dung'][:110]}…")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    in_goi(goi_bang_chung("Người tiểu đường uống bia được không?"))
    print()
    from tools.patient_record_lookup import get_patient_record
    in_goi(goi_bang_chung("Tôi nên ăn uống thế nào?", get_patient_record("KG-000120")))
