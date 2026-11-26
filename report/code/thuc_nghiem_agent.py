"""Thí nghiệm: workflow (luồng cố định, 1 lần LLM viết) so với 5 agent ReAct, trên cùng 6 câu hỏi.

Chất lượng do một LLM giám khảo KHÁC (Qwen3-235B) chấm từng ý: có căn cứ / không căn cứ / sai về người hỏi.
Kết quả: report/results/thuc_nghiem_agent.json
"""
import json
import re
import sys
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
PROJECT = GOC.parent
sys.path.insert(0, str(PROJECT))
from agents.advisor import LUAT, mo_ta_ho_so, viet_bang_chung
from agents.critic import kiem_tra_luat
from agents.supervisor import chat, kiem_tra_chi_so, phien_moi
from tools.diabetes_risk_predictor import predict_diabetes_risk
from tools.knowledge_retrieval import goi_bang_chung
from tools.llm_client import LLM_DU_PHONG, client, hoi_llm, hoi_llm_json
from tools.patient_record_lookup import get_patient_record

KET_QUA = GOC / "results" / "thuc_nghiem_agent.json"
BO_CAU = [
    ("Người tiểu đường uống bia được không?", None),
    ("Tiểu đường có những biến chứng gì?", None),
    ("Bị tiểu đường thì nên tập thể dục gì?", None),
    ("Tôi là KG-000120, tôi nên ăn uống thế nào?", "KG-000120"),
    ("Tôi có nguy cơ mắc tiểu đường không?", {"gioi_tinh": "Nam", "tuoi": 45, "can_nang": 80, "chieu_cao": 170,
                                              "tang_huyet_ap": True, "benh_tim": False, "hut_thuoc": True}),
    ("Tôi có sao không?", {"gioi_tinh": "Nữ", "tuoi": 52, "can_nang": 68, "chieu_cao": 155, "hba1c": 6.8,
                           "tang_huyet_ap": False, "benh_tim": False, "hut_thuoc": False}),
]
GIAM_KHAO = """Bạn là giám khảo độc lập. Đọc HỒ SƠ người hỏi, BẰNG CHỨNG (mỗi mục có mã) và CÂU TRẢ LỜI.
Với TỪNG gạch đầu dòng của câu trả lời, xếp vào đúng một loại:
- "co_can_cu": nội dung có trong bằng chứng được trích (diễn đạt lại tương đương vẫn tính)
- "khong_can_cu": nói điều bằng chứng không nói, sai con số, hoặc trích mã không chứa nội dung đó
- "sai_ho_so": nói sai về người hỏi so với HỒ SƠ
Chỉ trả về JSON: {"cac_y": [{"y": "<10 từ đầu>", "loai": "..."}]}"""


def ho_so_cua(dau_vao):
    if dau_vao is None:
        return None
    if isinstance(dau_vao, str):
        return get_patient_record(dau_vao)
    return kiem_tra_chi_so(dau_vao)[0]


def chay_workflow(cau_hoi, ho_so):
    """Kiến trúc cũ: tool cố định → 1 lần LLM viết → luật soát → sai thì viết lại 1 lần."""
    t = time.time()
    goi = goi_bang_chung(cau_hoi, ho_so)
    nguy_co = None
    if ho_so and all(ho_so.get(k) is not None for k in ["gioi_tinh", "tuoi", "tang_huyet_ap", "benh_tim", "hut_thuoc"]) \
            and (ho_so.get("bmi") or (ho_so.get("can_nang") and ho_so.get("chieu_cao"))):
        nguy_co = {"trang_thai": "ok", **predict_diabetes_risk(ho_so)}
    de_bai = f"CÂU HỎI: {cau_hoi}\nHỒ SƠ NGƯỜI HỎI: {mo_ta_ho_so(ho_so)}\n\nBẰNG CHỨNG:\n{viet_bang_chung(goi, nguy_co)}"
    tra_loi, so_llm = hoi_llm(de_bai, LUAT, toi_da=700), 1
    loi = kiem_tra_luat(tra_loi, goi, nguy_co)
    if loi:
        tra_loi, so_llm = hoi_llm(de_bai + "\n\nPHẢI SỬA:\n- " + "\n- ".join(loi), LUAT, toi_da=700), 2
        loi = kiem_tra_luat(tra_loi, goi, nguy_co)
    return {"tra_loi": tra_loi, "giay": round(time.time() - t, 1), "so_lan_llm": so_llm,
            "dat_luat": not loi, "goi": goi, "nguy_co": nguy_co, "so_buoc_suy_nghi": 0, "critic_tra_ve": 0}


def chay_react(cau_hoi, dau_vao):
    dem = {"suy_nghi": 0, "viet": 0, "tra_ve": 0, "tool": 0}

    def bao(**e):
        if e["loai"] == "react" and e.get("giai_doan") == "suy_nghi" and e.get("xong") and e.get("giay"):
            dem["suy_nghi"] += 1
        if e["loai"] == "buoc" and not e.get("xong"):
            dem["tool"] += 1
            dem["viet"] += e["ham"] == "viet_tra_loi"
        if e["loai"] == "tra_ve":
            dem["tra_ve"] += 1
    t = time.time()
    form = dau_vao if isinstance(dau_vao, dict) else None
    kq = chat(cau_hoi, phien_moi(), form, bao)
    return {"tra_loi": kq["tra_loi"], "giay": round(time.time() - t, 1), "so_lan_llm": dem["suy_nghi"] + dem["viet"],
            "so_buoc_suy_nghi": dem["suy_nghi"], "so_lan_goi_tool": dem["tool"], "critic_tra_ve": dem["tra_ve"],
            "dat_luat": not kiem_tra_luat(kq["tra_loi"], kq["goi"], kq.get("nguy_co")),
            "goi": kq["goi"], "nguy_co": kq.get("nguy_co"), "ho_so": kq.get("ho_so")}


def cham(cau_hoi, ho_so, kq):
    de_bai = (f"HỒ SƠ: {mo_ta_ho_so(ho_so)}\n\nBẰNG CHỨNG:\n{viet_bang_chung(kq['goi'], kq['nguy_co'])}"
              f"\n\nCÂU HỎI: {cau_hoi}\n\nCÂU TRẢ LỜI:\n{kq['tra_loi']}")
    tra_loi = client.chat.completions.create(model=LLM_DU_PHONG, temperature=0, max_tokens=900,
                                             messages=[{"role": "system", "content": GIAM_KHAO},
                                                       {"role": "user", "content": de_bai}]).choices[0].message.content
    try:
        cac_y = json.loads(tra_loi[tra_loi.find("{"): tra_loi.rfind("}") + 1])["cac_y"]
    except Exception:
        cac_y = []
    dem = {"co_can_cu": 0, "khong_can_cu": 0, "sai_ho_so": 0}
    for y in cac_y:
        if y.get("loai") in dem:
            dem[y["loai"]] += 1
    da_trich = set(re.findall(r"\[([NGDR]\d*)\]", kq["tra_loi"]))
    return {**dem, "so_y": sum(dem.values()), "so_ma_trich": len(da_trich), "chi_tiet": cac_y}


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    hoi_llm("chào", toi_da=5)
    ket_qua = []
    for cau_hoi, dau_vao in BO_CAU:
        ho_so = ho_so_cua(dau_vao)
        wf = chay_workflow(cau_hoi, ho_so)
        ra = chay_react(cau_hoi, dau_vao)
        dong = {"cau_hoi": cau_hoi, "co_ho_so": ho_so is not None}
        for ten, kq in (("workflow", wf), ("react", ra)):
            dong[ten] = {k: v for k, v in kq.items() if k not in ("goi", "nguy_co", "ho_so")}
            dong[ten]["giam_khao"] = cham(cau_hoi, ho_so, kq)
        ket_qua.append(dong)
        g1, g2 = dong["workflow"]["giam_khao"], dong["react"]["giam_khao"]
        print(f"{cau_hoi[:38]:<40} WF {wf['giay']:>5}s {wf['so_lan_llm']} LLM căn cứ {g1['co_can_cu']}/{g1['so_y']} | "
              f"ReAct {ra['giay']:>5}s {ra['so_lan_llm']} LLM căn cứ {g2['co_can_cu']}/{g2['so_y']} "
              f"trả về {ra['critic_tra_ve']}", flush=True)
    KET_QUA.write_text(json.dumps({"cau_hoi": ket_qua, "giam_khao": LLM_DU_PHONG,
                                   "thoi_diem": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
