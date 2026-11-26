"""Công cụ nhánh ②: dự đoán nhóm nguy cơ tiểu đường từ 6 chỉ số."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

GOI = joblib.load(Path(__file__).resolve().parents[1] / "models" / "logistic_regression.joblib")
MO_HINH, COT, TRUNG_BINH = GOI["model"], GOI["cot"], GOI["trung_binh"]

# Ngưỡng xếp nhóm và tỷ lệ mắc THẬT của mỗi nhóm, đo trên 192.449 người kiểm tra
NHOM = [(0.7, "cao", 35.4), (0.4, "trung bình", 17.5), (0.0, "thấp", 3.7)]

TEN = {"nam": "Nam giới", "age": "Tuổi", "bmi": "BMI", "hypertension": "Tăng huyết áp",
       "heart_disease": "Bệnh tim", "tung_hut_thuoc": "Từng hút thuốc"}


def predict_diabetes_risk(ho_so):
    """Nhận hồ sơ, trả về nhóm nguy cơ và các yếu tố làm nguy cơ cao hay thấp."""
    # 1. Tính BMI nếu người dùng nhập cân nặng (kg) và chiều cao (cm)
    bmi = ho_so.get("bmi") or ho_so["can_nang"] / (ho_so["chieu_cao"] / 100) ** 2

    # 2. Đổi hồ sơ thành đúng 6 con số mà mô hình đã học
    x = {"nam": int(ho_so["gioi_tinh"] == "Nam"), "age": ho_so["tuoi"], "bmi": bmi,
         "hypertension": int(ho_so["tang_huyet_ap"]), "heart_disease": int(ho_so["benh_tim"]),
         "tung_hut_thuoc": int(ho_so["hut_thuoc"])}

    # 3. Hỏi mô hình rồi xếp nhóm
    diem = float(MO_HINH.predict_proba(pd.DataFrame([x])[COT])[0, 1])
    _, nhom, ty_le_that = next(n for n in NHOM if diem >= n[0])

    # 4. So với người trung bình trong dữ liệu, mỗi chỉ số nhân nguy cơ lên bao nhiêu lần
    yeu_to = []
    for cot, he_so in zip(COT, MO_HINH.coef_[0]):
        gap = float(np.exp(he_so * (x[cot] - TRUNG_BINH[cot])))
        if abs(gap - 1) >= 0.05:
            yeu_to.append({"ten": TEN[cot], "gia_tri": round(x[cot], 1),
                           "anh_huong": "tăng" if gap > 1 else "giảm", "gap_lan": round(gap, 2)})
    yeu_to.sort(key=lambda y: -abs(np.log(y["gap_lan"])))

    return {"nhom": nhom, "ty_le_mac_that_cua_nhom": ty_le_that,
            "diem_mo_hinh": round(diem, 3), "bmi": round(bmi, 1), "yeu_to": yeu_to}
