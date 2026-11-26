import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pymupdf
import yaml
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split

GOC = Path(__file__).resolve().parents[1]
PROJECT = GOC.parent
sys.path.insert(0, str(PROJECT))
from tools.neo4j_connection import chay_cypher

KET_QUA = GOC / "results" / "thuc_nghiem_du_lieu.json"
TRI_THUC = PROJECT / "data" / "knowledge"


def danh_gia_logistic():
    df = pd.read_csv(PROJECT / "data" / "patients.csv")
    tong_dong = len(df)
    df = df[df["gender"].isin(["Male", "Female"])].copy()
    df["nam"] = (df["gender"] == "Male").astype(int)
    df["tung_hut_thuoc"] = df["smoking_history"].isin(["current", "former", "not current", "ever"]).astype(int)
    df["bmi"] = df["bmi"].fillna(df["bmi"].median())
    goi = joblib.load(PROJECT / "models" / "logistic_regression.joblib")
    mo_hinh, cot = goi["model"], goi["cot"]
    x_train, x_test, y_train, y_test = train_test_split(df[cot], df["diabetes"], test_size=0.2,
                                                        random_state=42, stratify=df["diabetes"])
    bat_dau = time.time()
    diem = mo_hinh.predict_proba(x_test)[:, 1]
    du_doan = (diem >= 0.5).astype(int)
    nhom = []
    for ten, thap, cao in [("thấp", 0.0, 0.4), ("trung bình", 0.4, 0.7), ("cao", 0.7, 1.01)]:
        chon = (diem >= thap) & (diem < cao)
        nhom.append({"nhom": ten, "tu": thap, "den": min(cao, 1.0), "so_nguoi": int(chon.sum()),
                     "ty_le_mac_that": float(y_test[chon].mean()) if chon.sum() else None})
    ma_tran = confusion_matrix(y_test, du_doan)
    return {
        "tong_dong": tong_dong, "so_train": len(x_train), "so_test": len(x_test),
        "ty_le_mac": float(df["diabetes"].mean()),
        "nguon": df["nguon"].value_counts().to_dict() if "nguon" in df else {},
        "accuracy": float(accuracy_score(y_test, du_doan)), "precision": float(precision_score(y_test, du_doan)),
        "recall": float(recall_score(y_test, du_doan)), "f1": float(f1_score(y_test, du_doan)),
        "roc_auc": float(roc_auc_score(y_test, diem)), "ma_tran": ma_tran.tolist(),
        "ty_so_odds": {c: float(np.exp(h)) for c, h in zip(cot, mo_hinh.coef_[0])},
        "nhom_nguy_co": nhom, "giay_du_doan": round(time.time() - bat_dau, 2),
    }


def thong_ke_doan_van():
    doan = [json.loads(d) for d in open(TRI_THUC / "chunks.jsonl", encoding="utf-8")]
    do_dai = np.array([len(d["noi_dung"]) for d in doan])
    theo_nguon = {}
    for d in doan:
        theo_nguon[d["nguon"]] = theo_nguon.get(d["nguon"], 0) + 1
    so_trang = {}
    for tep in sorted((TRI_THUC / "raw" / "guidelines").rglob("*.pdf")):
        so_trang[tep.name] = len(pymupdf.open(tep))
    return {"so_doan": len(doan), "do_dai_tb": float(do_dai.mean()), "do_dai_min": int(do_dai.min()),
            "do_dai_max": int(do_dai.max()), "do_dai_trung_vi": float(np.median(do_dai)),
            "histogram": np.histogram(do_dai, bins=[0, 200, 300, 400, 500, 600, 700, 800, 900])[0].tolist(),
            "theo_nguon": theo_nguon, "so_trang_pdf": so_trang, "tong_trang_pdf": sum(so_trang.values())}


def chuan_hoa(chu, nfkc=True):
    chu = unicodedata.normalize("NFKC", chu) if nfkc else chu
    return re.sub(r"[\W_]+", "", chu.lower())


def kiem_chung_cau_goc():
    ket_qua = {}
    for ten_tep, lay in [("rules.yaml", lambda d: d["rules"]), ("complications.yaml", lambda d: d["rules"]),
                         ("thresholds.yaml", lambda d: d["thresholds"] + d["notes"])]:
        du_lieu = yaml.safe_load(open(TRI_THUC / ten_tep, encoding="utf-8"))
        nguon = du_lieu["sources"]
        trang_cache = {}
        dung_nfkc = dung_tho = 0
        muc = lay(du_lieu)
        for m in muc:
            tep = TRI_THUC / nguon[m["source_id"]]["file"].removeprefix("data/")
            if tep not in trang_cache:
                trang_cache[tep] = [t.get_text() for t in pymupdf.open(tep)]
            van_ban = trang_cache[tep][m["page"] - 1]
            dung_nfkc += chuan_hoa(m["quote"]) in chuan_hoa(van_ban)
            dung_tho += chuan_hoa(m["quote"], False) in chuan_hoa(van_ban, False)
        ket_qua[ten_tep] = {"tong": len(muc), "khop_khong_nfkc": dung_tho, "khop_nfkc": dung_nfkc}
    return ket_qua


def thong_ke_do_thi():
    nut = chay_cypher("MATCH (n) RETURN labels(n)[0] AS loai, count(*) AS so ORDER BY so DESC")
    canh = chay_cypher("MATCH ()-[r]->() RETURN type(r) AS kieu, count(*) AS so ORDER BY so DESC")
    return {"nut": {d["loai"]: d["so"] for d in nut}, "canh": {d["kieu"]: d["so"] for d in canh}}


if __name__ == "__main__":
    ket_qua = {"logistic": danh_gia_logistic(), "doan_van": thong_ke_doan_van(),
               "cau_goc": kiem_chung_cau_goc(), "do_thi": thong_ke_do_thi(),
               "thoi_diem": time.strftime("%Y-%m-%d %H:%M")}
    KET_QUA.write_text(json.dumps(ket_qua, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in ket_qua["logistic"].items() if k != "nguon"}, ensure_ascii=False)[:600])
    print(ket_qua["cau_goc"])
