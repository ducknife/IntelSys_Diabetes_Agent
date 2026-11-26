"""Agent Supervisor (ReAct, kiêm Intake) và điều phối toàn luồng.

Bộ tool riêng:
  tra_ho_so         SQLite: lấy hồ sơ theo mã (KG-xxxxxx / BR-…)
  kiem_tra_chi_so   luật: đọc số ("1m55"), đổi đơn vị (mmol/L → mg/dL), bỏ số vô lý, tính BMI
Vòng ReAct: đánh giá tin nhắn + hồ sơ → tra hồ sơ / kiểm tra chỉ số → … → giao việc / từ chối.

Luồng: Supervisor → (Knowledge ‖ Risk) → Advisor → Critic → [Critic trả về → Advisor viết lại → Critic]
Mỗi agent tự chạy vòng ReAct của mình; mọi bước gửi lên giao diện qua bao(...).
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from agents.advisor import advisor_agent
from agents.critic import critic_agent
from agents.knowledge import knowledge_agent
from agents.react import TOI_DA_VONG, quan_sat, suy_nghi
from agents.risk import risk_agent
from tools.knowledge_retrieval import SO_UNG_VIEN, tim_doan_van
from tools.llm_client import EMBEDDING, RERANK
from tools.patient_record_lookup import get_patient_record

MAY = ThreadPoolExecutor(max_workers=8)  # chạy song song các việc chậm (gọi API)
MA_HO_SO = re.compile(r"\b(KG-\d{6}|BR-\d{2}-\d+)\b", re.I)
LOAI = ["kien_thuc", "ca_nhan", "nguy_co", "bo_sung", "ngoai_pham_vi"]

VAI_TRO = """Bạn là agent Supervisor của trợ lý đái tháo đường: hiểu tin nhắn, lập hồ sơ, rồi giao việc.
Loại câu hỏi:
- "kien_thuc": hỏi kiến thức chung (ăn uống, tập luyện, biến chứng, triệu chứng...), không nói về chỉ số của bản thân
- "ca_nhan": hỏi về tình trạng / chỉ số của chính mình (HbA1c, BMI, đường huyết, huyết áp...) hoặc có mã hồ sơ
- "nguy_co": hỏi bản thân có nguy cơ mắc tiểu đường không
- "bo_sung": chỉ đang trả lời câu hệ thống vừa hỏi để bổ sung thông tin
- "ngoai_pham_vi": không liên quan sức khoẻ / tiểu đường
Hành động:
- "kiem_tra_chi_so": tin nhắn có chỉ số về BẢN THÂN người dùng mà hồ sơ chưa có. tham_so {"chi_so": {...}}
   các trường (chỉ ghi điều người dùng NÓI RÕ, không đoán): gioi_tinh ("Nam"/"Nữ"), tuoi, can_nang (kg),
   chieu_cao (ghi đúng số người dùng nói, vd 1.55 hoặc 155), bmi, hba1c (%), duong_huyet_doi, duong_huyet_2h,
   huyet_ap_tam_thu, huyet_ap_tam_truong, tang_huyet_ap (true/false), benh_tim (true/false), hut_thuoc (true/false)
- "tra_ho_so": tin nhắn có mã hồ sơ chưa tra. tham_so {"ma_ho_so": "..."}
- "giao_viec": đã hiểu đủ. tham_so {"loai": "<loại câu hỏi>"}
- "tu_choi": ngoài phạm vi."""

# Khoảng hợp lý của từng chỉ số; ngoài khoảng thì bỏ và báo lại
KHOANG = {"tuoi": (1, 120), "can_nang": (20, 300), "chieu_cao": (100, 230), "bmi": (10, 70),
          "hba1c": (3, 20), "duong_huyet_doi": (40, 600), "duong_huyet_2h": (40, 800),
          "huyet_ap_tam_thu": (60, 260), "huyet_ap_tam_truong": (30, 160)}

HOI_LAI = {"gioi_tinh": "giới tính", "tuoi": "tuổi", "tang_huyet_ap": "có bị tăng huyết áp không",
           "benh_tim": "có bệnh tim không", "hut_thuoc": "có hút thuốc (hoặc từng hút) không",
           "bmi (hoặc cân nặng + chiều cao)": "cân nặng và chiều cao"}


def phien_moi():
    """Trạng thái một cuộc trò chuyện: hồ sơ tích luỹ dần, loại câu hỏi đang xử lý."""
    return {"ho_so": {}, "loai": None, "cau_hoi_goc": None, "dang_hoi": None}


def doc_so(gia_tri):
    """'1m55' → 1.55 · '6,8' → 6.8 · '80kg' → 80 · 68 → 68.0; không đọc được thì None."""
    if isinstance(gia_tri, (int, float)) and not isinstance(gia_tri, bool):
        return float(gia_tri)
    chu = re.sub(r"(\d)\s*m\s*(\d)", r"\1.\2", str(gia_tri).lower()).replace(",", ".")
    so = re.search(r"\d+(\.\d+)?", chu)
    return float(so.group()) if so else None


def kiem_tra_chi_so(chi_so):
    """Tool của Supervisor: đọc số, đổi đơn vị, bỏ số vô lý, tính BMI."""
    sach, canh_bao = {}, []
    for khoa, gia_tri in (chi_so or {}).items():
        if gia_tri is None or gia_tri == "":
            continue
        if khoa in KHOANG:
            gia_tri = doc_so(gia_tri)
            if gia_tri is None:
                continue
            if khoa == "chieu_cao" and gia_tri < 3:
                gia_tri *= 100                     # 1.55 m → 155 cm
            if khoa.startswith("duong_huyet") and gia_tri < 35:
                gia_tri = round(gia_tri * 18)      # mmol/L → mg/dL
            thap, cao = KHOANG[khoa]
            if not thap <= gia_tri <= cao:
                canh_bao.append(f"Bỏ qua {khoa} = {gia_tri} (ngoài khoảng hợp lý {thap}–{cao})")
                continue
        sach[khoa] = gia_tri
    if "bmi" not in sach and "can_nang" in sach and "chieu_cao" in sach:
        sach["bmi"] = round(sach["can_nang"] / (sach["chieu_cao"] / 100) ** 2, 1)
    return sach, canh_bao


lam_sach_chi_so = kiem_tra_chi_so  # tên cũ, giữ để code khác vẫn chạy


def _im_lang(**_):
    pass


def supervisor_agent(tin_nhan, phien, ho_so_form=None, bao_buoc=_im_lang, bao=_im_lang):
    """Vòng ReAct của Supervisor. Trả về loại câu hỏi, câu hỏi cần xử lý và hồ sơ."""
    ho_so, canh_bao, lich_su, vet = dict(phien["ho_so"]), [], [], []
    da_tra = set()

    def goi_tool(ham, tham_so, chay, tom_tat):
        t = time.time()
        bao_buoc(agent="Supervisor", ham=ham, tham_so=tham_so)
        kq = chay()
        bao_buoc(agent="Supervisor", ham=ham, xong=True, giay=time.time() - t, ket_qua=tom_tat(kq))
        return kq

    def tra(ma):
        da_tra.add(ma.upper())
        hs = goi_tool("tra_ho_so", {"ma_ho_so": ma.upper()}, lambda: get_patient_record(ma.upper()),
                      lambda r: "không tìm thấy" if r is None else
                      f"{r['gioi_tinh']}, {r['tuoi']:.0f} tuổi, BMI {r['bmi']}, HbA1c {r['hba1c']}")
        if hs is None:
            canh_bao.append(f"Không tìm thấy hồ sơ {ma}")
            return f"tra_ho_so({ma}) → không tìm thấy"
        ho_so.clear()
        ho_so.update(hs)
        return f"tra_ho_so({ma}) → {hs}"

    def kiem_tra(chi_so):
        sach, cb = goi_tool("kiem_tra_chi_so", chi_so, lambda: kiem_tra_chi_so(chi_so),
                            lambda kq: f"hợp lệ: {', '.join(kq[0]) or 'không'}"
                            + (f"; bỏ: {'; '.join(kq[1])}" if kq[1] else ""))
        ho_so.update(sach)
        canh_bao.extend(cb)
        return f"kiem_tra_chi_so → hợp lệ {sach}" + (f"; bỏ {cb}" if cb else "")

    # Quan sát đầu (khởi động sẵn): có mã thì tra luôn; có form thì kiểm tra luôn
    ma = MA_HO_SO.search(tin_nhan) or MA_HO_SO.search(str((ho_so_form or {}).get("ma_ho_so", "")))
    if ma:
        lich_su.append("(khởi động) " + tra(ma.group(1)))
    if ho_so_form:
        lich_su.append("(khởi động, form) " + kiem_tra({k: v for k, v in ho_so_form.items() if k != "ma_ho_so"}))
    for ghi in lich_su:
        quan_sat("Supervisor", 0, ghi[:300], bao)

    loai = None
    for vong in range(1, TOI_DA_VONG + 1):
        ngu_canh = f'\nCÂU HỆ THỐNG VỪA HỎI NGƯỜI DÙNG: "{phien["dang_hoi"]}"' if phien["dang_hoi"] else ""
        du_lieu = (f"TIN NHẮN: {tin_nhan}{ngu_canh}\nHỒ SƠ HIỆN CÓ: "
                   f"{json.dumps(ho_so, ensure_ascii=False, default=str) if ho_so else '(trống)'}")
        hop_le = ["kiem_tra_chi_so", "tra_ho_so", "giao_viec", "tu_choi"] if vong < TOI_DA_VONG \
            else ["giao_viec", "tu_choi"]
        kq = suy_nghi("Supervisor", VAI_TRO, du_lieu, lich_su, hop_le, vong, bao,
                      mac_dinh="giao_viec", toi_da_token=450)
        vet.append({"vong": vong, **kq})
        hd, ts = kq["hanh_dong"], kq["tham_so"]
        if hd == "giao_viec":
            loai = ts.get("loai") if ts.get("loai") in LOAI else "kien_thuc"
            break
        if hd == "tu_choi":
            loai = "ngoai_pham_vi"
            break
        if hd == "tra_ho_so" and ts.get("ma_ho_so") and str(ts["ma_ho_so"]).upper() not in da_tra:
            ghi = tra(str(ts["ma_ho_so"]))
        elif hd == "kiem_tra_chi_so" and isinstance(ts.get("chi_so"), dict) and ts["chi_so"]:
            ghi = kiem_tra(ts["chi_so"])
            if ho_so_form:  # số người dùng tự điền trong form được ưu tiên hơn số LLM tách từ câu chat
                ho_so.update(kiem_tra_chi_so({k: v for k, v in ho_so_form.items() if k != "ma_ho_so"})[0])
        else:
            ghi = f"{hd}: không có gì mới để làm"
        lich_su.append(f"vòng {vong}: {ghi}")
        quan_sat("Supervisor", vong, ghi[:300], bao)
    loai = loai or "kien_thuc"

    # Luật đỡ LLM: có mã hồ sơ hoặc có form thì chắc chắn là câu hỏi về bản thân
    if (ma or ho_so_form) and loai in ("kien_thuc", "ngoai_pham_vi"):
        loai = "ca_nhan"
    phien["ho_so"] = ho_so
    if loai == "bo_sung" and phien["loai"]:   # người dùng trả lời câu hỏi bổ sung → quay lại câu gốc
        loai, cau_hoi = phien["loai"], phien["cau_hoi_goc"]
    else:
        cau_hoi = tin_nhan
        phien["loai"], phien["cau_hoi_goc"] = loai, tin_nhan
    phien["dang_hoi"] = None
    return {"loai": loai, "cau_hoi": cau_hoi, "ho_so": ho_so or None, "canh_bao": canh_bao, "react": vet}


def chat(tin_nhan, phien, ho_so_form=None, bao=_im_lang):
    """Xử lý một tin nhắn qua 5 agent. Trả về câu trả lời + mọi thứ giao diện cần."""
    nhat_ky = []

    def bao_buoc(**k):
        """Sự kiện gọi tool (bắt đầu / xong) của mọi agent."""
        if k.get("xong"):
            k["giay"] = round(k.get("giay", 0), 2)
            nhat_ky.append({"agent": k["agent"], "ham": k["ham"], "ket_qua": k.get("ket_qua", ""),
                            "giay": k["giay"]})
        bao(loai="buoc", **k)

    def chay_rag(cau_hoi):
        t = time.time()
        bao_buoc(agent="Knowledge", ham="tim_doan_van",
                 tham_so={"cau_hoi": cau_hoi, "k": SO_UNG_VIEN, "embedding": EMBEDDING.split("/")[-1],
                          "rerank": RERANK.split("/")[-1]})
        ket_qua = tim_doan_van(cau_hoi)
        bao_buoc(agent="Knowledge", ham="tim_doan_van", xong=True, giay=time.time() - t,
                 ket_qua=f"{len(ket_qua)} đoạn văn (vector {SO_UNG_VIEN} → rerank → {len(ket_qua)})")
        return ket_qua

    # 0. Tìm đoạn văn (RAG) chỉ cần câu hỏi → khởi động ngay, song song với Supervisor
    viec_doan = MAY.submit(chay_rag, tin_nhan)

    # 1. SUPERVISOR (ReAct)
    sv = supervisor_agent(tin_nhan, phien, ho_so_form, bao_buoc, bao)
    loai, cau_hoi, ho_so, canh_bao = sv["loai"], sv["cau_hoi"], sv["ho_so"], sv["canh_bao"]
    if cau_hoi != tin_nhan:
        viec_doan = MAY.submit(chay_rag, cau_hoi)  # trả lời bổ sung → tìm lại theo câu gốc
    goi_agent = {"kien_thuc": "Knowledge", "ca_nhan": "Knowledge + Risk",
                 "nguy_co": "Risk + Knowledge", "ngoai_pham_vi": "không gọi agent nào"}[loai]
    bao(loai="dieu_phoi", tu="Supervisor", toi=goi_agent, loai_cau_hoi=loai, ho_so=ho_so)

    if loai == "ngoai_pham_vi":
        tra_loi = ("Mình chỉ hỗ trợ các câu hỏi về đái tháo đường (tiểu đường): chế độ ăn, "
                   "tập luyện, chỉ số xét nghiệm, nguy cơ và biến chứng.")
        bao(loai="chu", chu=tra_loi)
        return {"tra_loi": tra_loi, "loai": loai, "nhat_ky": nhat_ky, "canh_bao": canh_bao}

    # 2. KNOWLEDGE ‖ RISK: mỗi agent tự chạy vòng ReAct, song song
    viec_kb = MAY.submit(knowledge_agent, cau_hoi, ho_so if loai != "kien_thuc" else None,
                         viec_doan, bao_buoc, bao)
    viec_risk = MAY.submit(risk_agent, ho_so, bao_buoc, bao) \
        if loai in ("nguy_co", "ca_nhan") and ho_so else None
    goi = viec_kb.result()
    nguy_co = viec_risk.result() if viec_risk else None
    bao(loai="goi", goi=goi, ho_so=ho_so, nguy_co=nguy_co)

    # Supervisor đánh giá kết quả Risk: hỏi nguy cơ mà thiếu thông tin → hỏi lại người dùng
    if loai == "nguy_co" and (not nguy_co or nguy_co["trang_thai"] == "thieu_thong_tin"):
        thieu = nguy_co["thieu"] if nguy_co else list(HOI_LAI)
        hoi = ("Để ước tính nguy cơ, bạn cho mình biết thêm: " + "; ".join(HOI_LAI[x] for x in thieu)
               + "? (Bạn cũng có thể điền vào form chỉ số bên cạnh.)")
        bao(loai="react", agent="Supervisor", vong="đánh giá", giai_doan="suy_nghi", xong=True,
            danh_gia=f"Risk báo hồ sơ thiếu: {', '.join(thieu)}", suy_nghi="Không đoán bừa, hỏi lại người dùng.",
            hanh_dong="hoi_lai", tham_so={"thieu": thieu}, giay=0)
        phien["dang_hoi"] = hoi
        bao(loai="chu", chu=hoi)
        return {"tra_loi": hoi, "loai": loai, "can_bo_sung": thieu, "ho_so": ho_so,
                "goi": goi, "nhat_ky": nhat_ky, "canh_bao": canh_bao}
    if nguy_co and nguy_co["trang_thai"] != "ok":
        nguy_co = None    # có hồ sơ nhưng chưa đủ cho mô hình: bỏ qua, vẫn trả lời bằng KG

    # 3. ADVISOR (ReAct) → 4. CRITIC (ReAct) → Critic trả về thì Advisor viết lại 1 lần
    adv = advisor_agent(cau_hoi, goi, nguy_co, None, bao_buoc, bao, ho_so)
    cri = critic_agent(adv["tra_loi"], goi, nguy_co, bao_buoc, bao, ho_so)
    if not cri["dat"]:
        bao(loai="tra_ve", tu="Critic", toi="Advisor", gop_y=cri["gop_y"])
        adv = advisor_agent(cau_hoi, goi, nguy_co, cri["gop_y"], bao_buoc, bao, ho_so)
        cri = critic_agent(adv["tra_loi"], goi, nguy_co, bao_buoc, bao, ho_so)

    return {"tra_loi": adv["tra_loi"], "loai": loai, "ho_so": ho_so, "nguy_co": nguy_co, "goi": goi,
            "canh_bao": canh_bao, "loi_con_lai": cri["gop_y"], "critic_dat": cri["dat"], "nhat_ky": nhat_ky}
