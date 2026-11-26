"""Agent Knowledge (ReAct): gom bằng chứng từ KG (cạnh, ngưỡng) và RAG (đoạn văn).

Quan sát đầu (khởi động sẵn): 4 tool chạy song song → gói bằng chứng ban đầu.
Mỗi vòng LLM đánh giá gói: đủ chưa, thiếu gì → tìm thêm đoạn văn / lấy thêm cạnh / kết thúc (bỏ bằng chứng lạc đề).
"""
import time

from agents.react import TOI_DA_VONG, quan_sat, suy_nghi
from tools.knowledge_retrieval import goi_bang_chung, lay_canh, tim_doan_van, tim_thuc_the

VAI_TRO = """Bạn là agent Knowledge của trợ lý đái tháo đường. Nhiệm vụ: kiểm tra GÓI BẰNG CHỨNG đã đủ để
trả lời câu hỏi chưa. Hành động được phép:
- "ket_thuc": đủ rồi. tham_so {"bo": [mã bằng chứng G/D lạc đề cần bỏ]} (để trống nếu giữ hết)
- "tim_them_doan_van": thiếu thông tin. tham_so {"truy_van": "<câu truy vấn mới, ngắn, có thể tiếng Anh>"}
- "lay_them_canh": cần quan hệ của một khái niệm khác. tham_so {"thuc_the": "<tên khái niệm>"}
Chỉ tìm thêm khi THẬT SỰ thiếu; câu hỏi đã có bằng chứng trực tiếp thì kết thúc ngay."""

TOI_DA_DOAN = 7
TOI_DA_SU_THAT = 25


def danh_so(goi):
    """Đánh lại mã [N1] [G1] [D1] theo thứ tự hiện tại."""
    for tien_to, khoa in (("N", "nguong"), ("G", "su_that"), ("D", "doan_van")):
        for i, x in enumerate(goi[khoa], 1):
            x["ma"] = f"{tien_to}{i}"


def tom_tat(goi):
    """Viết gói bằng chứng thành vài dòng ngắn cho LLM đọc."""
    dong = [f"[{n['ma']}] {n['xet_nghiem']} = {n['gia_tri']} → ngưỡng {n['nguong']} → {n['goi_y']}"
            for n in goi["nguong"]]
    dong += [f"[{g['ma']}] {g['cau']}" for g in goi["su_that"]]
    dong += [f"[{d['ma']}] ({'tr.' + str(d['trang']) if d.get('trang') else 'web'}) {d['noi_dung'][:220]}…"
             for d in goi["doan_van"]]
    return "\n".join(dong) or "(gói rỗng)"


def knowledge_agent(cau_hoi, ho_so=None, viec_doan=None, bao_buoc=None, bao=None):
    bao_buoc = bao_buoc or (lambda **_: None)
    bao = bao or (lambda **_: None)

    def goi_tool(ham, tham_so, chay):
        t = time.time()
        bao_buoc(agent="Knowledge", ham=ham, tham_so=tham_so)
        ket_qua = chay()
        bao_buoc(agent="Knowledge", ham=ham, xong=True, giay=time.time() - t,
                 ket_qua=f"{len(ket_qua)} kết quả")
        return ket_qua

    # Quan sát đầu: 4 tool khởi động sẵn (song song)
    goi = goi_bang_chung(cau_hoi, ho_so, viec_doan, bao_buoc)
    lich_su = [f"(khởi động) 4 tool → {len(goi['nguong'])} ngưỡng, {len(goi['su_that'])} cạnh, "
               f"{len(goi['doan_van'])} đoạn văn"]
    quan_sat("Knowledge", 0, lich_su[0], bao)
    vet = []

    for vong in range(1, TOI_DA_VONG + 1):
        du_lieu = f"CÂU HỎI: {cau_hoi}\n\nGÓI BẰNG CHỨNG:\n{tom_tat(goi)}"
        kq = suy_nghi("Knowledge", VAI_TRO, du_lieu, lich_su,
                      ["ket_thuc", "tim_them_doan_van", "lay_them_canh"], vong, bao)
        vet.append({"vong": vong, **kq})
        hd, ts = kq["hanh_dong"], kq["tham_so"]

        if hd == "ket_thuc" or vong == TOI_DA_VONG:
            bo = {m for m in ts.get("bo", []) if isinstance(m, str) and m[:1] in "GD"} if hd == "ket_thuc" else set()
            # không bỏ quá nửa gói: tránh LLM xoá nhầm gần hết bằng chứng
            if bo and len(bo) <= (len(goi["su_that"]) + len(goi["doan_van"])) // 2:
                goi["su_that"] = [g for g in goi["su_that"] if g["ma"] not in bo]
                goi["doan_van"] = [d for d in goi["doan_van"] if d["ma"] not in bo]
                quan_sat("Knowledge", vong, f"bỏ {len(bo)} bằng chứng lạc đề: {', '.join(sorted(bo))}", bao)
            break

        if hd == "tim_them_doan_van" and ts.get("truy_van"):
            moi = goi_tool("tim_doan_van", {"truy_van": ts["truy_van"]}, lambda: tim_doan_van(ts["truy_van"]))
            co_san = {d["id"] for d in goi["doan_van"]}
            them = [d for d in moi if d["id"] not in co_san][:max(0, TOI_DA_DOAN - len(goi["doan_van"]))]
            goi["doan_van"] += them
            ghi = f"tim_doan_van(\"{ts['truy_van']}\") → thêm {len(them)} đoạn mới"
        elif hd == "lay_them_canh" and ts.get("thuc_the"):
            thuc_the = goi_tool("tim_thuc_the", {"cau_hoi": ts["thuc_the"]}, lambda: tim_thuc_the(ts["thuc_the"]))
            canh = goi_tool("lay_canh", {"ids": [x["id"] for x in thuc_the]},
                            lambda: lay_canh([x["id"] for x in thuc_the], cau_hoi)) if thuc_the else []
            co_san = {(g["id_a"], g["kieu"], g["id_b"]) for g in goi["su_that"]}
            them = [g for g in canh if (g["id_a"], g["kieu"], g["id_b"]) not in co_san]
            them = them[:max(0, TOI_DA_SU_THAT - len(goi["su_that"]))]
            goi["su_that"] += them
            goi["thuc_the"] += [x for x in thuc_the if x["id"] not in {t["id"] for t in goi["thuc_the"]}]
            ghi = f"lay_them_canh(\"{ts['thuc_the']}\") → thêm {len(them)} cạnh mới"
        else:
            ghi = f"{hd}: thiếu tham số, bỏ qua"
        danh_so(goi)
        lich_su.append(f"vòng {vong}: {ghi}")
        quan_sat("Knowledge", vong, ghi, bao)

    danh_so(goi)
    goi["react"] = vet
    return goi
