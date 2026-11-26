"""Nạp bảng bệnh nhân từ CSV vào cơ sở dữ liệu SQLite.

Chạy:  python code/load_patients_to_sqlite.py
"""
import sqlite3

import pandas as pd

# 1. Đọc CSV
df = pd.read_csv("data/patients.csv")

# 2. Ghi vào bảng "patients" trong tệp data/patients.db
with sqlite3.connect("data/patients.db") as ket_noi:
    df.to_sql("patients", ket_noi, if_exists="replace", index=False)

    # 3. Tạo chỉ mục để tìm hồ sơ theo mã thật nhanh
    ket_noi.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ma ON patients(ma_ho_so)")

    # 4. Kiểm tra lại
    so_dong = ket_noi.execute("SELECT COUNT(*) FROM patients").fetchone()[0]

print(f"Đã nạp {so_dong:,} hồ sơ vào data/patients.db")
