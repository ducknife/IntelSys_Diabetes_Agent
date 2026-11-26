"""Bước 1: train mô hình Logistic Regression dự đoán nguy cơ tiểu đường.

Chạy:  python code/logistic_regression_ml.py
"""
import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import train_test_split

# 1. Đọc dữ liệu
df = pd.read_csv("data/patients.csv")

# 2. Đổi chữ thành số để mô hình hiểu được
df = df[df["gender"].isin(["Male", "Female"])]
df["nam"] = (df["gender"] == "Male").astype(int)
df["tung_hut_thuoc"] = df["smoking_history"].isin(["current", "former", "not current", "ever"]).astype(int)
df["bmi"] = df["bmi"].fillna(df["bmi"].median())

# 3. Chọn 6 chỉ số đầu vào (X) và cột cần đoán (y)
COT = ["nam", "age", "bmi", "hypertension", "heart_disease", "tung_hut_thuoc"]
X = df[COT]
y = df["diabetes"]

# 4. Chia 80% để học, 20% để kiểm tra
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

# 5. Train. Chỉ 13% người mắc bệnh, nên tăng trọng số lớp "mắc" để mô hình không lờ họ đi
model = LogisticRegression(class_weight="balanced", max_iter=1000)
model.fit(X_train, y_train)

# 6. Kiểm tra trên 20% dữ liệu mô hình chưa từng thấy
xac_suat = model.predict_proba(X_test)[:, 1]
print(f"Train {len(X_train):,} người, kiểm tra {len(X_test):,} người")
print(f"ROC-AUC: {roc_auc_score(y_test, xac_suat):.3f}")
print(classification_report(y_test, model.predict(X_test), target_names=["không mắc", "mắc"]))

# 7. Mỗi chỉ số làm nguy cơ tăng gấp bao nhiêu lần (khi tăng 1 đơn vị)
print("Nguy cơ gấp bao nhiêu lần:")
print(pd.Series(np.exp(model.coef_[0]), index=COT).round(3).to_string())

# 8. Lưu mô hình, kèm giá trị trung bình của từng chỉ số (để so một người với người bình thường)
joblib.dump({"model": model, "cot": COT, "trung_binh": X_train.mean().to_dict()},
            "models/logistic_regression.joblib")
print("\nĐã lưu models/logistic_regression.joblib")
