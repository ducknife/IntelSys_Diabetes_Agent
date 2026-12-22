"""Bước 1: train mạng nơ-ron MLP (Deep Learning) dự đoán nguy cơ tiểu đường.

Chạy:  python code/mlp_risk_model.py
"""
import sys

import joblib
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

sys.stdout.reconfigure(encoding="utf-8")
torch.manual_seed(42)

# 1. Đọc dữ liệu
df = pd.read_csv("data/patients.csv")

# 2. Đổi chữ thành số để mô hình hiểu được
df = df[df["gender"].isin(["Male", "Female"])]
df["nam"] = (df["gender"] == "Male").astype(int)
df["tung_hut_thuoc"] = df["smoking_history"].isin(["current", "former", "not current", "ever"]).astype(int)
df["bmi"] = df["bmi"].fillna(df["bmi"].median())

# 3. Chọn 6 chỉ số đầu vào (X) và cột cần đoán (y)
COT = ["nam", "age", "bmi", "hypertension", "heart_disease", "tung_hut_thuoc"]
X, y = df[COT], df["diabetes"]

# 4. Chia 72% để học, 8% để chọn vòng train tốt nhất, 20% để kiểm tra
X_hoc, X_test, y_hoc, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
X_train, X_val, y_train, y_val = train_test_split(X_hoc, y_hoc, test_size=0.1, random_state=42, stratify=y_hoc)

# 5. Chuẩn hoá: trừ trung bình, chia độ lệch chuẩn (chỉ tính trên tập học)
TB, DLC = X_train.mean().values, X_train.std().values
tensor = lambda a: torch.tensor((a.values - TB) / DLC, dtype=torch.float32)
A_train, A_val, A_test = tensor(X_train), tensor(X_val), tensor(X_test)
nhan = torch.tensor(y_train.values, dtype=torch.float32)

# 6. Mạng MLP: 6 đầu vào → 64 → 32 → 16 → 1 đầu ra
mang = nn.Sequential(nn.Linear(6, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU(),
                     nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1))

# 7. Chỉ 13% người mắc bệnh, nên ca "mắc" bị đoán sai thì phạt nặng hơn (pos_weight)
ham_mat_mat = nn.BCEWithLogitsLoss(pos_weight=(nhan == 0).sum() / (nhan == 1).sum())
toi_uu = torch.optim.Adam(mang.parameters(), lr=2e-3)
SO_VONG, LO = 12, 4096
giam_lr = torch.optim.lr_scheduler.CosineAnnealingLR(toi_uu, SO_VONG)


def xac_suat(a):
    with torch.no_grad():
        return torch.sigmoid(mang(a)[:, 0]).numpy()


tot_nhat, trong_so, nhat_ky = 0, None, []
for vong in range(1, SO_VONG + 1):
    tong = 0
    for lo in torch.randperm(len(A_train)).split(LO):
        toi_uu.zero_grad()
        mat = ham_mat_mat(mang(A_train[lo])[:, 0], nhan[lo])
        mat.backward()
        toi_uu.step()
        tong += mat.item() * len(lo)
    giam_lr.step()
    auc = roc_auc_score(y_val, xac_suat(A_val))
    nhat_ky.append({"vong": vong, "mat_mat": tong / len(A_train), "auc_val": auc})
    print(f"Vòng {vong:2}: mất mát {tong / len(A_train):.4f} · AUC validation {auc:.4f}")
    if auc > tot_nhat:
        tot_nhat, trong_so = auc, {k: v.clone() for k, v in mang.state_dict().items()}
mang.load_state_dict(trong_so)

# 8. Kiểm tra trên 20% dữ liệu chưa từng thấy, so với mốc Logistic Regression
moc = LogisticRegression(class_weight="balanced", max_iter=1000).fit(X_train, y_train)
diem = {"Logistic Regression (mốc)": moc.predict_proba(X_test)[:, 1], "MLP": xac_suat(A_test)}
print(f"\nHọc {len(X_train):,} · validation {len(X_val):,} · kiểm tra {len(X_test):,} người")
ket_qua = {}
for ten, p in diem.items():
    d = p >= 0.5
    ket_qua[ten] = {"auc": roc_auc_score(y_test, p), "recall": recall_score(y_test, d),
                    "precision": precision_score(y_test, d), "f1": f1_score(y_test, d)}
    print(f"{ten:27}", " · ".join(f"{k} {v:.3f}" for k, v in ket_qua[ten].items()))

# 9. Tỷ lệ mắc THẬT của từng nhóm nguy cơ, để nói với người dùng con số có thật
p, nhom = diem["MLP"], []
for ten, thap, cao in [("cao", 0.7, 1.01), ("trung bình", 0.4, 0.7), ("thấp", 0.0, 0.4)]:
    trong = (p >= thap) & (p < cao)
    nhom.append((thap, ten, round(float(y_test[trong].mean() * 100), 1)))
    print(f"Nhóm {ten:10}: {trong.sum():>7,} người, thật sự mắc {nhom[-1][2]}%")

# 10. Lưu trọng số từng lớp (dạng ma trận) kèm thông tin để dùng lại
lop = [(m.weight.detach().numpy(), m.bias.detach().numpy()) for m in mang if isinstance(m, nn.Linear)]
joblib.dump({"lop": lop, "cot": COT, "trung_binh": TB, "do_lech": DLC, "nhom": nhom,
             "ket_qua": ket_qua, "nhat_ky": nhat_ky}, "models/mlp_risk.joblib")
print("\nĐã lưu models/mlp_risk.joblib")
