"""Agent Advisor (ReAct): lập dàn ý → viết câu trả lời (stream) → tự kiểm tra → viết lại nếu chưa đạt.

Bộ tool riêng:
  viet_tra_loi   LLM viết câu trả lời CHỈ từ gói bằng chứng, trích mã [N1] [G1] [D1] [R] sau mỗi ý
  tu_kiem_tra    luật: mã trích có thật, mỗi ý có mã, dùng đủ bằng chứng chính trong dàn ý, độ dài vừa phải
"""
import re
import time

from agents.react import TOI_DA_VONG, quan_sat, suy_nghi
from tools.llm_client import hoi_llm_stream

LUAT = """Bạn là trợ lý tư vấn đái tháo đường, trả lời bằng tiếng Việt dễ hiểu cho người bệnh.
Luật bắt buộc:
1. CHỈ dùng thông tin trong phần BẰNG CHỨNG. Không thêm kiến thức ngoài.
2. Sau mỗi ý phải ghi mã bằng chứng trong ngoặc vuông, ví dụ [G1] hoặc [D2][N1].
   Gộp nhiều bằng chứng trong một ý thì ghi ĐỦ mã của từng bằng chứng (vd "võng mạc tăng sinh và không tăng sinh [G1][G2]").
3. Bằng chứng tiếng Anh thì diễn đạt lại bằng tiếng Việt, không dịch nguyên câu.
4. Không chẩn đoán bệnh. Chỉ số vượt ngưỡng chỉ là "gợi ý", cần bác sĩ khẳng định.
5. Nếu có chỉ số vượt ngưỡng đái tháo đường: nói rõ cần xét nghiệm lại lần 2 để khẳng định.
6. Không nêu liều thuốc. Không hứa chữa khỏi.
7. Nếu bằng chứng không đủ để trả lời: nói thẳng là tài liệu không đề cập.
8. Nói về nhóm nguy cơ thì dùng ĐÚNG nhóm của mô hình [R], không tự đặt mức khác.
9. Không suy diễn thêm về người dùng ngoài những gì có trong bằng chứng (vd không tự nói "đã bỏ thuốc").
10. Ngắn gọn: tối đa 6 gạch đầu dòng, khoảng 150 chữ; làm theo DÀN Ý nếu có.
11. HỒ SƠ NGƯỜI HỎI là dữ kiện về người đang hỏi (không cần trích mã). Nói về bản thân họ thì phải ĐÚNG hồ sơ
    (vd hut_thuoc = true nghĩa là đang hoặc từng hút; không tự nói "đã bỏ").
12. Có [R] và người dùng hỏi về nguy cơ / bản thân: ý ĐẦU TIÊN nêu nhóm nguy cơ của mô hình (+ kịch bản cải thiện nếu có);
    chỉ nêu các yếu tố người đó THỰC SỰ có; yếu tố họ không có thì không liệt kê.
13. Kịch bản cải thiện: nêu ĐÚNG từng kịch bản với ĐÚNG nhóm mô hình tính cho kịch bản đó, không gộp
    (vd "giảm BMI về 23 → nhóm thấp; chỉ bỏ thuốc → vẫn trung bình")."""

VAI_TRO = """Bạn là agent Advisor của trợ lý đái tháo đường. Đọc câu hỏi và bằng chứng, rồi chọn hành động:
- "viet": lập dàn ý và viết. tham_so {"dan_y": ["ý 1", "ý 2", ...], "ma_dung": ["G1", "D2", ...]}
  (dàn ý 3-6 ý, MỖI Ý TỐI ĐA 8 TỪ, chọn bằng chứng LIÊN QUAN NHẤT tới câu hỏi; có góp ý của Critic thì sửa đúng các lỗi đó)
- "viet_lai": bản nháp vừa viết chưa đạt (theo kết quả tự kiểm tra). tham_so {"gop_y": ["điều cần sửa"]}
- "ket_thuc": bản nháp đạt."""


def viet_bang_chung(goi, nguy_co=None):
    """Đổi gói bằng chứng thành văn bản có mã để đưa vào LLM."""
    dong = []
    if nguy_co and nguy_co.get("trang_thai") == "ok":
        yeu_to = ", ".join(f"{y['ten']} {y['anh_huong']} ×{y['gap_lan']}" for y in nguy_co["yeu_to"][:4])
        kich_ban = "; ".join(f"nếu {kb['thay_doi']} thì nhóm {kb['nhom']}" for kb in nguy_co.get("kich_ban", []))
        dong.append(f"[R] Mô hình Logistic Regression: nhóm nguy cơ {nguy_co['nhom']} "
                    f"(trong dữ liệu, {nguy_co['ty_le_mac_that_cua_nhom']}% người thuộc nhóm này mắc tiểu đường). "
                    f"Yếu tố ảnh hưởng: {yeu_to}."
                    + (f" Kịch bản cải thiện (mô hình tính): {kich_ban}." if kich_ban else "")
                    + (f" Nhận xét của agent Risk: {nguy_co['nhan_xet']}" if nguy_co.get("nhan_xet") else ""))
    for n in goi["nguong"]:
        luu_y = " Lưu ý: " + " ".join(n["luu_y"]) if n.get("luu_y") else ""
        dong.append(f"[{n['ma']}] {n['xet_nghiem']} = {n['gia_tri']} {n['don_vi']} nằm trong ngưỡng "
                    f"\"{n['nguong']}\" → gợi ý {n['goi_y']}.{luu_y} ({n['tai_lieu']}, tr.{n['trang']})")
    for g in goi["su_that"]:
        ly_do = f" Lý do: {g['ly_do']}" if g.get("ly_do") else ""
        dong.append(f"[{g['ma']}] {g['cau']}.{ly_do} ({g['tai_lieu']}, tr.{g['trang']})")
    for d in goi["doan_van"]:
        vi_tri = f"tr.{d['trang']}" if d.get("trang") else d.get("url", "web")
        dong.append(f"[{d['ma']}] ({d['tai_lieu']}, {vi_tri}) {d['noi_dung']}")
    return "\n".join(dong)


def mo_ta_ho_so(ho_so):
    """Hồ sơ người hỏi thành một dòng dễ đọc (dữ kiện, không phải bằng chứng)."""
    if not ho_so:
        return "(không có: câu hỏi kiến thức chung)"
    co_khong = lambda v: "có" if v else "không"
    phan = [ho_so.get("gioi_tinh"), f"{ho_so['tuoi']:.0f} tuổi" if ho_so.get("tuoi") else None,
            f"BMI {ho_so['bmi']}" if ho_so.get("bmi") else None,
            f"HbA1c {ho_so['hba1c']}%" if ho_so.get("hba1c") else None,
            f"tăng huyết áp: {co_khong(ho_so['tang_huyet_ap'])}" if "tang_huyet_ap" in ho_so else None,
            f"bệnh tim: {co_khong(ho_so['benh_tim'])}" if "benh_tim" in ho_so else None,
            f"hút thuốc (đang hoặc từng): {co_khong(ho_so['hut_thuoc'])}" if "hut_thuoc" in ho_so else None]
    return ", ".join(p for p in phan if p)


def ma_co_that(goi, nguy_co):
    co = {x["ma"] for x in goi["nguong"] + goi["su_that"] + goi["doan_van"]}
    if nguy_co and nguy_co.get("trang_thai") == "ok":
        co.add("R")
    return co


def tu_kiem_tra(tra_loi, goi, nguy_co, ma_dung):
    """Luật tự kiểm tra của Advisor (chạy tức thì)."""
    loi = []
    da_trich = set(re.findall(r"\[([NGDR]\d*)\]", tra_loi))
    bia = da_trich - ma_co_that(goi, nguy_co)
    if bia:
        loi.append(f"trích mã không có trong bằng chứng: {', '.join(sorted(bia))}")
    y = [d for d in tra_loi.splitlines() if d.strip().startswith(("-", "*", "•"))]
    khong_ma = [d.strip()[:40] for d in y if not re.search(r"\[[NGDR]\d*\]", d)]
    if khong_ma:
        loi.append(f"{len(khong_ma)} ý không có mã bằng chứng")
    thieu = [m for m in ma_dung if m in ma_co_that(goi, nguy_co) and m not in da_trich]
    if thieu:
        loi.append(f"dàn ý định dùng nhưng chưa trích: {', '.join(thieu)}")
    if len(y) > 7:
        loi.append(f"quá dài ({len(y)} ý)")
    return loi


def advisor_agent(cau_hoi, goi, nguy_co=None, gop_y_critic=None, bao_buoc=None, bao=None, ho_so=None):
    bao_buoc = bao_buoc or (lambda **_: None)
    bao = bao or (lambda **_: None)
    bang_chung = viet_bang_chung(goi, nguy_co)
    ho_so_chu = mo_ta_ho_so(ho_so)
    lich_su, vet, tra_loi, dan_y, ma_dung, so_lan_viet = [], [], "", [], [], 0
    if gop_y_critic:
        lich_su.append("(Critic trả về) lỗi cần sửa: " + "; ".join(gop_y_critic))

    for vong in range(1, TOI_DA_VONG + 1):
        du_lieu = f"CÂU HỎI: {cau_hoi}\nHỒ SƠ NGƯỜI HỎI: {ho_so_chu}\n\nBẰNG CHỨNG:\n{bang_chung}"
        if tra_loi:
            du_lieu += f"\n\nBẢN NHÁP VỪA VIẾT:\n{tra_loi}"
        hop_le = ["viet"] if not tra_loi else ["ket_thuc", "viet_lai"]
        kq = suy_nghi("Advisor", VAI_TRO, du_lieu, lich_su, hop_le, vong, bao,
                      mac_dinh=hop_le[0], toi_da_token=450)
        vet.append({"vong": vong, **kq})
        hd, ts = kq["hanh_dong"], kq["tham_so"]
        if hd == "ket_thuc" or (tra_loi and so_lan_viet >= 2):
            break
        if hd == "viet":
            dan_y = [str(x) for x in ts.get("dan_y", [])][:6]
            ma_dung = [str(x) for x in ts.get("ma_dung", [])]
        gop_y = [str(x) for x in ts.get("gop_y", [])] if hd == "viet_lai" else (gop_y_critic or [])

        # Hành động: viết (stream từng mảnh chữ lên giao diện)
        de_bai = f"CÂU HỎI: {cau_hoi}\nHỒ SƠ NGƯỜI HỎI: {ho_so_chu}\n\nBẰNG CHỨNG:\n{bang_chung}"
        if dan_y:
            de_bai += "\n\nDÀN Ý:\n- " + "\n- ".join(dan_y) + f"\nBằng chứng chính: {', '.join(ma_dung)}"
        if gop_y:
            de_bai += "\n\nPHẢI SỬA:\n- " + "\n- ".join(gop_y)
        t = time.time()
        bao_buoc(agent="Advisor", ham="viet_tra_loi",
                 tham_so={"dan_y": dan_y, "ma_dung": ma_dung, **({"gop_y": gop_y} if gop_y else {})})
        if so_lan_viet or gop_y_critic:
            bao(loai="viet_lai")
        tra_loi = ""
        for manh in hoi_llm_stream(de_bai, LUAT, toi_da=700):
            tra_loi += manh
            bao(loai="chu", chu=manh)
        so_lan_viet += 1
        bao_buoc(agent="Advisor", ham="viet_tra_loi", xong=True, giay=time.time() - t,
                 ket_qua=f"{len(tra_loi.split())} chữ")

        # Quan sát: tự kiểm tra bằng luật
        t = time.time()
        bao_buoc(agent="Advisor", ham="tu_kiem_tra", tham_so={"ma_dung": ma_dung})
        loi = tu_kiem_tra(tra_loi, goi, nguy_co, ma_dung)
        bao_buoc(agent="Advisor", ham="tu_kiem_tra", xong=True, giay=time.time() - t,
                 ket_qua="đạt" if not loi else "; ".join(loi))
        ghi = f"vòng {vong}: viết {len(tra_loi.split())} chữ; tự kiểm tra: " + ("đạt" if not loi else "; ".join(loi))
        lich_su.append(ghi)
        quan_sat("Advisor", vong, ghi, bao)
        if not loi:  # đánh giá bằng luật đã rõ là đạt → kết thúc vòng, Critic sẽ soát nội dung
            bao(loai="react", agent="Advisor", vong=vong + 1, giai_doan="suy_nghi", xong=True,
                danh_gia="Tự kiểm tra đạt: mã có thật, ý nào cũng có mã, đủ bằng chứng chính.",
                suy_nghi="Gửi bản nháp cho Critic soát nội dung.", hanh_dong="ket_thuc", tham_so={}, giay=0)
            vet.append({"vong": vong + 1, "hanh_dong": "ket_thuc", "danh_gia": "tự kiểm tra đạt (luật)"})
            break

    return {"tra_loi": tra_loi, "dan_y": dan_y, "react": vet}
