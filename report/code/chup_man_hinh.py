"""Chụp màn hình giao diện web cho báo cáo (cần server đang chạy ở cổng 8000).

Chạy:  python report/code/chup_man_hinh.py
Ảnh:   report/figures/ui_*.png
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

RA = Path(__file__).resolve().parents[1] / "figures"
CAU_HOI = "Tôi là KG-000120, tôi nên ăn uống thế nào?"
CAU_WEB = "Người tiểu đường có nên ăn trái cây không?"


def hoi(trang, cau):
    trang.fill("#input", cau)
    trang.click("#btn-send")
    trang.wait_for_function("document.querySelector('#btn-send').disabled === true", timeout=10000)
    trang.wait_for_function("document.querySelector('#btn-send').disabled === false", timeout=240000)
    trang.wait_for_timeout(2500)


with sync_playwright() as p:
    trinh = p.chromium.launch()
    trang = trinh.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1.5)
    trang.goto("http://127.0.0.1:8000", wait_until="networkidle")
    hoi(trang, CAU_HOI)
    trang.click("#t-graph")
    trang.wait_for_timeout(1500)
    trang.screenshot(path=RA / "ui_chat_do_thi.png")
    trang.click("#t-evidence")
    trang.wait_for_timeout(800)
    trang.screenshot(path=RA / "ui_bang_chung.png")
    trang.click("#t-agents")
    trang.wait_for_timeout(1200)
    trang.screenshot(path=RA / "ui_kien_truc.png")
    trang.click("#a-Knowledge")
    trang.wait_for_timeout(800)
    trang.screenshot(path=RA / "ui_react_modal.png")
    trang.keyboard.press("Escape")
    trang.click("#t-evidence")
    the = trang.locator(".ev-card[data-ma^='G']", has_text="tr.").first
    if the.count():
        the.click()
        trang.wait_for_timeout(4000)
        trang.screenshot(path=RA / "ui_nguon_pdf.png")
        trang.keyboard.press("Escape")
        trang.evaluate("document.querySelector('#viewer').hidden = true")
    hoi(trang, CAU_WEB)
    trang.click("#t-evidence")
    trang.wait_for_timeout(800)
    web = trang.locator(".ev-card[data-ma^='D']", has_text="bài web").first
    if web.count():
        web.click()
        trang.wait_for_timeout(1500)
        trang.screenshot(path=RA / "ui_nguon_web.png")
    trinh.close()
print(sorted(x.name for x in RA.glob("ui_*.png")))
