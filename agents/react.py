"""Khung ReAct dùng chung cho cả 5 agent.

Mỗi vòng:  Đánh giá (quan sát vừa rồi) → Suy nghĩ (cần làm gì) → Hành động (gọi tool) → Quan sát
Lặp tới khi agent chọn hành động kết thúc, tối đa TOI_DA_VONG vòng.

Tối ưu tốc độ:
- "Khởi động sẵn": tool chắc chắn phải chạy thì chạy trước, kết quả thành quan sát đầu tiên,
  nên thường chỉ cần 1 lần gọi LLM là agent đánh giá xong và kết thúc.
- Mỗi lần gọi LLM chỉ trả JSON ngắn (giới hạn số token).
"""
import time

from tools.llm_client import hoi_llm_json

TOI_DA_VONG = 3

DINH_DANG = """
Trả về DUY NHẤT một JSON:
{{"danh_gia": "<đánh giá quan sát mới nhất, TỐI ĐA 15 TỪ>",
  "suy_nghi": "<cần làm gì tiếp và vì sao, TỐI ĐA 15 TỪ>",
  "hanh_dong": "<một trong: {hop_le}>",
  "tham_so": {{...}}}}"""


def _im_lang(**_):
    pass


def suy_nghi(agent, vai_tro, du_lieu, lich_su, hanh_dong_hop_le, vong, bao=_im_lang,
             mac_dinh="ket_thuc", toi_da_token=350):
    """Một bước suy nghĩ của agent: LLM đánh giá quan sát, chọn hành động kế tiếp."""
    bao(loai="react", agent=agent, vong=vong, giai_doan="suy_nghi", xong=False)
    t = time.time()
    de_bai = (f"{vai_tro}\n\n{du_lieu}\n\nCÁC VÒNG TRƯỚC (hành động → quan sát):\n"
              f"{chr(10).join(lich_su) or '(chưa có)'}\n"
              + DINH_DANG.format(hop_le=", ".join(hanh_dong_hop_le)))
    try:
        kq = hoi_llm_json(de_bai, toi_da=toi_da_token)
    except Exception:
        kq = {}
    if kq.get("hanh_dong") not in hanh_dong_hop_le:  # LLM chọn bậy → dùng hành động mặc định an toàn
        kq["hanh_dong"] = mac_dinh
    kq.setdefault("tham_so", {})
    if not isinstance(kq["tham_so"], dict):
        kq["tham_so"] = {}
    bao(loai="react", agent=agent, vong=vong, giai_doan="suy_nghi", xong=True,
        danh_gia=kq.get("danh_gia", ""), suy_nghi=kq.get("suy_nghi", ""),
        hanh_dong=kq["hanh_dong"], tham_so=kq["tham_so"], giay=round(time.time() - t, 2))
    return kq


def quan_sat(agent, vong, noi_dung, bao=_im_lang):
    """Báo lên giao diện kết quả của hành động (quan sát)."""
    bao(loai="react", agent=agent, vong=vong, giai_doan="quan_sat", noi_dung=noi_dung)
    return noi_dung
