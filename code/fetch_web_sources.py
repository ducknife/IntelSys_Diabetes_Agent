"""RAG, nguồn web: tải các bài viết trong data/knowledge/web_sources.yaml, chỉ giữ phần thân bài.

Kết quả: data/knowledge/raw/web/<id>.txt (dòng đầu: URL và ngày truy cập, sau đó là nội dung)
Chạy:  python code/fetch_web_sources.py
"""
import re
import sys
import time
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
RA = THU_MUC / "raw" / "web"
RA.mkdir(parents=True, exist_ok=True)
RAC = re.compile(r"(đặt lịch|hotline|bản quyền|tải ứng dụng|xem thêm|bài viết liên quan|chia sẻ|theo dõi|"
                 r"đăng ký|liên hệ|copyright|©|tham vấn y khoa|nguồn tham khảo|mua ngay|giỏ hàng)", re.I)


def than_bai(html):
    """Chọn khối chứa nhiều chữ trong thẻ <p> nhất, lấy tiêu đề + đoạn + mục liệt kê bên trong."""
    soup = BeautifulSoup(html, "html.parser")
    for the in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript", "button"]):
        the.decompose()
    tot, diem_tot = None, 0
    for khoi in soup.find_all(["article", "div", "section", "main"]):
        diem = sum(len(p.get_text(" ", strip=True)) for p in khoi.find_all("p", recursive=True))
        # ưu tiên khối nhỏ nhất vẫn chứa phần lớn chữ (tránh lấy cả trang)
        if diem > diem_tot * 1.15 or (tot is not None and diem >= diem_tot * 0.9 and len(str(khoi)) < len(str(tot))):
            tot, diem_tot = khoi, max(diem, diem_tot)
    dong, da_vao_bai = [], False
    for the in (tot or soup).find_all(["h2", "h3", "p", "li"]):
        chu = the.get_text(" ", strip=True)
        if len(chu) < 25 or RAC.search(chu[:60]):
            continue
        if the.name in ("h2", "h3"):
            if da_vao_bai and len(chu) < 160:   # tiêu đề mục chỉ giữ khi đã vào thân bài
                chu = "## " + chu
            else:
                continue
        elif not re.search(r"[.?!:;]", chu):   # dòng không có dấu câu = menu, danh mục sản phẩm → bỏ
            continue
        else:
            da_vao_bai = True
        if not dong or dong[-1] != chu:
            dong.append(chu)
    return "\n".join(don_rac(dong))


LIEN_HE = re.compile(r"(website:|hotline|fanpage|khách hàng có thể|bài viết tham khảo nguồn|\(\*\)\s*thực phẩm này|"
                     r"tổng đài|để đặt lịch|liên hệ ngay|\bet al\b|là một trong những bệnh viện|^từng làm|"
                     r"clinical practice guidelines|provides )", re.I)
TAI_LIEU = re.compile(r"^[A-ZĐ][\w\-]+ [A-Z]{1,3}[,:]")


def don_rac(dong):
    """Bỏ rác cuối bài: thông tin liên hệ, tài liệu tham khảo, danh sách bài liên quan."""
    dong = [d for d in dong if not LIEN_HE.search(d) and not TAI_LIEU.match(d)]
    for i in range(len(dong) // 2, len(dong) - 1):  # bài liên quan (Long Châu, nửa sau): "Tiêu đề" rồi "## Tiêu đề"
        if dong[i + 1] == "## " + dong[i]:
            dong = dong[:i]
            break
    while dong and (dong[-1].startswith("## ") or (dong[-1].endswith("?") and len(dong[-1]) < 120)):
        dong.pop()                          # tiêu đề / câu hỏi lẻ ở cuối là link bài khác
    return dong


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    nguon = yaml.safe_load(open(THU_MUC / "web_sources.yaml", encoding="utf-8"))["sources"]
    phien = requests.Session()
    phien.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) diabetes-kg-student-project"
    for n in nguon:
        try:
            tra_ve = phien.get(n["url"], timeout=90)
            tra_ve.encoding = tra_ve.apparent_encoding or "utf-8"
            noi_dung = than_bai(tra_ve.text)
        except Exception as loi:
            print(f"LỖI {n['id']}: {loi}")
            continue
        (RA / f"{n['id']}.txt").write_text(f"URL: {n['url']}\nTRUY CẬP: {time.strftime('%Y-%m-%d')}\n\n{noi_dung}\n",
                                          encoding="utf-8")
        print(f"{n['id']:<32} HTTP {tra_ve.status_code}  {len(noi_dung):>6} ký tự  {noi_dung[:70]!r}")
        time.sleep(1)
