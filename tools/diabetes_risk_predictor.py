"""Công cụ nhánh ②: dự đoán nhóm nguy cơ tiểu đường từ 6 chỉ số bằng mạng nơ-ron MLP."""
from pathlib import Path

import joblib
import numpy as np

GOI = joblib.load(Path(__file__).resolve().parents[1] / "models" / "mlp_risk.joblib")
LOP, COT, TRUNG_BINH, DO_LECH = GOI["lop"], GOI["cot"], GOI["trung_binh"], GOI["do_lech"]
NHOM = GOI["nhom"]  # (ngưỡng điểm, tên nhóm, % mắc thật của nhóm đo trên tập kiểm tra)

TEN = {"nam": "Nam giới", "age": "Tuổi", "bmi": "BMI", "hypertension": "Tăng huyết áp",
       "heart_disease": "Bệnh tim", "tung_hut_thuoc": "Từng hút thuốc"}


def cham_diem(x):
    """Lan truyền xuôi qua mạng 6 → 64 → 32 → 16 → 1. Trả về logit (trước sigmoid)."""
    a = (np.array([x[c] for c in COT], dtype=float) - TRUNG_BINH) / DO_LECH
    for w, b in LOP[:-1]:
        a = np.maximum(0, w @ a + b)  # nhân trọng số, cộng bias, ReLU
    w, b = LOP[-1]
    return float((w @ a + b)[0])


def predict_diabetes_risk(ho_so):
    """Nhận hồ sơ, trả về nhóm nguy cơ và các yếu tố làm nguy cơ cao hay thấp."""
    # 1. Tính BMI nếu người dùng nhập cân nặng (kg) và chiều cao (cm)
    bmi = ho_so.get("bmi") or ho_so["can_nang"] / (ho_so["chieu_cao"] / 100) ** 2

    # 2. Đổi hồ sơ thành đúng 6 con số mà mô hình đã học
    x = {"nam": int(ho_so["gioi_tinh"] == "Nam"), "age": ho_so["tuoi"], "bmi": bmi,
         "hypertension": int(ho_so["tang_huyet_ap"]), "heart_disease": int(ho_so["benh_tim"]),
         "tung_hut_thuoc": int(ho_so["hut_thuoc"])}

    # 3. Hỏi mô hình rồi xếp nhóm
    logit = cham_diem(x)
    diem = float(1 / (1 + np.exp(-logit)))
    _, nhom, ty_le_that = next(n for n in NHOM if diem >= n[0])

    # 4. Giải thích: đưa từng chỉ số về mức tham chiếu, xem odds mắc bệnh đổi bao nhiêu lần.
    #    Tham chiếu: tuổi và BMI là mức trung bình; yếu tố có/không là "không có"
    yeu_to = []
    for i, cot in enumerate(COT):
        chuan = TRUNG_BINH[i] if cot in ("age", "bmi") else 0
        gap = float(np.exp(logit - cham_diem({**x, cot: chuan})))
        if abs(gap - 1) >= 0.05:
            yeu_to.append({"ten": TEN[cot], "gia_tri": round(x[cot], 1),
                           "anh_huong": "tăng" if gap > 1 else "giảm", "gap_lan": round(gap, 2)})
    yeu_to.sort(key=lambda y: -abs(np.log(max(y["gap_lan"], 0.01))))

    return {"nhom": nhom, "ty_le_mac_that_cua_nhom": ty_le_that,
            "diem_mo_hinh": round(diem, 3), "bmi": round(bmi, 1), "yeu_to": yeu_to}
