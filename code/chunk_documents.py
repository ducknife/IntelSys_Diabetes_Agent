"""RAG, bước A1: cắt các PDF hướng dẫn thành đoạn ngắn (chunk).

Mỗi đoạn ~800 ký tự, cắt ở chỗ hết câu, gối đầu ~100 ký tự với đoạn trước,
không vượt qua ranh giới trang (để trích dẫn đúng trang).
Bỏ trang rác: trang hành chính, mục lục, tài liệu tham khảo.

Kết quả: data/knowledge/chunks.jsonl (mỗi dòng một đoạn)
Chạy:  python code/chunk_documents.py
"""
import json
import re
from pathlib import Path

import pymupdf
import yaml

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
DAI = 800          # độ dài tối đa một đoạn (ký tự)
GOI_DAU = 100      # phần lặp lại từ cuối đoạn trước
NGAN_NHAT = 150    # đoạn ngắn hơn thế này thì bỏ (thường là rác)

# Danh sách tài liệu: (mã nguồn, tên, tệp, số trang đầu cần bỏ)
TAI_LIEU = [("byt_5481_2020",
             "QĐ 5481/QĐ-BYT (2020): Hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2",
             "raw/guidelines/byt_5481_qd_2020_dtd_tip2.pdf", 3)]
for so in range(1, 18):
    TAI_LIEU.append((f"ada_soc_2026_s{so:02d}",
                     f"ADA Standards of Care in Diabetes 2026, phần {so}",
                     f"raw/guidelines/ada_soc_2026/dc26-s{so:03d}.pdf", 0))

# Tiêu đề "Tài liệu tham khảo" thật: dòng sau là mục "1." (tránh nhầm với cột "References" trong bảng)
TIEU_DE_THAM_KHAO = re.compile(
    r"^\s*(References|TÀI LIỆU THAM KHẢO)\s*\n\s*(\d+\s*\.|\S+ *\n\s*1\s*\.)", re.M | re.I)
DONG_RAC = re.compile(r"^\s*(S\d+|\d+|Diabetes Care Volume.*|diabetesjournals\.org.*)\s*$")


def lam_sach(chu):
    """Bỏ dòng lặp đầu trang, nối chữ bị ngắt cuối dòng, gộp khoảng trắng."""
    dong = [d for d in chu.splitlines() if not DONG_RAC.match(d)]
    chu = "\n".join(dong)
    chu = re.sub(r"­\s*", "", chu)          # gạch mềm ẩn: environ­\nments → environments
    chu = re.sub(r"(\w)-\n(\w)", r"\1\2", chu)   # pro-\nviding → providing
    return re.sub(r"\s+", " ", chu).strip()


def la_muc_luc(chu):
    """Trang mục lục: nhiều dòng có dãy chấm '.....'"""
    dong = chu.splitlines()
    return sum("....." in d for d in dong) > len(dong) * 0.3


def cat_doan(chu):
    """Gom câu thành đoạn ~DAI ký tự, đoạn sau lặp lại ~GOI_DAU ký tự cuối của đoạn trước."""
    cau = []
    for c in re.split(r"(?<=[.!?;])\s+", chu):
        # "câu" quá dài (thường là bảng, không có dấu chấm): cắt cứng theo khoảng trắng
        while len(c) > DAI:
            cho_cat = c.rfind(" ", 0, DAI)
            cho_cat = cho_cat if cho_cat > 0 else DAI
            cau.append(c[:cho_cat])
            c = c[cho_cat:].strip()
        cau.append(c)
    cac_doan, hien_tai = [], ""
    for c in cau:
        if hien_tai and len(hien_tai) + len(c) > DAI:
            cac_doan.append(hien_tai)
            # gối đầu: lấy các câu cuối của đoạn vừa xong, tổng ≤ GOI_DAU
            duoi = ""
            for c_cu in reversed(re.split(r"(?<=[.!?;])\s+", hien_tai)):
                if len(duoi) + len(c_cu) > GOI_DAU:
                    break
                duoi = c_cu + " " + duoi
            hien_tai = duoi
        hien_tai += c + " "
    cac_doan.append(hien_tai)
    return [d.strip() for d in cac_doan if len(d.strip()) >= NGAN_NHAT]


tong = 0
with open(THU_MUC / "chunks.jsonl", "w", encoding="utf-8") as f:
    for ma_nguon, ten, tep, bo_dau in TAI_LIEU:
        so_doan = 0
        for so_trang, trang in enumerate(pymupdf.open(THU_MUC / tep), start=1):
            chu = trang.get_text()
            if so_trang <= bo_dau or la_muc_luc(chu):
                continue
            # gặp tiêu đề "Tài liệu tham khảo": giữ phần trước nó, bỏ hết phần sau
            tham_khao = TIEU_DE_THAM_KHAO.search(chu)
            if tham_khao:
                chu = chu[:tham_khao.start()]
            for doan in cat_doan(lam_sach(chu)):
                so_doan += 1
                f.write(json.dumps({"id": f"{ma_nguon}_p{so_trang}_{so_doan}", "nguon": ma_nguon,
                                    "tai_lieu": ten, "trang": so_trang, "noi_dung": doan},
                                   ensure_ascii=False) + "\n")
            if tham_khao:
                break
        print(f"{ma_nguon:<20} {so_doan:4} đoạn")
        tong += so_doan

    # Nguồn web (Vinmec, Long Châu, Tâm Anh, Hello Bacsi, Cẩm nang MSD): không có trang, giữ link bài gốc
    for n in yaml.safe_load(open(THU_MUC / "web_sources.yaml", encoding="utf-8"))["sources"]:
        tep = THU_MUC / "raw" / "web" / f"{n['id']}.txt"
        if not tep.exists():
            continue
        than = tep.read_text(encoding="utf-8").split("\n\n", 1)[-1].replace("## ", "")
        so_doan = 0
        for doan in cat_doan(re.sub(r"\s+", " ", than)):
            so_doan += 1
            f.write(json.dumps({"id": f"{n['id']}_{so_doan}", "nguon": n["id"], "tai_lieu": f"{n['nha']}: {n['ten']}",
                                "trang": None, "url": n["url"], "noi_dung": doan}, ensure_ascii=False) + "\n")
        print(f"{n['id']:<32} {so_doan:4} đoạn (web)")
        tong += so_doan
print(f"Tổng: {tong} đoạn → data/knowledge/chunks.jsonl")
