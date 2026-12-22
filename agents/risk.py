"""Agent Risk (ReAct): dự đoán nguy cơ bằng mô hình ML, đánh giá kết quả, thử kịch bản cải thiện.

Bộ tool riêng:
  kiem_tra_ho_so          đủ trường bắt buộc chưa, tuổi trong phạm vi mô hình không
  predict_diabetes_risk   mạng nơ-ron MLP → nhóm nguy cơ + yếu tố
  thu_thay_doi            chạy lại mô hình với yếu tố thay đổi được (BMI, hút thuốc) → nguy cơ đổi thế nào
"""
import re
import time

from agents.react import TOI_DA_VONG, quan_sat, suy_nghi
from tools.diabetes_risk_predictor import predict_diabetes_risk

BAT_BUOC = ["gioi_tinh", "tuoi", "tang_huyet_ap", "benh_tim", "hut_thuoc"]
DUOC_THAY_DOI = {"bmi", "hut_thuoc"}  # yếu tố người dùng tự cải thiện được
BMI_MUC_TIEU = 23  # trên mức này mới có gì để giảm

VAI_TRO = """Bạn là agent Risk của trợ lý đái tháo đường. Mạng nơ-ron MLP dự đoán nhóm nguy cơ từ 6 chỉ số
(giới, tuổi, BMI, tăng huyết áp, bệnh tim, hút thuốc); KHÔNG dùng HbA1c hay đường huyết.
Đánh giá kết quả trong QUAN SÁT rồi chọn hành động:
- "thu_thay_doi": xem nguy cơ đổi thế nào nếu cải thiện yếu tố thay đổi được. Thử TẤT CẢ kịch bản cần thiết trong MỘT lần:
   tham_so {"kich_ban": [{"bmi": 23}, {"hut_thuoc": false}, {"bmi": 23, "hut_thuoc": false}]}
   (chỉ thử yếu tố có trong CÒN THỬ ĐƯỢC)
- "hoi_lai": hồ sơ thiếu trường bắt buộc. tham_so {"thieu": [tên trường]}
- "ket_thuc": xong. tham_so {"nhan_xet": "<1 câu LƯU Ý cho Advisor, vd: HbA1c không phải đầu vào mô hình; tăng huyết áp không tự thay đổi được. KHÔNG nêu tên nhóm nguy cơ (nhóm do mô hình báo)>"}
CHỈ "bmi" và "hut_thuoc" thay đổi được; tuổi, giới, tăng huyết áp, bệnh tim KHÔNG thử thay đổi.
Chỉ thử yếu tố đang làm TĂNG nguy cơ, mỗi kịch bản một lần; thử xong thì kết thúc.
Nhận xét phải nói đúng: nhóm HIỆN TẠI là nhóm mô hình trả về; kịch bản chỉ là "nếu… thì…"."""


def kiem_tra_ho_so(ho_so):
    """Hồ sơ đủ để chạy mô hình chưa? Trả về danh sách thiếu và lý do ngoài phạm vi (nếu có)."""
    thieu = [t for t in BAT_BUOC if ho_so.get(t) is None]
    if not ho_so.get("bmi") and not (ho_so.get("can_nang") and ho_so.get("chieu_cao")):
        thieu.append("bmi (hoặc cân nặng + chiều cao)")
    ngoai = None if thieu or 18 <= ho_so["tuoi"] <= 100 else "Mô hình chỉ học trên người từ 18 đến 100 tuổi"
    return thieu, ngoai


def con_cai_thien_duoc(ho_so, bmi):
    """Yếu tố còn chỗ để cải thiện: đang hút thuốc thì có thể bỏ, BMI trên mục tiêu thì có thể giảm."""
    con = set()
    if ho_so.get("hut_thuoc"):
        con.add("hut_thuoc")
    if bmi > BMI_MUC_TIEU:
        con.add("bmi")
    return con


def kich_ban_co_nghia(yeu_cau, con, bmi):
    """Giữ lại thay đổi thật sự là cải thiện: bỏ thuốc, hoặc BMI giảm xuống (không thấp hơn 18,5)."""
    sach = {}
    if "hut_thuoc" in con and yeu_cau.get("hut_thuoc") is False:
        sach["hut_thuoc"] = False
    moi = yeu_cau.get("bmi")
    if "bmi" in con and isinstance(moi, (int, float)) and 18.5 <= moi < bmi:
        sach["bmi"] = moi
    return sach


def doc_kich_ban(kb, nhom_hien_tai):
    """Một kịch bản thành câu tiếng Việt, vd: "giảm BMI về 23 thì chuyển sang nhóm thấp"."""
    viec = []
    if "bmi" in kb["thay_doi"]:
        viec.append(f"giảm BMI về {kb['thay_doi']['bmi']:g}".replace(".", ","))
    if "hut_thuoc" in kb["thay_doi"]:
        viec.append("bỏ thuốc lá")
    dau = "chỉ " if len(viec) == 1 else ""
    ket = f"vẫn ở nhóm {kb['nhom']}" if kb["nhom"] == nhom_hien_tai else f"chuyển sang nhóm {kb['nhom']}"
    return f"{dau}{' và '.join(viec)} thì {ket}"


def tom_kich_ban(nguy_co):
    """Mọi kịch bản mô hình đã tính, nối thành một câu."""
    return "; ".join(doc_kich_ban(kb, nguy_co["nhom"]) for kb in nguy_co.get("kich_ban", []))


def yeu_to_tang(nguy_co):
    """Các yếu tố đang làm TĂNG nguy cơ của người này (điều cần nói với họ)."""
    return ", ".join(f"{y['ten']} ×{y['gap_lan']}" for y in nguy_co.get("yeu_to", [])
                     if y["anh_huong"] == "tăng") or "không có yếu tố nổi bật"


def thu_thay_doi(ho_so, thay_doi):
    """Chạy lại mô hình với vài yếu tố đổi giá trị (chỉ yếu tố thay đổi được)."""
    moi = {**ho_so, **{k: v for k, v in thay_doi.items() if k in DUOC_THAY_DOI}}
    kq = predict_diabetes_risk(moi)  # mô hình dùng "bmi" trước, nên BMI mới được áp dụng
    return {"thay_doi": {k: v for k, v in thay_doi.items() if k in DUOC_THAY_DOI},
            "nhom": kq["nhom"], "diem_mo_hinh": kq["diem_mo_hinh"]}


def risk_agent(ho_so, bao_buoc=None, bao=None):
    bao_buoc = bao_buoc or (lambda **_: None)
    bao = bao or (lambda **_: None)

    def goi_tool(ham, tham_so, chay, tom_tat):
        t = time.time()
        bao_buoc(agent="Risk", ham=ham, tham_so=tham_so)
        kq = chay()
        bao_buoc(agent="Risk", ham=ham, xong=True, giay=time.time() - t, ket_qua=tom_tat(kq))
        return kq

    # Quan sát đầu (khởi động sẵn): kiểm tra hồ sơ, đủ thì chạy mô hình luôn
    thieu, ngoai = goi_tool("kiem_tra_ho_so", {"truong": sorted(k for k, v in ho_so.items() if v is not None)},
                            lambda: kiem_tra_ho_so(ho_so),
                            lambda kq: f"thiếu: {', '.join(kq[0])}" if kq[0] else (kq[1] or "đủ trường"))
    if ngoai:
        return {"trang_thai": "ngoai_pham_vi", "ly_do": ngoai}
    ket_qua = None
    if not thieu:
        ket_qua = goi_tool("predict_diabetes_risk", {k: ho_so.get(k) for k in BAT_BUOC + ["bmi"]},
                           lambda: predict_diabetes_risk(ho_so), lambda kq: f"nhóm {kq['nhom']}")
        lich_su = [f"(khởi động) mô hình: nhóm {ket_qua['nhom']} (điểm {ket_qua['diem_mo_hinh']}); yếu tố: "
                   + ", ".join(f"{y['ten']} {y['anh_huong']} ×{y['gap_lan']}" for y in ket_qua["yeu_to"])]
    else:
        lich_su = [f"(khởi động) hồ sơ thiếu: {', '.join(thieu)}"]
    quan_sat("Risk", 0, lich_su[0], bao)

    kich_ban, nhan_xet, vet, da_thu = [], "", [], []
    con_thu = con_cai_thien_duoc(ho_so, ket_qua["bmi"]) if ket_qua else set()
    con_ban_dau = set(con_thu)
    for vong in range(1, TOI_DA_VONG + 1):
        du_lieu = f"HỒ SƠ: {ho_so}\nCÒN THỬ ĐƯỢC: {sorted(con_thu) or 'không còn'}"
        # còn yếu tố cải thiện được mà chưa thử → được thử; hết thì chỉ còn kết thúc
        hop_le = ["hoi_lai"] if thieu else (["thu_thay_doi", "ket_thuc"] if con_thu and vong < TOI_DA_VONG
                                             else ["ket_thuc"])
        kq = suy_nghi("Risk", VAI_TRO, du_lieu, lich_su, hop_le, vong, bao, mac_dinh=hop_le[-1])
        vet.append({"vong": vong, **kq})
        hd, ts = kq["hanh_dong"], kq["tham_so"]
        if thieu:  # thiếu trường thì chỉ có thể hỏi lại, không đoán bừa
            return {"trang_thai": "thieu_thong_tin", "thieu": thieu, "react": vet}
        if hd == "thu_thay_doi" and vong < TOI_DA_VONG:
            ds = ts.get("kich_ban") or ([ts["thay_doi"]] if isinstance(ts.get("thay_doi"), dict) else [])
            ket = []
            for kb_yeu_cau in [x for x in ds if isinstance(x, dict)][:3]:
                kb_hop_le = kich_ban_co_nghia(kb_yeu_cau, con_ban_dau, ket_qua["bmi"])
                if not kb_hop_le or kb_hop_le in da_thu:
                    continue
                da_thu.append(kb_hop_le)
                con_thu = con_thu - set(kb_hop_le)
                kb = goi_tool("thu_thay_doi", kb_hop_le, lambda: thu_thay_doi(ho_so, kb_hop_le),
                              lambda r: f"nhóm {r['nhom']} (điểm {r['diem_mo_hinh']})")
                kich_ban.append(kb)
                ket.append(f"{doc_kich_ban(kb, ket_qua['nhom'])} (điểm {kb['diem_mo_hinh']})")
            ghi = "thu_thay_doi: " + ("; ".join(ket) if ket else "không có kịch bản cải thiện nào hợp lệ, bỏ qua")
            lich_su.append(f"vòng {vong}: {ghi}")
            quan_sat("Risk", vong, ghi, bao)
            continue
        nhan_xet = str(ts.get("nhan_xet", "")) if hd == "ket_thuc" else ""
        # Con số thuộc về mô hình: nhận xét nêu nhóm khác nhóm mô hình trả về thì bỏ, tránh LLM đọc nhầm kịch bản
        nhom_khac = {"thấp", "trung bình", "cao"} - {ket_qua["nhom"]}
        if any(re.search(rf"nhóm[^.;]*\b{n}\b", nhan_xet, re.I) for n in nhom_khac):
            quan_sat("Risk", vong, f"bỏ nhận xét vì nêu sai nhóm (mô hình: {ket_qua['nhom']}): {nhan_xet[:80]}", bao)
            nhan_xet = ""
        break

    return {"trang_thai": "ok", **ket_qua, "kich_ban": kich_ban, "nhan_xet": nhan_xet, "react": vet}
