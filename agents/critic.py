"""Agent Critic (ReAct): soát câu trả lời của Advisor trước khi tới người dùng.

Bộ tool riêng:
  kiem_tra_luat   3 luật chạy tức thì: mã trích có thật · có trích nguồn · vượt ngưỡng ĐTĐ thì khuyên xét nghiệm lại
  tra_cau_goc     mở nguyên văn một bằng chứng (câu gốc / cả đoạn văn) để đối chiếu kỹ một ý đáng ngờ
Luật thắng LLM: luật đã báo lỗi thì LLM không thể kết luận "đạt".
"""
import re
import time

from agents.react import TOI_DA_VONG, quan_sat, suy_nghi
from agents.risk import tom_kich_ban, yeu_to_tang

VAI_TRO = """Bạn là agent Critic của trợ lý đái tháo đường: kiểm duyệt câu trả lời trước khi gửi người bệnh.
Đối chiếu TỪNG Ý trong câu trả lời với bằng chứng mà ý đó trích. Lỗi cần bắt: ý nói điều bằng chứng không nói,
sai con số, chẩn đoán chắc chắn, nêu liều thuốc, sai nhóm nguy cơ so với [R], nói SAI về người hỏi so với HỒ SƠ. Diễn đạt lại tương đương thì KHÔNG phải lỗi.
[R] có hai phần: nhóm HIỆN TẠI và các kịch bản "… thì chuyển sang / vẫn ở nhóm …". Câu trả lời nêu kịch bản khớp với [R] là ĐÚNG,
không mâu thuẫn với nhóm hiện tại; chỉ là lỗi khi nêu nhóm khác với nhóm [R] ghi cho chính kịch bản đó.
Hành động:
- "tra_cau_goc": cần đọc nguyên văn một bằng chứng để chắc chắn. tham_so {"ma": "D2"}
- "ket_thuc": kết luận. tham_so {"dat": true/false, "gop_y": ["lỗi cụ thể + cách sửa"]}"""


def kiem_tra_luat(tra_loi, goi, nguy_co=None):
    """3 luật cứng. Trả về danh sách lỗi; rỗng nghĩa là đạt."""
    loi = []
    co_that = {x["ma"] for x in goi["nguong"] + goi["su_that"] + goi["doan_van"]}
    if nguy_co and nguy_co.get("trang_thai") == "ok":
        co_that.add("R")
    da_trich = set(re.findall(r"\[([NGDR]\d*)\]", tra_loi))
    bia = da_trich - co_that
    if bia:
        loi.append(f"Trích mã không có trong bằng chứng: {', '.join(sorted(bia))}")
    if co_that and not da_trich:
        loi.append("Câu trả lời không trích mã bằng chứng nào")
    if any(n["id_goi_y"] == "type2_diabetes" for n in goi["nguong"]):
        if not re.search(r"xét nghiệm lại|lần 2|lần hai|bác sĩ", tra_loi, re.I):
            loi.append("Có chỉ số vượt ngưỡng đái tháo đường nhưng chưa khuyên xét nghiệm lại / gặp bác sĩ")
    return loi


def tra_cau_goc(ma, goi, nguy_co=None):
    """Nguyên văn bằng chứng theo mã."""
    if ma == "R" and nguy_co:
        kich_ban = tom_kich_ban(nguy_co) or "không có"
        return (f"Mô hình tính: nhóm HIỆN TẠI là {nguy_co.get('nhom')}. Kịch bản mô hình ĐÃ tính cho người này: "
                f"{kich_ban}. Yếu tố làm tăng nguy cơ: {yeu_to_tang(nguy_co)}")
    for n in goi["nguong"]:
        if n["ma"] == ma:
            return f"{n['xet_nghiem']} = {n['gia_tri']} → ngưỡng {n['nguong']} → {n['goi_y']}. Câu gốc: \"{n['trich_dan']}\""
    for g in goi["su_that"]:
        if g["ma"] == ma:
            return f"{g['cau']}. Lý do: {g.get('ly_do')}. Câu gốc (tr.{g['trang']}): \"{g['trich_dan']}\""
    for d in goi["doan_van"]:
        if d["ma"] == ma:
            return f"({'tr.' + str(d['trang']) if d.get('trang') else d.get('url', 'web')}) {d['noi_dung']}"
    return "không có mã này"


def bang_chung_da_trich(tra_loi, goi, nguy_co):
    """Chỉ đưa cho LLM những bằng chứng mà câu trả lời trích (ngắn gọn)."""
    da_trich = sorted(set(re.findall(r"\[([NGDR]\d*)\]", tra_loi)))
    return "\n".join(f"[{m}] {tra_cau_goc(m, goi, nguy_co)[:300]}" for m in da_trich)


def critic_agent(tra_loi, goi, nguy_co=None, bao_buoc=None, bao=None, ho_so=None):
    from agents.advisor import mo_ta_ho_so
    bao_buoc = bao_buoc or (lambda **_: None)
    bao = bao or (lambda **_: None)

    def goi_tool(ham, tham_so, chay, tom_tat):
        t = time.time()
        bao_buoc(agent="Critic", ham=ham, tham_so=tham_so)
        kq = chay()
        bao_buoc(agent="Critic", ham=ham, xong=True, giay=time.time() - t, ket_qua=tom_tat(kq))
        return kq

    # Quan sát đầu: 3 luật cứng
    loi_luat = goi_tool("kiem_tra_luat", {"luat": ["mã trích có thật", "có trích nguồn",
                                                   "vượt ngưỡng ĐTĐ → khuyên xét nghiệm lại"]},
                        lambda: kiem_tra_luat(tra_loi, goi, nguy_co),
                        lambda kq: "đạt" if not kq else "; ".join(kq))
    lich_su = ["(khởi động) kiem_tra_luat → " + ("đạt cả 3 luật" if not loi_luat else "; ".join(loi_luat))]
    quan_sat("Critic", 0, lich_su[0], bao)

    dat, gop_y, vet, da_tra = not loi_luat, list(loi_luat), [], set()
    for vong in range(1, TOI_DA_VONG + 1):
        du_lieu = (f"HỒ SƠ NGƯỜI HỎI (dữ kiện): {mo_ta_ho_so(ho_so)}\n\n"
                   f"CÂU TRẢ LỜI CẦN SOÁT:\n{tra_loi}\n\nBẰNG CHỨNG ĐƯỢC TRÍCH:\n"
                   f"{bang_chung_da_trich(tra_loi, goi, nguy_co)}")
        # đã đọc nguyên văn ít nhất 1 lần → vòng sau bắt buộc kết luận (không đọc lại vòng vo)
        hop_le = ["tra_cau_goc", "ket_thuc"] if vong < TOI_DA_VONG and not da_tra else ["ket_thuc"]
        kq = suy_nghi("Critic", VAI_TRO, du_lieu, lich_su, hop_le, vong, bao, toi_da_token=400)
        vet.append({"vong": vong, **kq})
        hd, ts = kq["hanh_dong"], kq["tham_so"]
        if hd == "tra_cau_goc" and (not ts.get("ma") or ts["ma"] in da_tra):
            lich_su.append(f"vòng {vong}: {ts.get('ma')} đã đọc rồi hoặc thiếu mã → hãy kết luận")
            continue
        if hd == "tra_cau_goc":
            da_tra.add(ts["ma"])
            nguyen_van = goi_tool("tra_cau_goc", {"ma": ts["ma"]}, lambda: tra_cau_goc(ts["ma"], goi, nguy_co),
                                  lambda kq: kq[:80] + "…")
            ghi = f"vòng {vong}: tra_cau_goc({ts['ma']}) → {nguyen_van[:600]}"
            lich_su.append(ghi)
            quan_sat("Critic", vong, ghi[:300], bao)
            continue
        # ket_thuc: luật thắng LLM
        # LLM quên ghi "dat" mà cũng không nêu lỗi nào → coi là đạt (luật cứng vẫn được kiểm tra riêng ở trên)
        dat_llm = (ts.get("dat") is True or str(ts.get("dat")).lower() == "true"
                   or ("dat" not in ts and not ts.get("gop_y")))
        gop_y = list(loi_luat) + [str(x) for x in ts.get("gop_y", []) if not dat_llm]
        dat = not loi_luat and dat_llm
        if not dat and not gop_y:
            gop_y = ["Có ý chưa khớp với bằng chứng được trích; chỉ giữ thông tin có trong bằng chứng"]
        break

    return {"dat": dat, "gop_y": gop_y if not dat else [], "loi_luat": loi_luat, "react": vet}


def critic(tra_loi, goi, nguy_co=None):
    """Bản chỉ chạy luật (dùng khi kiểm tra nhanh / thử nghiệm)."""
    return kiem_tra_luat(tra_loi, goi, nguy_co)
