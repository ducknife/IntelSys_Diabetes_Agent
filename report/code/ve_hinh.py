"""Vẽ hình (thang xám) cho báo cáo project. Mọi số đọc từ report/results/*.json."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

GOC = Path(__file__).resolve().parents[1]
RA = GOC / "figures"
RA.mkdir(exist_ok=True)
XAM = ["#E3E3E3", "#B5B5B5", "#808080", "#4D4D4D", "#1F1F1F"]
plt.rcParams.update({"font.family": ["Times New Roman", "DejaVu Serif"], "font.size": 10, "axes.edgecolor": "#444",
                     "axes.linewidth": 0.7, "xtick.color": "#222", "ytick.color": "#222", "axes.labelcolor": "#111",
                     "savefig.dpi": 220, "savefig.bbox": "tight", "savefig.facecolor": "#fff", "legend.frameon": False})


def doc(ten):
    p = GOC / "results" / f"{ten}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def luu(fig, ten):
    fig.savefig(RA / ten)
    plt.close(fig)
    print(" ", ten)


def vn(x, nd=0):
    return f"{x:,.{nd}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def h_truy_hoi():
    d = doc("thuc_nghiem_truy_hoi")
    ch = d["cau_hinh"]
    nhan = [f"{c['embedding'].split('-')[-1]}\n{('RR ' + c['rerank'].split('-')[-1]) if c['rerank'] != 'không' else 'không RR'}"
            for c in ch]
    x = np.arange(len(ch))
    fig, ax = plt.subplots(figsize=(7.4, 3.1))
    ax.bar(x - 0.2, [c["top1"] for c in ch], 0.38, color=XAM[1], edgecolor="#222", lw=0.5, label="đúng ở hạng 1")
    ax.bar(x + 0.2, [c["top5"] for c in ch], 0.38, color=XAM[3], edgecolor="#222", lw=0.5, label="đúng trong top 5")
    for i, c in enumerate(ch):
        ax.text(i - 0.2, c["top1"] + 0.3, c["top1"], ha="center", fontsize=8)
        ax.text(i + 0.2, c["top5"] + 0.3, c["top5"], ha="center", fontsize=8)
    for vach in (3.5, 7.5):
        ax.axvline(vach, color="#999", lw=0.6, ls="--")
    ax.set_xticks(x, nhan, fontsize=7.6)
    ax.set_ylim(0, d["so_cau"] + 2)
    ax.set_ylabel(f"số câu (trên {d['so_cau']})")
    ax.legend(loc="upper left", ncol=2, fontsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    luu(fig, "h_truy_hoi.png")


def h_nguy_co():
    d = doc("thuc_nghiem_du_lieu")["mo_hinh"]
    ten = {"nam": "Nam giới", "age": "Tuổi (+10 năm)", "bmi": "BMI (+5 kg/m²)", "hypertension": "Tăng huyết áp",
           "heart_disease": "Bệnh tim", "tung_hut_thuoc": "Từng hút thuốc"}
    muc = sorted(d["anh_huong"].items(), key=lambda kv: kv[1])
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.4, 2.6), gridspec_kw={"width_ratios": [1.35, 1]})
    ax.barh([ten[k] for k, _ in muc], [v for _, v in muc], color=XAM[2], edgecolor="#222", lw=0.5)
    ax.axvline(1, color="#000", lw=0.8)
    for i, (_, v) in enumerate(muc):
        ax.text(v + 0.03, i, f"×{vn(v, 2)}", va="center", fontsize=8.5)
    ax.set_xlabel("odds mắc bệnh nhân lên (lần)")
    ax.set_xlim(0, max(v for _, v in muc) * 1.25)
    nhom = d["nhom_nguy_co"]
    ax2.bar([n["nhom"] for n in nhom], [n["ty_le_mac_that"] * 100 for n in nhom], color=[XAM[1], XAM[2], XAM[4]],
            edgecolor="#222", lw=0.5)
    for i, n in enumerate(nhom):
        ax2.text(i, n["ty_le_mac_that"] * 100 + 0.8, f"{vn(n['ty_le_mac_that'] * 100, 1)}%", ha="center", fontsize=8.5)
    ax2.set_ylabel("tỷ lệ mắc thật (%)")
    ax2.set_xlabel("nhóm nguy cơ")
    for a in (ax, ax2):
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    fig.tight_layout()
    luu(fig, "h_nguy_co.png")


def h_doan():
    d = doc("thuc_nghiem_du_lieu")["doan_van"]
    bien = [0, 200, 300, 400, 500, 600, 700, 800, 900]
    nhan = [f"{bien[i]}–{bien[i + 1]}" for i in range(len(bien) - 1)]
    fig, ax = plt.subplots(figsize=(6.4, 2.3))
    ax.bar(nhan, d["histogram"], color=XAM[2], edgecolor="#222", lw=0.5)
    for i, v in enumerate(d["histogram"]):
        ax.text(i, v + 8, v, ha="center", fontsize=8)
    ax.set_xlabel("độ dài đoạn (ký tự)")
    ax.set_ylabel("số đoạn")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    luu(fig, "h_do_dai_doan.png")


def o(ax, x, y, w, h, chu, mau):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.04", fc=mau, ec="#111", lw=0.8))
    ax.text(x + w / 2, y + h / 2, chu, ha="center", va="center", fontsize=9.5, color="#000" if mau != XAM[4] else "#fff")


def mui(ax, a, b, chu=None, cong=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, lw=0.9, color="#111",
                                 connectionstyle=f"arc3,rad={cong}"))
    if chu:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.07, chu, ha="center", fontsize=8.3, style="italic")


def h_react():
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3)
    ax.axis("off")
    o(ax, 0.1, 1.05, 1.9, 0.9, "Quan sát đầu\n(tool khởi động sẵn)", XAM[0])
    o(ax, 2.6, 1.05, 1.6, 0.9, "Đánh giá\n(LLM)", XAM[1])
    o(ax, 4.8, 1.05, 1.6, 0.9, "Suy nghĩ\n(LLM)", XAM[1])
    o(ax, 7.0, 1.05, 1.8, 0.9, "Hành động\n(tool riêng)", XAM[2])
    o(ax, 4.2, 0.0, 2.3, 0.7, "Quan sát", XAM[0])
    o(ax, 7.2, 2.25, 2.5, 0.65, "Kết thúc (≤ 3 vòng)", XAM[4])
    mui(ax, (2.0, 1.5), (2.6, 1.5))
    mui(ax, (4.2, 1.5), (4.8, 1.5))
    mui(ax, (6.4, 1.5), (7.0, 1.5), "JSON")
    mui(ax, (7.9, 1.05), (6.5, 0.35))
    mui(ax, (4.2, 0.35), (3.4, 1.05))
    mui(ax, (5.6, 1.95), (7.2, 2.55), None, -0.25)
    ax.text(5.2, 2.55, "hanh_dong = ket_thuc", ha="center", fontsize=8.3, style="italic")
    luu(fig, "h_react.png")


def h_agent():
    d = doc("thuc_nghiem_agent")
    if not d:
        return
    cau = d["cau_hoi"]
    x = np.arange(len(cau))
    nhan = [f"C{i + 1}" for i in range(len(cau))]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.4, 2.7))
    ax.bar(x - 0.2, [c["workflow"]["giay"] for c in cau], 0.38, color=XAM[1], edgecolor="#222", lw=0.5, label="workflow")
    ax.bar(x + 0.2, [c["react"]["giay"] for c in cau], 0.38, color=XAM[3], edgecolor="#222", lw=0.5, label="5 agent ReAct")
    ax.set_xticks(x, nhan)
    ax.set_ylabel("thời gian (giây)")
    ax.legend(fontsize=8.5)

    def ty_le(g):
        return 100 * g["co_can_cu"] / g["so_y"] if g["so_y"] else 0
    ax2.bar(x - 0.2, [ty_le(c["workflow"]["giam_khao"]) for c in cau], 0.38, color=XAM[1], edgecolor="#222", lw=0.5)
    ax2.bar(x + 0.2, [ty_le(c["react"]["giam_khao"]) for c in cau], 0.38, color=XAM[3], edgecolor="#222", lw=0.5)
    ax2.set_xticks(x, nhan)
    ax2.set_ylim(0, 110)
    ax2.set_ylabel("ý có căn cứ (%)")
    for a in (ax, ax2):
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    fig.tight_layout()
    luu(fig, "h_agent.png")


if __name__ == "__main__":
    h_truy_hoi()
    h_nguy_co()
    h_doan()
    h_react()
    h_agent()
