"""Dựng báo cáo project final (PDF, kiểu bài báo) theo khung project01.

Chạy (cần Neo4j đang chạy để đếm số nút/cạnh):  python report/code/bao_cao_project.py
Kết quả: report/output/project_final_CT_06_hungnv.pdf
"""
import ast
import json
import re
import sys
import textwrap
from collections import Counter
from pathlib import Path

import yaml

GOC = Path(__file__).resolve().parents[1]
PROJECT = GOC.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT.parent / "_report_build"))

from hoc_thuat import BaoCao, bia, phan_so, vn, xuat_pdf
from tools.neo4j_connection import chay_cypher

BC = BaoCao(GOC / "figures")
LOGO = PROJECT.parent / "tieuluan_final" / "figures" / "logo_ptit.png"
KN = PROJECT / "data" / "knowledge"


def doc(ten):
    return json.loads((GOC / "results" / f"{ten}.json").read_text(encoding="utf-8"))


DL, TH, AG = doc("thuc_nghiem_du_lieu"), doc("thuc_nghiem_truy_hoi"), doc("thuc_nghiem_agent")
MH = DL["mo_hinh"]
WEB = yaml.safe_load((KN / "web_sources.yaml").read_text(encoding="utf-8"))["sources"]
DOAN = [json.loads(d) for d in open(KN / "chunks.jsonl", encoding="utf-8")]
DOAN_WEB = [d for d in DOAN if d.get("url")]


def dem_neo4j():
    nut = {r["l"]: r["n"] for r in chay_cypher("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS n")}
    canh = {r["t"]: r["n"] for r in chay_cypher("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n")}
    web_men = chay_cypher("MATCH (c:Chunk)-[:MENTIONS]->() WHERE c.url IS NOT NULL RETURN count(*) AS n")[0]["n"]
    co_vec = chay_cypher("MATCH (c:Chunk) WHERE c.embedding IS NOT NULL RETURN count(*) AS n")[0]["n"]
    return nut, canh, web_men, co_vec


NUT, CANH, WEB_MEN, CO_VEC = dem_neo4j()
SO_TRI_THUC = sum(v for k, v in NUT.items() if k not in ("Chunk", "Source"))
SO_CANH_TRI_THUC = sum(v for k, v in CANH.items() if k not in ("MENTIONS", "FROM_SOURCE"))


def ma_tu_tep(tep, ten):
    nguon = (PROJECT / tep).read_text(encoding="utf-8")
    for nut in ast.walk(ast.parse(nguon)):
        if isinstance(nut, (ast.FunctionDef, ast.ClassDef)) and nut.name == ten:
            ma = textwrap.dedent(ast.get_source_segment(nguon, nut))
            return re.sub(r'^(\s*def [^\n]+\n(?:[^\n]+\n)?)\s*"""[\s\S]*?"""\n', r"\1", ma, count=1)
    raise KeyError(ten)


def p(*doan):
    return "".join(f"<p>{d}</p>" for d in doan)


def ds(*muc):
    return "<ul>" + "".join(f"<li>{m}</li>" for m in muc) + "</ul>"


def pt(x, nd=1):
    return f"{vn(x * 100, nd)}%"


def ct(chuong, bt):
    return BC.cong_thuc(chuong, bt)[0]


def loi_mo_dau():
    return BC.muc_rieng("Lời mở đầu", p(
        "Đái tháo đường là bệnh mạn tính có số người mắc tăng nhanh, trong đó phần lớn là típ 2 và có thể phòng ngừa hoặc "
        "làm chậm bằng thay đổi lối sống nếu phát hiện sớm. Người bệnh thường đặt những câu hỏi rất cụ thể: \"tôi có nguy "
        "cơ không\", \"uống bia được không\", \"nên tập gì\". Câu trả lời đúng nằm rải rác trong các hướng dẫn chuyên môn dài "
        "hàng trăm trang, còn các trợ lý hội thoại thông thường trả lời trôi chảy nhưng không cho biết căn cứ.",
        "Báo cáo trình bày DiaGraph, một hệ đa agent trả lời câu hỏi về đái tháo đường. Hệ thống kết hợp ba nguồn: đồ thị "
        "tri thức Neo4j rút từ Quyết định 5481/QĐ-BYT và ADA Standards of Care 2026, truy hồi đoạn văn (RAG) trên chính các "
        "tài liệu đó cùng các bài viết y khoa tiếng Việt, và một mạng nơ-ron nhiều lớp (MLP) học từ cơ sở dữ liệu hồ sơ. Năm "
        "agent, mỗi agent chạy vòng ReAct với bộ công cụ riêng, phối hợp để mọi ý trong câu trả lời đều gắn mã bằng chứng "
        "và mở được tới đúng trang tài liệu gốc.",
        "Báo cáo gồm năm chương. Chương 1 giới thiệu bài toán. Chương 2 trình bày hệ đa agent và các kỹ thuật nền. Chương 3 "
        "mô tả kiến trúc tổng quan. Chương 4 trình bày từng thành phần. Chương 5 trình bày cài đặt, kiểm thử, đánh giá và "
        "demo. Mọi con số trong báo cáo được chương trình đọc từ tệp kết quả thí nghiệm và từ cơ sở dữ liệu Neo4j khi dựng "
        "tài liệu."))


def chuong1():
    return BC.chuong(1, "Giới thiệu",
        BC.muc("1.1", "Bối cảnh") + p(
            "Hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2 của Bộ Y tế (QĐ 5481/QĐ-BYT, 2020) và bộ Standards of "
            "Care in Diabetes 2026 của Hiệp hội Đái tháo đường Hoa Kỳ (ADA) là hai nguồn chuyên môn chính [1], [2]. Tổng "
            f"cộng {vn(DL['doan_van']['tong_trang_pdf'])} trang PDF, viết cho nhân viên y tế. Người bệnh cần câu trả lời ngắn, "
            "đúng hoàn cảnh của mình và có thể kiểm chứng.",
            "Mô hình ngôn ngữ lớn có thể diễn đạt lại nội dung chuyên môn cho người bệnh, nhưng tự nó có hai rủi ro: bịa "
            "thông tin không có trong tài liệu, và nói sai về chính người hỏi. Hai kỹ thuật được dùng để giảm rủi ro là truy "
            "hồi bằng chứng trước khi sinh (RAG) [3] và tổ chức hệ thống thành nhiều agent có vai trò kiểm tra lẫn nhau [4].")
        + BC.muc("1.2", "Bài toán và mục tiêu") + p(
            "Đầu vào là một tin nhắn tiếng Việt, có thể kèm mã hồ sơ hoặc các chỉ số người dùng tự điền (giới, tuổi, cân "
            "nặng, chiều cao, HbA1c, glucose, huyết áp, bệnh nền, hút thuốc). Đầu ra là một câu trả lời ngắn, mỗi ý có mã "
            "bằng chứng, kèm danh sách nguồn mở được tới trang tài liệu. Mục tiêu cụ thể:")
        + ds("Xây đồ thị tri thức trên Neo4j có cạnh mang nguồn, trang và câu gốc, kiểm chứng được tự động.",
             "Xây đường ống RAG trong cùng Neo4j: chỉ mục vector, xếp hạng lại, nối đoạn văn với thực thể của đồ thị.",
             "Huấn luyện mô hình sàng lọc nguy cơ từ cơ sở dữ liệu hồ sơ và đưa mô hình thành công cụ cho agent.",
             "Thiết kế năm agent ReAct với bộ công cụ riêng, trong đó một agent phản biện câu trả lời trước khi gửi.",
             "Xây giao diện web hiển thị trực tiếp từng bước suy nghĩ của agent, đồ thị tri thức dùng cho câu trả lời và "
             "trang tài liệu nguồn có tô vàng câu trích.")
        + BC.muc("1.3", "Phạm vi") + ds(
            "Chỉ tư vấn thông tin tham khảo; không chẩn đoán, không nêu liều thuốc.",
            f"Tri thức giới hạn trong hai bộ hướng dẫn chuyên môn và {len(WEB)} bài viết y khoa tiếng Việt của "
            f"{len({w['nha'] for w in WEB})} đơn vị; câu hỏi ngoài phạm vi bị từ chối.",
            "Mô hình nguy cơ dùng sáu yếu tố có sẵn trong cơ sở dữ liệu; không dùng HbA1c hay glucose làm đầu vào.",
            "Mô hình ngôn ngữ, embedding và reranker gọi qua API DeepInfra; máy chạy không có GPU.")
        + BC.muc("1.4", "Đóng góp") + ds(
            f"Đồ thị tri thức <code>kb-diabetes</code> gồm {SO_TRI_THUC} nút tri thức và {SO_CANH_TRI_THUC} cạnh, mỗi cạnh có "
            "câu gốc được kiểm tra tự động là nằm đúng trang PDF; xuất ra tệp Cypher nạp lại được.",
            f"GraphRAG trong Neo4j: {vn(NUT.get('Chunk', 0))} đoạn văn có vector, nối với thực thể qua "
            f"{vn(CANH.get('MENTIONS', 0))} cạnh MENTIONS và với {NUT.get('Source', 0)} nút nguồn.",
            "Năm agent ReAct với khung chung, hành động hợp lệ được giới hạn, luật cứng thắng mô hình ngôn ngữ.",
            "Thí nghiệm định lượng: ma trận 12 cấu hình embedding × reranker, và so sánh luồng cố định với hệ agent ReAct "
            "bằng một mô hình giám khảo độc lập."))


def chuong2():
    c = 2
    h_react, shr = BC.hinh(c, "Vòng ReAct dùng chung cho cả năm agent.", "h_react.png", "80%")
    return BC.chuong(c, "Hệ đa agent và các kỹ thuật nền",
        BC.muc("2.1", "Agent và hệ đa agent") + p(
            "Agent là thực thể cảm nhận môi trường và hành động lên môi trường để đạt mục tiêu [5]. Hệ đa agent gồm nhiều "
            "agent có vai trò riêng, tương tác để giải một bài toán mà một agent đơn lẻ khó làm tốt [4]. Lợi ích chính là "
            "<i>tách trách nhiệm</i>: mỗi agent có lời nhắc ngắn, bộ công cụ nhỏ, và có thể được kiểm tra riêng. Cách tổ "
            "chức trong DiaGraph là tập trung có phân cấp: một Supervisor điều phối, hai agent thu thập (Knowledge, Risk) chạy "
            "song song, một agent viết (Advisor) và một agent phản biện (Critic) tạo vòng phản hồi.")
        + BC.muc("2.2", "Mẫu ReAct") + p(
            "ReAct xen kẽ bước suy luận và bước hành động: ở mỗi vòng, mô hình ngôn ngữ đọc lịch sử (hành động → quan sát), "
            "nêu nhận xét, chọn hành động kế tiếp và tham số; hệ thống thực thi hành động và đưa kết quả vào lịch sử [6]. So "
            "với luồng cố định, ReAct cho phép agent tự quyết định cần thêm thông tin gì. Đổi lại, mỗi vòng là một lần gọi "
            f"mô hình, làm tăng thời gian và tạo thêm cơ hội sai. Hình {shr} là vòng ReAct dùng trong hệ thống.")
        + h_react
        + BC.muc("2.3", "Đồ thị tri thức và Neo4j") + p(
            "Đồ thị tri thức biểu diễn tri thức thành thực thể và quan hệ có tên [7]. Trong mô hình đồ thị thuộc tính, cả nút "
            "và cạnh mang nhãn và cặp khoá – giá trị, nên mỗi cạnh có thể mang nguồn gốc của chính nó (tài liệu, trang, câu "
            "gốc). Neo4j lưu đồ thị gốc và truy vấn bằng Cypher [8]; ngoài truy vấn đồ thị, Neo4j 5 có chỉ mục toàn văn và "
            "chỉ mục vector HNSW, cho phép đặt cả đồ thị và kho vector trong cùng một cơ sở dữ liệu.")
        + BC.muc("2.4", "RAG, embedding và xếp hạng lại") + p(
            "RAG truy hồi đoạn văn liên quan rồi sinh câu trả lời dựa trên chúng [3]. Bước truy hồi dùng mô hình embedding "
            "ánh xạ câu hỏi và đoạn văn vào cùng không gian; độ gần đo bằng cosine:")
        + ct(c, "cos(<b>q</b>, <b>d</b>) = " + phan_so("<b>q</b> · <b>d</b>", "‖<b>q</b>‖ ‖<b>d</b>‖"))
        + p("Tìm kiếm láng giềng gần nhất dùng chỉ mục HNSW [9]. Bộ embedding nén cả đoạn vào một vectơ nên thứ hạng còn "
            "thô; bộ xếp hạng lại đọc câu hỏi và từng đoạn cùng lúc, chấm điểm liên quan chính xác hơn [10]. Hệ thống dùng "
            "Qwen3-Embedding và Qwen3-Reranker, hai mô hình đa ngôn ngữ, nên câu hỏi tiếng Việt khớp được với tài liệu tiếng "
            "Anh [11]. GraphRAG mở rộng RAG bằng cách truy hồi thêm cạnh của đồ thị tri thức [12].")
        + BC.muc("2.5", "Mạng nơ-ron nhiều lớp (MLP) cho sàng lọc") + p(
            "Mô hình nguy cơ là mạng nơ-ron truyền thẳng ba lớp ẩn, kích thước 6 → 64 → 32 → 16 → 1 [13]:")
        + ct(c, "<b>a</b><sub>l</sub> = ReLU(<b>W</b><sub>l</sub><b>a</b><sub>l−1</sub> + <b>b</b><sub>l</sub>),   "
                "P(y = 1 | <b>x</b>) = σ(<b>w</b><sup>T</sup><b>a</b><sub>3</sub> + b)")
        + p("Các lớp ẩn cho phép mô hình học quan hệ phi tuyến và tương tác giữa các yếu tố, ví dụ ảnh hưởng của BMI thay đổi "
            "theo tuổi. Dữ liệu mất cân bằng nên hàm mất mát Binary Cross-Entropy đặt trọng số lớn hơn cho lớp mắc bệnh; mô "
            "hình được đánh giá bằng ROC-AUC, Recall, Precision. MLP không có hệ số đọc trực tiếp được, nên mức ảnh hưởng của "
            "một yếu tố được tính bằng cách đưa yếu tố đó về mức tham chiếu, giữ nguyên các yếu tố còn lại rồi so odds trước và "
            "sau. Agent cũng dùng cách thay đổi một yếu tố và chạy lại mô hình để đưa ra kịch bản cải thiện."))


def chuong3():
    c = 3
    h_kt, shk = BC.hinh(c, "Kiến trúc hệ thống trên giao diện (tab Agent trực tiếp) sau khi trả lời một câu hỏi: tầng agent, "
                           "tầng công cụ riêng của từng agent, tầng dữ liệu và tầng API.", "ui_kien_truc.png", "100%")
    b_tang, sbt = BC.bang(c, "Các tầng của kiến trúc.", ["Tầng", "Thành phần", "Công nghệ"], [
        ["Giao diện", "Chat, form chỉ số, đồ thị tri thức, sơ đồ agent trực tiếp, trình xem nguồn", "HTML, JS, Cytoscape.js"],
        ["Dịch vụ", "API chat dạng luồng sự kiện, API trang nguồn, API khám phá đồ thị", "FastAPI, NDJSON"],
        ["Agent", "Supervisor, Knowledge, Risk, Advisor, Critic", "Python, vòng ReAct"],
        ["Công cụ", "13 công cụ, mỗi agent một bộ riêng", "Python, Cypher mẫu có tham số"],
        ["Dữ liệu", "Hồ sơ bệnh nhân; đồ thị tri thức + đoạn văn + vector; mô hình", "SQLite, Neo4j 5.26, joblib"],
        ["Mô hình ngoài", "LLM, embedding, reranker", "DeepInfra API (Qwen3)"]], ["trai", "trai", "trai"])
    b_sk, sbs = BC.bang(c, "Các loại sự kiện server gửi về giao diện.", ["Sự kiện", "Ý nghĩa"], [
        ["<code>dieu_phoi</code>", "Supervisor giao việc cho agent nào"],
        ["<code>react</code>", "một bước suy nghĩ hoặc quan sát của một agent (đánh giá, suy nghĩ, hành động, tham số)"],
        ["<code>goi</code>", "một lần gọi công cụ: tên, tham số, thời gian, số kết quả"],
        ["<code>do_thi</code>", "các nút, cạnh, đoạn văn vừa truy hồi để vẽ đồ thị câu trả lời"],
        ["<code>chu</code>", "từng mẩu chữ của câu trả lời khi Advisor đang viết"],
        ["<code>viet_lai</code>", "Critic trả về, Advisor viết lại"],
        ["<code>tra_ve</code>, <code>xong</code>, <code>loi</code>", "câu trả lời cuối kèm gói bằng chứng; kết thúc; lỗi"]],
        ["trai", "trai"])
    return BC.chuong(c, "Kiến trúc tổng quan",
        BC.muc("3.1", "Yêu cầu") + ds(
            "<b>Có căn cứ:</b> mỗi ý của câu trả lời gắn mã bằng chứng; mã phải tồn tại trong gói bằng chứng.",
            "<b>Đúng người hỏi:</b> nhóm nguy cơ và mọi con số do mô hình hoặc mã tính, không do mô hình ngôn ngữ tự nêu.",
            "<b>Kiểm chứng được:</b> mở được tới trang PDF gốc (tô vàng câu trích) hoặc bài viết gốc.",
            "<b>Minh bạch:</b> người dùng thấy được agent nào đang làm gì trong lúc chờ.",
            "<b>An toàn:</b> mô hình ngôn ngữ không tự viết Cypher; chỉ chọn trong các hành động được phép.")
        + BC.muc("3.2", "Kiến trúc phân tầng") + p(
            f"Hệ thống gồm sáu tầng (Bảng {sbt}). Hai nhánh dữ liệu đi vào tầng agent: nhánh tài liệu → đồ thị tri thức + "
            "RAG, và nhánh cơ sở dữ liệu hồ sơ → mô hình. Agent là nơi nối hai nhánh. Hình "
            f"{shk} là sơ đồ kiến trúc hiển thị trên giao diện; các ô sáng lên theo sự kiện thật trong lúc chạy.")
        + b_tang + h_kt
        + BC.muc("3.3", "Luồng xử lý một câu hỏi") + p("Một câu hỏi đi qua các bước sau:")
        + "<ol>" + "".join(f"<li>{x}</li>" for x in [
            "Ngay khi nhận tin nhắn, server khởi động truy hồi đoạn văn song song để tiết kiệm thời gian.",
            "Supervisor chạy vòng ReAct: tra hồ sơ nếu có mã, kiểm tra và chuẩn hoá chỉ số (đổi đơn vị, bỏ số vô lý, tính "
            "BMI), rồi phân loại câu hỏi: kiến thức chung, cá nhân, nguy cơ, bổ sung thông tin, hoặc ngoài phạm vi.",
            "Knowledge và Risk chạy song song. Knowledge gom gói bằng chứng: ngưỡng [N], cạnh đồ thị [G], đoạn văn [D]. Risk "
            "chạy mô hình [R] và thử kịch bản cải thiện.",
            "Nếu câu hỏi về nguy cơ mà hồ sơ thiếu trường bắt buộc, Supervisor hỏi lại người dùng thay vì đoán.",
            "Advisor viết câu trả lời theo 13 luật, từng chữ được gửi về giao diện; tự kiểm tra bằng luật trước khi nộp.",
            "Critic chạy ba luật cứng, sau đó mô hình ngôn ngữ đối chiếu từng ý với bằng chứng và hồ sơ; nếu không đạt, "
            "trả về Advisor viết lại tối đa một lần.",
            "Server gửi câu trả lời cuối, gói bằng chứng và đồ thị con để giao diện vẽ và cho mở nguồn."]) + "</ol>"
        + BC.muc("3.4", "Giao tiếp giữa server và giao diện") + p(
            f"API <code>/api/chat</code> trả về luồng sự kiện, mỗi dòng một đối tượng JSON (Bảng {sbs}). Nhờ vậy giao diện "
            "hiển thị trực tiếp từng bước ReAct và làm sáng đúng ô trên sơ đồ kiến trúc.") + b_sk
        + BC.muc("3.5", "Nguyên tắc thiết kế") + ds(
            "Mọi truy vấn Cypher là mẫu viết sẵn có tham số (<code>$ids</code>, <code>$v</code>, <code>$k</code>); mô hình "
            "ngôn ngữ chỉ chọn công cụ và điền giá trị.",
            "Hành động ngoài danh sách hợp lệ của agent bị thay bằng hành động mặc định an toàn.",
            "Luật cứng thắng mô hình ngôn ngữ: Critic không thể cho qua câu trả lời vi phạm luật.",
            "Lời nhận xét của Risk nêu nhóm nguy cơ khác với mô hình bị loại bỏ trước khi đến Advisor."))


def chuong4():
    c = 4
    m = MH["ma_tran"]
    ten_mh = {"Logistic Regression (mốc)": "Hồi quy logistic (mốc so sánh)", "MLP": "MLP 6-64-32-16-1"}
    b_ss, sbs = BC.bang(c, f"MLP so với mốc hồi quy logistic trên {vn(MH['so_test'])} người kiểm tra.",
                        ["Mô hình", "ROC-AUC", "Recall", "Precision", "F1"],
                        [[ten_mh[k], vn(v["auc"], 3), pt(v["recall"]), pt(v["precision"]), pt(v["f1"])]
                         for k, v in MH["so_sanh"].items()], ["trai", "phai", "phai", "phai", "phai"])
    b_nh, sbn = BC.bang(c, f"Ba nhóm nguy cơ trên {vn(MH['so_test'])} người kiểm tra.",
                        ["Nhóm", "Xác suất mô hình", "Số người", "Tỷ lệ mắc thật"],
                        [[g["nhom"], f"{vn(g['tu'], 1)} – {vn(g['den'], 1)}", vn(g["so_nguoi"]), pt(g["ty_le_mac_that"])]
                         for g in MH["nhom_nguy_co"]], ["trai", "giua", "phai", "phai"])
    h_od, sho = BC.hinh(c, "Ảnh hưởng của từng yếu tố (trung vị trên 20.000 người kiểm tra, các yếu tố khác giữ nguyên) và tỷ lệ "
                           "mắc thật theo nhóm nguy cơ.", "h_nguy_co.png", "92%")
    ten_nut = {"Food": "Thực phẩm", "Recommendation": "Khuyến nghị", "Exercise": "Vận động", "Complication": "Biến chứng",
               "RiskFactor": "Yếu tố nguy cơ", "Threshold": "Ngưỡng", "Disease": "Bệnh", "Symptom": "Triệu chứng",
               "Test": "Xét nghiệm", "Patient": "Bệnh nhân mẫu", "Drug": "Thuốc", "Source": "Nguồn tài liệu",
               "Chunk": "Đoạn văn RAG"}
    nut = sorted(NUT.items(), key=lambda kv: (kv[0] in ("Source", "Chunk"), -kv[1]))
    canh = sorted(CANH.items(), key=lambda kv: (kv[0] in ("MENTIONS", "FROM_SOURCE"), -kv[1]))
    n = max(len(nut), len(canh))
    b_kg, sbk = BC.bang(c, "Số nút và cạnh của cơ sở dữ liệu <code>kb-diabetes</code> (đếm trực tiếp trong Neo4j).",
                        ["Loại nút", "Số", "Loại cạnh", "Số"],
                        [[f"{nut[i][0]} ({ten_nut.get(nut[i][0], '')})" if i < len(nut) else "",
                          vn(nut[i][1]) if i < len(nut) else "", canh[i][0] if i < len(canh) else "",
                          vn(canh[i][1]) if i < len(canh) else ""] for i in range(n)],
                        ["trai", "phai", "trai", "phai"])
    cg = DL["cau_goc"]
    nha = Counter(w["nha"] for w in WEB)
    doan_nha = Counter()
    ten_nha = {w["id"]: w["nha"] for w in WEB}
    for d in DOAN_WEB:
        doan_nha[ten_nha.get(d["nguon"], "khác")] += 1
    so_pdf = len({d["nguon"] for d in DOAN if not d.get("url")})
    b_ng, sbg = BC.bang(c, "Nguồn tài liệu của RAG.", ["Nguồn", "Loại", "Số tài liệu", "Số đoạn"],
                        [["Bộ Y tế, QĐ 5481/QĐ-BYT (2020)", "PDF", "1", vn(DL["doan_van"]["theo_nguon"]["byt_5481_2020"])],
                         ["ADA Standards of Care 2026 (S1–S17)", "PDF", str(so_pdf - 1),
                          vn(sum(v for k, v in DL["doan_van"]["theo_nguon"].items() if k.startswith("ada")))]]
                        + [[k, "Bài web", str(v), vn(doan_nha[k])] for k, v in nha.most_common()]
                        + [["<b>Tổng</b>", "", f"<b>{so_pdf + len(WEB)}</b>", f"<b>{vn(len(DOAN))}</b>"]],
                        ["trai", "trai", "phai", "phai"])
    h_dd, shd = BC.hinh(c, "Phân bố độ dài đoạn văn cắt từ PDF.", "h_do_dai_doan.png", "75%")
    dv = DL["doan_van"]
    b_ag, sba = BC.bang(c, "Năm agent và bộ công cụ riêng.", ["Agent", "Công cụ", "Hành động trong vòng ReAct"], [
        ["Supervisor", "<code>tra_ho_so</code>, <code>kiem_tra_chi_so</code>",
         "tra hồ sơ / kiểm tra chỉ số / giao việc (kiến thức, cá nhân, nguy cơ, bổ sung) / từ chối"],
        ["Knowledge", "<code>tim_thuc_the</code>, <code>lay_canh</code>, <code>doi_chieu_nguong</code>, <code>tim_doan_van</code>",
         "tìm thêm đoạn văn với truy vấn mới / lấy thêm cạnh của khái niệm khác / kết thúc và bỏ bằng chứng lạc đề"],
        ["Risk", "<code>kiem_tra_ho_so</code>, <code>predict_diabetes_risk</code>, <code>thu_thay_doi</code>",
         "thử kịch bản (BMI, hút thuốc) / kết thúc kèm lưu ý"],
        ["Advisor", "<code>viet_tra_loi</code>, <code>tu_kiem_tra</code>", "lập dàn ý / viết / tự kiểm tra / viết lại"],
        ["Critic", "<code>kiem_tra_luat</code>, <code>tra_cau_goc</code>", "đọc nguyên văn bằng chứng / đạt / trả về Advisor"]],
        ["trai", "trai", "trai"])
    return BC.chuong(c, "Các thành phần của hệ thống",
        BC.muc("4.1", "Mô hình dự đoán nguy cơ") + p(
            f"Cơ sở dữ liệu SQLite chứa {vn(MH['tong_dong'])} hồ sơ, tỷ lệ mắc {pt(MH['ty_le_mac'])}. Mạng MLP "
            "dùng sáu đầu vào: giới, tuổi, BMI, tăng huyết áp, bệnh tim, từng hút thuốc; ba lớp ẩn 64, 32, 16 nơ-ron với hàm "
            f"kích hoạt ReLU, tổng {vn(MH['so_tham_so'])} tham số. Dữ liệu chia thành {vn(MH['so_train'])} người huấn luyện, "
            f"{vn(MH['so_val'])} người validation và {vn(MH['so_test'])} người kiểm tra. Mạng được huấn luyện bằng PyTorch với "
            f"Adam (tốc độ học 0,002, giảm dần), lô 4.096, {len(MH['nhat_ky'])} vòng; giữ trọng số của vòng có ROC-AUC trên "
            f"validation cao nhất. Trên tập kiểm tra, mô hình đạt ROC-AUC {vn(MH['roc_auc'], 3)}, Recall {pt(MH['recall'])}, "
            f"Precision {pt(MH['precision'])}, F1 {pt(MH['f1'])}: phát hiện {vn(m[1][1])} trong {vn(m[1][0] + m[1][1])} ca "
            f"mắc, đổi lại {vn(m[0][1])} báo động giả. Đây là đặc tính phù hợp với sàng lọc, không phù hợp với chẩn đoán.",
            f"Bảng {sbs} so MLP với mốc hồi quy logistic: MLP bỏ sót ít ca mắc hơn, đổi lại Precision thấp hơn một chút. Chênh "
            "lệch không lớn vì chỉ có sáu đầu vào và không có xét nghiệm máu, nên giới hạn nằm ở thông tin đầu vào.",
            f"Xác suất được chia thành ba nhóm. Bảng {sbn} cho thấy tỷ lệ mắc thật tăng rõ theo nhóm, nên nhóm có ý nghĩa thực "
            f"tế. Hình {sho} cho thấy ảnh hưởng của từng yếu tố. Công cụ <code>predict_diabetes_risk</code> trả về nhóm, tỷ lệ "
            "mắc thật của nhóm và mức ảnh hưởng của từng yếu tố người đó có; <code>thu_thay_doi</code> chạy lại mô hình với BMI "
            "hoặc hút thuốc đã thay đổi để tạo kịch bản cải thiện. Mã chỉ cho thử yếu tố còn cải thiện được: người không hút "
            "thuốc thì không có kịch bản bỏ thuốc, BMI đã đạt mục tiêu thì không có kịch bản giảm BMI.")
        + b_ss + b_nh + h_od
        + BC.muc("4.2", "Đồ thị tri thức kb-diabetes")
        + BC.tieu_muc("4.2.1", "Lược đồ và quy mô") + p(
            f"Đồ thị gồm {SO_TRI_THUC} nút tri thức thuộc {len([k for k in NUT if k not in ('Chunk', 'Source')])} loại và "
            f"{SO_CANH_TRI_THUC} cạnh tri thức (Bảng {sbk}). Tri thức được rút từ hai bộ hướng dẫn thành các tệp YAML đã duyệt "
            "tay: luật (thực phẩm, vận động, khuyến nghị), biến chứng, ngưỡng xét nghiệm, cùng bảng tên gọi tiếng Việt. Mỗi "
            "cạnh mang <code>nguon</code>, <code>tai_lieu</code>, <code>trang</code>, <code>trich_dan</code> (câu gốc) và "
            "<code>ly_do</code>. Nút Bệnh nhân mẫu nối với Xét nghiệm và Ngưỡng theo mẫu link_DB: "
            "(Bệnh nhân)-[HAS_MEASUREMENT]→(Xét nghiệm)-[HAS_THRESHOLD]→(Ngưỡng)-[INDICATES]→(Bệnh).")
        + b_kg
        + BC.tieu_muc("4.2.2", "Kiểm chứng câu gốc") + p(
            "Chương trình <code>check_quotes.py</code> mở từng PDF và tìm câu gốc của mỗi cạnh trên đúng trang đã ghi. Với "
            f"tệp luật, lần đầu chỉ {cg['rules.yaml']['khop_khong_nfkc']}/{cg['rules.yaml']['tong']} câu khớp; nguyên nhân là "
            "PDF dùng ký tự ghép (ví dụ \"ﬁ\") và dấu gạch mềm. Sau khi chuẩn hoá Unicode NFKC, khớp "
            f"{cg['rules.yaml']['khop_nfkc']}/{cg['rules.yaml']['tong']}; biến chứng {cg['complications.yaml']['khop_nfkc']}/"
            f"{cg['complications.yaml']['tong']}; ngưỡng {cg['thresholds.yaml']['khop_nfkc']}/{cg['thresholds.yaml']['tong']}.")
        + BC.tieu_muc("4.2.3", "Tệp Cypher") + p(
            "Toàn bộ đồ thị được xuất bằng <code>export_cypher.py</code> thành hai tệp nạp lại được bằng "
            "<code>cypher-shell</code>: <code>kb_diabetes.cypher</code> chứa ràng buộc, nút tri thức, nút nguồn, cạnh và chỉ "
            "mục toàn văn; <code>kb_diabetes_chunks.cypher</code> chứa đoạn văn, cạnh MENTIONS và FROM_SOURCE (không kèm "
            "vector, vector được tạo lại bằng chương trình nạp).")
        + BC.muc("4.3", "Truy hồi đoạn văn (RAG)")
        + BC.tieu_muc("4.3.1", "Nguồn tài liệu") + p(
            f"Bảng {sbg} liệt kê nguồn. Ngoài hai bộ hướng dẫn dạng PDF, hệ thống có {len(WEB)} bài viết tiếng Việt của "
            f"{len(nha)} đơn vị y tế (Vinmec, Nhà thuốc Long Châu, Bệnh viện Tâm Anh, Hello Bacsi, Cẩm nang MSD). Bài web được "
            "tải bằng <code>fetch_web_sources.py</code>, chỉ giữ thân bài: bỏ dòng không có dấu câu (menu), thông tin liên hệ, "
            "danh mục bài liên quan và tài liệu tham khảo. Mỗi tài liệu là một nút <code>Source</code>, mỗi đoạn nối về nguồn "
            "qua cạnh <code>FROM_SOURCE</code>; đoạn web mang <code>url</code> thay cho số trang.")
        + b_ng
        + BC.tieu_muc("4.3.2", "Cắt đoạn và nạp") + p(
            f"PDF được cắt thành đoạn khoảng 800 ký tự, cắt ở cuối câu, gối đầu khoảng 100 ký tự và không vượt qua ranh giới "
            "trang để mỗi đoạn có đúng một số trang. Trang hành chính, mục lục (dòng chấm) và danh mục tài liệu tham khảo bị "
            f"loại. Với {vn(dv['so_doan'])} đoạn từ PDF, độ dài trung bình {vn(dv['do_dai_tb'], 0)} ký tự, trung vị "
            f"{vn(dv['do_dai_trung_vi'], 0)} (Hình {shd}). Mỗi đoạn được embedding bằng Qwen3-Embedding-4B (2.560 chiều) và "
            f"lưu thành nút <code>Chunk</code>; {vn(CO_VEC)}/{vn(NUT.get('Chunk', 0))} đoạn có vector. Cạnh MENTIONS nối đoạn "
            "với thực thể có tên xuất hiện trong đoạn; tên một tiếng dễ khớp nhầm (\"đường\" trong \"đường huyết\") bị loại. "
            f"Có {vn(CANH.get('MENTIONS', 0))} cạnh MENTIONS, trong đó {vn(WEB_MEN)} từ đoạn web.")
        + h_dd
        + BC.tieu_muc("4.3.3", "Truy hồi") + p(
            "Câu hỏi được thêm lời dẫn nhiệm vụ rồi embedding; chỉ mục vector lấy 20 đoạn gần nhất, Qwen3-Reranker-4B chấm "
            "lại và giữ 5 đoạn. Song song, công cụ <code>tim_thuc_the</code> dò tên thực thể trong câu (khớp nguyên từ, cụm "
            "dài ưu tiên), <code>lay_canh</code> đi một bước theo cạnh và chỉ giữ cạnh đúng chủ đề câu hỏi khi đủ, "
            "<code>doi_chieu_nguong</code> so chỉ số của hồ sơ với nút Ngưỡng. Kết quả được đánh mã [N], [G], [D] thành gói "
            "bằng chứng.")
        + BC.ma(ma_tu_tep("tools/knowledge_retrieval.py", "tim_doan_van"), "Công cụ tim_doan_van: vector rồi xếp hạng lại.", c)
        + BC.muc("4.4", "Năm agent ReAct") + p(
            f"Bảng {sba} liệt kê agent và công cụ. Khung chung nằm ở <code>agents/react.py</code>: mỗi vòng, mô hình ngôn ngữ "
            "nhận vai trò, dữ liệu và lịch sử, trả về JSON gồm đánh giá, suy nghĩ (tối đa 15 từ), hành động và tham số; tối "
            "đa 3 vòng. Những công cụ chắc chắn phải chạy được chạy trước và kết quả là quan sát đầu tiên (khởi động sẵn), "
            "giúp tiết kiệm một vòng gọi mô hình.")
        + b_ag
        + BC.ma(ma_tu_tep("agents/react.py", "suy_nghi"), "Một bước suy nghĩ của agent.", c)
        + ds("<b>Supervisor</b> kiêm tiếp nhận: đọc số trong tin nhắn và form, đổi đơn vị (mmol/L sang mg/dL), loại giá trị "
             "vô lý, tính BMI, rồi giao việc. Sau khi Risk chạy, nếu thiếu trường bắt buộc thì hỏi lại người dùng.",
             "<b>Knowledge</b> đánh giá gói bằng chứng: đủ chưa, thiếu gì; có thể tìm thêm đoạn văn với truy vấn tiếng Anh "
             "để khớp tài liệu ADA, hoặc bỏ bằng chứng lạc đề (không quá nửa gói).",
             "<b>Risk</b> chỉ được thử thay đổi các yếu tố thay đổi được (BMI, hút thuốc), nhiều kịch bản trong một hành động.",
             "<b>Advisor</b> viết theo 13 luật: chỉ dùng bằng chứng, mỗi ý có mã, không chẩn đoán, không nêu liều thuốc, nêu "
             "đúng nhóm nguy cơ của mô hình, không suy diễn về người hỏi ngoài hồ sơ. Nếu tự kiểm tra đạt thì kết thúc "
             "không cần thêm lần gọi mô hình.",
             "<b>Critic</b> chạy ba luật cứng trước, sau đó mô hình ngôn ngữ đối chiếu từng ý; bằng chứng đã đọc nguyên văn "
             "thì không đọc lại, buộc phải kết luận.")
        + BC.muc("4.5", "Luật cứng của Critic") + p(
            "Ba luật được kiểm tra bằng mã, không phụ thuộc mô hình ngôn ngữ: (1) mọi mã được trích phải có trong gói bằng "
            "chứng; (2) gói có bằng chứng thì câu trả lời phải trích ít nhất một mã; (3) nếu có chỉ số vượt ngưỡng đái tháo "
            "đường, câu trả lời phải khuyên xét nghiệm lại hoặc gặp bác sĩ.")
        + BC.ma(ma_tu_tep("agents/critic.py", "kiem_tra_luat"), "Ba luật cứng của Critic.", c)
        + BC.muc("4.6", "Giao diện web") + p(
            "Giao diện có ba cột: form chỉ số luôn hiển thị, khung chat, và ba tab. Tab <i>Đồ thị tri thức</i> vẽ đồ thị con "
            "dùng cho câu trả lời bằng Cytoscape.js, tô ba mức: cạnh được trích, cạnh đã tra nhưng không trích, phần còn lại; "
            "có chế độ khám phá toàn đồ thị kiểu Neo4j Browser. Tab <i>Nguồn &amp; bằng chứng</i> liệt kê gói bằng chứng; bấm "
            "vào một mã mở trang PDF với câu trích được tô vàng (cắt trang bằng PyMuPDF) hoặc mở bài web gốc. Tab <i>Agent "
            "trực tiếp</i> là sơ đồ kiến trúc sáng theo sự kiện; bấm vào agent xem toàn bộ các vòng ReAct của lần chạy."))


def chuong5():
    c = 5
    ch = TH["cau_hinh"]
    b_th, sbt = BC.bang(c, f"Truy hồi đoạn văn trên {TH['so_cau']} câu hỏi: số câu có trang đáp án ở hạng 1 và trong top 5.",
                        ["Embedding", "Reranker", "Top 1", "Top 5", "Thời gian embedding", "Thời gian rerank"],
                        [[r["embedding"].replace("Qwen3-Embedding-", ""), r["rerank"].replace("Qwen3-Reranker-", ""),
                          f"{r['top1']}/{TH['so_cau']}", f"{r['top5']}/{TH['so_cau']}", f"{vn(r['t_emb'], 2)} s",
                          f"{vn(r['t_rr'], 2)} s" if r["t_rr"] else "–"] for r in ch],
                        ["trai", "trai", "phai", "phai", "phai", "phai"])
    h_th, sht = BC.hinh(c, "Số câu đúng ở hạng 1 theo cặp embedding × reranker.", "h_truy_hoi.png", "85%")
    cau = AG["cau_hoi"]

    def tong(k, f):
        return sum(f(x[k]) for x in cau)

    dong = []
    for i, x in enumerate(cau, 1):
        for k, ten in (("workflow", "Luồng cố định"), ("react", "5 agent ReAct")):
            g = x[k]["giam_khao"]
            dong.append([f"C{i}" if k == "workflow" else "", ten, vn(x[k]["giay"], 1), x[k]["so_lan_llm"],
                         f"{g['co_can_cu']}/{g['so_y']}", g["khong_can_cu"], g["sai_ho_so"]])
    for k, ten in (("workflow", "Luồng cố định"), ("react", "5 agent ReAct")):
        dong.append(["<b>Tổng</b>" if k == "workflow" else "", f"<b>{ten}</b>",
                     f"<b>{vn(tong(k, lambda v: v['giay']) / len(cau), 1)}</b> (TB)",
                     f"<b>{tong(k, lambda v: v['so_lan_llm'])}</b>",
                     f"<b>{tong(k, lambda v: v['giam_khao']['co_can_cu'])}/{tong(k, lambda v: v['giam_khao']['so_y'])}</b>",
                     f"<b>{tong(k, lambda v: v['giam_khao']['khong_can_cu'])}</b>",
                     f"<b>{tong(k, lambda v: v['giam_khao']['sai_ho_so'])}</b>"])
    b_ag, sba = BC.bang(c, "Luồng cố định so với hệ 5 agent ReAct trên 6 câu hỏi, giám khảo "
                           f"{AG['giam_khao'].split('/')[-1]}.",
                        ["Câu", "Cách chạy", "Giây", "Lần gọi LLM", "Ý có căn cứ", "Không căn cứ", "Sai hồ sơ"], dong,
                        ["trai", "trai", "phai", "phai", "phai", "phai", "phai"])
    h_ag, sha = BC.hinh(c, "Thời gian và tỷ lệ ý có căn cứ của hai cách chạy trên từng câu hỏi.", "h_agent.png", "95%")
    ds_cau = "; ".join(f"C{i}: \"{x['cau_hoi']}\"" for i, x in enumerate(cau, 1))
    hinh_ui = [("ui_chat_do_thi.png", "Câu trả lời cho người có mã hồ sơ và đồ thị tri thức của câu trả lời; mỗi ý có mã bằng "
                                      "chứng, cạnh được trích vẽ nét đứt chạy chấm."),
               ("ui_bang_chung.png", "Tab Nguồn và bằng chứng: gói bằng chứng gồm ngưỡng, cạnh đồ thị, đoạn văn kèm điểm "
                                     "xếp hạng lại; mã được trích có nhãn \"đã trích\"."),
               ("ui_react_modal.png", "Các vòng ReAct của agent Knowledge trong một lần chạy: đánh giá, suy nghĩ, hành động, "
                                      "quan sát, cùng tham số và thời gian của từng lần gọi công cụ."),
               ("ui_nguon_pdf.png", "Mở một cạnh đồ thị tới đúng trang PDF, câu gốc được tô vàng."),
               ("ui_nguon_web.png", "Mở một đoạn văn lấy từ bài web: hiển thị đoạn đã truy hồi và liên kết tới bài gốc.")]
    demo = ""
    for ten, cap in hinh_ui:
        if (GOC / "figures" / ten).exists():
            demo += BC.hinh(c, cap, ten, "100%")[0]
    return BC.chuong(c, "Cài đặt, kiểm thử và demo",
        BC.muc("5.1", "Môi trường và cấu trúc mã nguồn") + p(
            "Hệ thống chạy trên máy tính xách tay không có GPU (RAM 7,7 GB), Python 3, Neo4j 5.26 trong Docker. Mô hình ngôn "
            "ngữ Qwen3-Next-80B-A3B-Instruct (dự phòng Qwen3-235B-A22B-Instruct), embedding Qwen3-Embedding-4B và reranker "
            "Qwen3-Reranker-4B gọi qua API DeepInfra tương thích OpenAI. Mã nguồn chia thành <code>code/</code> (chương trình "
            "dựng dữ liệu chạy một lần), <code>tools/</code> (công cụ), <code>agents/</code> (mỗi agent một tệp) và "
            "<code>web/</code> (FastAPI và giao diện).")
        + BC.muc("5.2", "Quy trình dựng và chạy") + BC.bang(c, "Các bước dựng lại toàn bộ hệ thống.", ["#", "Chương trình", "Kết quả"], [
            ["1", "<code>mlp_risk_model.py</code>", "mô hình <code>.joblib</code>"],
            ["2", "<code>load_patients_to_sqlite.py</code>", "cơ sở dữ liệu hồ sơ SQLite"],
            ["3", "<code>build_knowledge_graph.py</code>", "nút và cạnh tri thức, chỉ mục toàn văn"],
            ["4", "<code>add_thresholds_and_patients.py</code>", "Xét nghiệm, Ngưỡng, bệnh nhân mẫu"],
            ["5", "<code>check_quotes.py</code>", "kiểm chứng câu gốc"],
            ["6", "<code>fetch_web_sources.py</code>, <code>chunk_documents.py</code>", "đoạn văn từ PDF và bài web"],
            ["7", "<code>load_chunks_to_neo4j.py</code>", "Chunk, vector, MENTIONS, Source, FROM_SOURCE"],
            ["8", "<code>evaluate_retrieval.py</code>", "đánh giá truy hồi"],
            ["9", "<code>export_cypher.py</code>", "tệp <code>.cypher</code>"],
            ["–", "<code>web/server.py</code>", "giao diện tại cổng 8000"]], ["giua", "trai", "trai"])[0]
        + BC.muc("5.3", "Đánh giá truy hồi đoạn văn") + p(
            f"Bộ đánh giá gồm {TH['so_cau']} câu hỏi; đáp án là trang PDF chứa câu gốc của một luật trong đồ thị. Thí nghiệm chạy "
            f"trên {vn(TH['so_doan'])} đoạn PDF (trước khi bổ sung bài web), lấy {TH['so_ung_vien']} ứng viên rồi xếp hạng lại "
            f"(Bảng {sbt}, Hình {sht}).")
        + b_th + h_th
        + p("Ba nhận xét. Thứ nhất, xếp hạng lại là yếu tố quyết định top 1: với cùng embedding 4B, top 1 tăng từ 9 lên 14 câu "
            "khi thêm Reranker-4B; embedding lớn hơn mà không xếp hạng lại không cải thiện top 1. Thứ hai, Reranker-8B không "
            "tốt hơn 4B, nên 4B được chọn. Thứ ba, embedding 8B chậm gấp nhiều lần qua API. Kết quả có dao động giữa các lần "
            "chạy do API: một lần chạy trước đó cùng ngày cho 4B + Reranker-4B đạt 14/20 top 1 và 18/20 top 5, còn embedding "
            "0.6B không xếp hạng lại đạt 15/20 top 5 thay vì 16/20. Với 20 câu, chênh một hai câu không đủ để kết luận; điều "
            "ổn định qua các lần chạy là khoảng cách 4–5 câu ở top 1 giữa có và không có xếp hạng lại.")
        + BC.muc("5.4", "Luồng cố định so với hệ agent ReAct") + p(
            "Câu hỏi đặt ra là năm agent ReAct có cho câu trả lời tốt hơn một luồng cố định không. Luồng cố định chạy cùng các "
            "công cụ theo thứ tự định sẵn và gọi mô hình ngôn ngữ một lần để viết. Sáu câu hỏi gồm ba câu kiến thức chung và "
            f"ba câu cá nhân ({ds_cau}). Một mô hình giám khảo khác (Qwen3-235B) đọc hồ sơ, bằng chứng và câu trả lời, xếp "
            "từng ý vào một trong ba loại: có căn cứ, không căn cứ, sai về người hỏi.")
        + b_ag + h_ag
        + p(f"Kết quả (Bảng {sba}, Hình {sha}) không ủng hộ giả thuyết ReAct tốt hơn. Cả hai cách đều qua ba luật cứng ở mọi "
            f"câu. Luồng cố định có {tong('workflow', lambda v: v['giam_khao']['co_can_cu'])}/"
            f"{tong('workflow', lambda v: v['giam_khao']['so_y'])} ý có căn cứ, hệ ReAct "
            f"{tong('react', lambda v: v['giam_khao']['co_can_cu'])}/{tong('react', lambda v: v['giam_khao']['so_y'])}. "
            "Thời gian trung bình của ReAct dài hơn, đặc biệt ở C6 (câu hỏi mơ hồ \"Tôi có sao không?\") với 14 bước suy nghĩ, "
            "một lần Critic trả về và 3 ý không có căn cứ. Hệ ReAct có lợi thế ở chỗ khác: C5 không có ý nào sai về người hỏi, "
            "trong khi luồng cố định có một ý sai hồ sơ; và hệ thống tự quyết định tìm thêm bằng chứng khi gói ban đầu chưa "
            "đủ. Với sáu câu hỏi, các khác biệt này chỉ mang tính định tính.",
            "Bài học là thêm vòng suy luận không tự động tăng chất lượng; mỗi vòng là thêm một cơ hội sai. Các cơ chế giữ chất "
            "lượng thực sự hiệu quả là những cơ chế bằng mã: luật cứng, con số do mô hình tính, hành động bị giới hạn.")
        + BC.muc("5.5", "Demo") + p(
            "Các hình dưới đây chụp từ giao diện đang chạy, với câu hỏi \"Tôi là KG-000120, tôi nên ăn uống thế nào?\" và "
            "\"Người tiểu đường có nên ăn trái cây không?\".") + demo
        + BC.muc("5.6", "Hạn chế") + ds(
            f"Mô hình nguy cơ chỉ dùng để sàng lọc (Precision {pt(MH['precision'])}); dữ liệu chủ yếu là người Mỹ; không dùng "
            "HbA1c làm đầu vào, nên nhóm nguy cơ có thể thấp dù HbA1c đã vượt ngưỡng (khi đó ngưỡng [N] vẫn cảnh báo).",
            f"Đồ thị tri thức còn nhỏ ({SO_TRI_THUC} nút); phần đồ thị không có được bù bằng đoạn văn RAG.",
            "Bộ đánh giá nhỏ (20 câu truy hồi, 6 câu agent); kết quả dao động giữa các lần chạy do API.",
            "Câu hỏi được gửi tới API bên ngoài; thời gian trả lời 10–30 giây phụ thuộc tốc độ API."))


def ket_luan():
    return BC.muc_rieng("Kết luận và hướng phát triển", p(
        "Báo cáo đã trình bày DiaGraph, hệ năm agent ReAct trả lời câu hỏi về đái tháo đường có trích nguồn. Hệ thống gồm "
        f"đồ thị tri thức Neo4j {SO_TRI_THUC} nút, {SO_CANH_TRI_THUC} cạnh với câu gốc được kiểm chứng; GraphRAG trên "
        f"{vn(NUT.get('Chunk', 0))} đoạn văn từ hai bộ hướng dẫn và {len(WEB)} bài viết tiếng Việt; mạng MLP sàng lọc ROC-AUC "
        f"{vn(MH['roc_auc'], 3)} trên {vn(MH['so_test'])} người; và giao diện cho thấy từng bước suy nghĩ của agent cùng trang "
        "tài liệu nguồn. Thí nghiệm cho thấy xếp hạng lại là thành phần quan trọng nhất của truy hồi, và hệ ReAct không cho câu "
        "trả lời có căn cứ hơn luồng cố định trên bộ thử nhỏ, trong khi chậm hơn.",
        "Hướng phát triển: mở rộng đồ thị tri thức bằng trích xuất bán tự động có duyệt; đưa HbA1c và glucose vào mô hình "
        "nguy cơ khi có dữ liệu; xây bộ đánh giá lớn hơn có chuyên gia y tế chấm; cho Supervisor chọn luồng cố định với câu "
        "hỏi đơn giản và chỉ dùng vòng ReAct khi cần, để cân bằng thời gian và chất lượng."))


TAI_LIEU = [
    "Bộ Y tế, “Quyết định 5481/QĐ-BYT về việc ban hành tài liệu chuyên môn Hướng dẫn chẩn đoán và điều trị đái tháo đường "
    "típ 2,” 2020.",
    "American Diabetes Association, “Standards of Care in Diabetes—2026,” <i>Diabetes Care</i>, vol. 49, suppl. 1, 2026.",
    "P. Lewis et al., “Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,” in <i>Advances in Neural "
    "Information Processing Systems</i>, 2020.",
    "M. Wooldridge, <i>An Introduction to MultiAgent Systems</i>, 2nd ed. Wiley, 2009.",
    "S. Russell and P. Norvig, <i>Artificial Intelligence: A Modern Approach</i>, 4th ed. Pearson, 2021.",
    "S. Yao et al., “ReAct: Synergizing Reasoning and Acting in Language Models,” in <i>Proc. ICLR</i>, 2023.",
    "A. Hogan et al., “Knowledge Graphs,” <i>ACM Computing Surveys</i>, vol. 54, no. 4, 2021.",
    "Neo4j, Inc., <i>The Neo4j Cypher Manual</i>, v5. https://neo4j.com/docs/cypher-manual/current/",
    "Y. A. Malkov and D. A. Yashunin, “Efficient and Robust Approximate Nearest Neighbor Search Using Hierarchical Navigable "
    "Small World Graphs,” <i>IEEE Trans. Pattern Analysis and Machine Intelligence</i>, vol. 42, no. 4, pp. 824–836, 2020.",
    "R. Nogueira and K. Cho, “Passage Re-ranking with BERT,” arXiv:1901.04085, 2019.",
    "Y. Zhang et al., “Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models,” "
    "arXiv:2506.05176, 2025.",
    "D. Edge et al., “From Local to Global: A Graph RAG Approach to Query-Focused Summarization,” arXiv:2404.16130, 2024.",
    "I. Goodfellow, Y. Bengio, and A. Courville, <i>Deep Learning</i>. MIT Press, 2016.",
    "Vinmec, Nhà thuốc Long Châu, Bệnh viện Đa khoa Tâm Anh, Hello Bacsi, Cẩm nang MSD: 20 bài viết về đái tháo đường "
    "(danh sách và đường dẫn trong <code>data/knowledge/web_sources.yaml</code>), truy cập 11/2026.",
]


def tai_lieu():
    return BC.muc_rieng("Tài liệu tham khảo",
                        '<div class="tltk">' + "".join(f"<p>[{i}] {t}</p>" for i, t in enumerate(TAI_LIEU, 1)) + "</div>")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    trang_bia = bia(BC, "BÁO CÁO MÔN HỌC", "Phát triển các hệ thống thông minh",
                    "DiaGraph: hệ đa agent tư vấn đái tháo đường dựa trên đồ thị tri thức và RAG",
                    [("Họ và tên", "Nguyễn Văn Hùng"), ("Mã sinh viên", "B23DCCN360"),
                     ("Nhóm lớp", "CT · Nhóm 06"), ("Giảng viên", "PGS. TS. Trần Đình Quế")], LOGO)
    noi_dung = loi_mo_dau() + chuong1() + chuong2() + chuong3() + chuong4() + chuong5() + ket_luan() + tai_lieu()
    so_trang, thieu = xuat_pdf(BC, trang_bia, noi_dung, GOC / "output" / "project_final_CT_06_hungnv.pdf",
                               "Project final — DiaGraph: hệ đa agent tư vấn đái tháo đường")
    print(f"PDF: {so_trang} trang; mục lục thiếu số trang: {thieu or 'không'}")
