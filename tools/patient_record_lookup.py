"""Công cụ đọc hồ sơ bệnh nhân từ SQLite."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "patients.db"
DA_TUNG_HUT = {"current", "former", "not current", "ever"}


def get_patient_record(ma_ho_so):
    """Lấy một hồ sơ theo mã, đổi sang tên trường tiếng Việt mà các agent dùng."""
    with sqlite3.connect(DB) as ket_noi:
        ket_noi.row_factory = sqlite3.Row
        dong = ket_noi.execute("SELECT * FROM patients WHERE ma_ho_so = ?",
                               (ma_ho_so,)).fetchone()
    if dong is None:
        return None
    return {
        "ma_ho_so": dong["ma_ho_so"],
        "gioi_tinh": {"Male": "Nam", "Female": "Nữ"}.get(dong["gender"]),
        "tuoi": dong["age"],
        "bmi": dong["bmi"],
        "tang_huyet_ap": bool(dong["hypertension"]),
        "benh_tim": bool(dong["heart_disease"]),
        "hut_thuoc": dong["smoking_history"] in DA_TUNG_HUT,
        "hba1c": dong["hbA1c_level"],
        "duong_huyet": dong["blood_glucose_level"],
    }
