"""Kiểm tra mọi câu gốc (quote) trong rules.yaml và thresholds.yaml có thật ở đúng trang PDF.

Chạy:  python code/check_quotes.py
"""
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf
import yaml

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"


def chuan_hoa(chu):
    """Bỏ dấu câu, khoảng trắng, chữ hoa; đổi ký tự ghép (ﬁ → fi) để so cho công bằng."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", chu).lower())


def kiem_tra(ten_tep, cac_muc):
    du_lieu = yaml.safe_load(open(THU_MUC / ten_tep, encoding="utf-8"))
    tai_lieu = du_lieu["sources"]
    trang_da_doc = {}
    dung, sai = 0, []
    for muc in cac_muc(du_lieu):
        duong_dan = THU_MUC / tai_lieu[muc["source_id"]]["file"].removeprefix("data/")
        if duong_dan not in trang_da_doc:
            trang_da_doc[duong_dan] = [chuan_hoa(t.get_text()) for t in pymupdf.open(duong_dan)]
        if chuan_hoa(muc["quote"]) in trang_da_doc[duong_dan][muc["page"] - 1]:
            dung += 1
        else:
            sai.append((muc["id"], muc["source_id"], muc["page"]))
    print(f"{ten_tep:<18} câu gốc đúng trang: {dung}/{dung + len(sai)}")
    for s in sai:
        print("   SAI:", s)
    return not sai


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ok1 = kiem_tra("rules.yaml", lambda d: d["rules"])
    ok2 = kiem_tra("complications.yaml", lambda d: d["rules"])
    ok3 = kiem_tra("thresholds.yaml", lambda d: d["thresholds"] + d["notes"])
    print("TẤT CẢ ĐỀU KHỚP" if ok1 and ok2 and ok3 else "CÓ CÂU KHÔNG KHỚP, xem danh sách SAI ở trên")
