# DiaGraph — Hệ đa agent tư vấn đái tháo đường (KG + RAG trên Neo4j)

Hệ thống trả lời câu hỏi về đái tháo đường bằng **5 agent ReAct** (mỗi agent tự lặp *đánh giá → suy nghĩ → hành động → quan sát*
với bộ tool riêng), dựa trên **đồ thị tri thức Neo4j `kb-diabetes`** (rút từ QĐ 5481/QĐ-BYT 2020 và ADA Standards of Care 2026),
**RAG** trên các đoạn văn của hai tài liệu đó cùng 20 bài viết y khoa tiếng Việt (Vinmec, Long Châu, Tâm Anh, Hello Bacsi, Cẩm nang MSD), và **mạng nơ-ron MLP** (Deep Learning, PyTorch) học từ 962.258 hồ sơ.
Mọi câu trả lời đều trích nguồn đến từng trang PDF hoặc bài web gốc.

```
UI        Web (chat · form chỉ số · đồ thị tri thức · sơ đồ agent live · xem nguồn PDF)
            │ câu hỏi                                                   ▲ trả lời (stream)
AGENT     Supervisor ──► ┌ Knowledge ‖ Risk ┐ ──► Advisor ──► Critic ─┘
(ReAct)                  └ chạy song song   ┘        ▲   sai → viết lại │
TOOL      tra_ho_so        tim_thuc_the · lay_canh   kiem_tra_ho_so      viet_tra_loi   kiem_tra_luat
(riêng)   kiem_tra_chi_so  doi_chieu_nguong          predict_diabetes_   tu_kiem_tra    tra_cau_goc
                           tim_doan_van (RAG)        risk · thu_thay_doi
DỮ LIỆU   SQLite           Neo4j kb-diabetes         MLP 6-64-32-16-1
          962.258 hồ sơ    ├ đồ thị tri thức         .joblib
                           └ Chunk + vector index
API       DeepInfra: LLM Qwen3-Next-80B (bước suy nghĩ của 5 agent + viết trả lời) · Embedding 4B · Reranker 4B
```

Hai nhánh đúng như đề bài: **① tài liệu → KG (Neo4j `kb-diabetes`) + RAG → chat** và **② DB → mô hình**.
Các agent là chỗ nối hai nhánh.

## Cấu trúc thư mục

```
project/
├── .env          NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE=kb-diabetes, DEEP_INFRA_KEY
├── data/
│   ├── patients.csv, patients.db            962.258 hồ sơ (SQLite, bảng patients, index trên ma_ho_so)
│   └── knowledge/
│       ├── vi_aliases.csv                   101 thực thể + tên gọi tiếng Việt
│       ├── recommendation_names.csv         tên tiếng Việt cho 33 khuyến nghị
│       ├── rules.yaml                       153 luật đã duyệt (nguồn, trang, câu gốc)
│       ├── complications.yaml               12 cạnh bệnh → biến chứng
│       ├── thresholds.yaml                  6 xét nghiệm, 9 ngưỡng chẩn đoán
│       ├── web_sources.yaml                 20 bài web (5 đơn vị) dùng cho RAG
│       ├── chunks.jsonl                     2.776 đoạn văn (2.465 từ PDF + 311 từ bài web)
│       ├── kb_diabetes.cypher               toàn bộ KG dạng Cypher (191 nút = 153 tri thức + 38 nguồn, 200 cạnh)
│       ├── kb_diabetes_chunks.cypher        2.776 Chunk + MENTIONS + FROM_SOURCE (không kèm vector)
│       └── raw/guidelines/, raw/web/        PDF Bộ Y tế 5481 + ADA 2026 (s01–s17); văn bản 20 bài web
├── models/mlp_risk.joblib
├── code/      script chạy một lần (dựng dữ liệu, KG, RAG, đánh giá)
├── tools/     công cụ cho agent gọi
├── agents/    mỗi agent một tệp
└── web/       server.py (FastAPI) + static/ (index.html, app.js)
```

## Không kèm trong repo

- `.env`: tự tạo với `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE=kb-diabetes`, `DEEP_INFRA_KEY`.
- `data/patients.db`: tạo lại từ `data/patients.csv` (có trong repo) bằng `python code/load_patients_to_sqlite.py`.

Tài liệu gốc của RAG có sẵn trong `data/knowledge/raw/`: PDF QĐ 5481/QĐ-BYT, ADA Standards of Care 2026 (s01–s17) và văn bản 20 bài web.

## Skill kèm theo: viettel-slide-layout

`.claude/skills/viettel-slide-layout/` là skill Claude Code dàn trang slide theo nhận diện Viettel Networks.
Mở project này bằng Claude Code là dùng được ngay (`/viettel-slide-layout`). Muốn dùng ở mọi project trên máy khác,
chép thư mục đó vào `~/.claude/skills/` (Windows: `C:\Users\<tên>\.claude\skills\`).

## Cách chạy

1. Mở **Docker Desktop** (container `neo4j-kb-diabetes` tự khởi động, Neo4j Browser ở http://localhost:7474).
2. Chạy web từ thư mục gốc của project:
   ```
   python web/server.py
   ```
   rồi mở http://localhost:8000.

Dựng lại toàn bộ từ đầu (chỉ cần khi mất dữ liệu), chạy theo thứ tự:

| # | Lệnh | Kết quả |
|---|---|---|
| 1 | `python code/mlp_risk_model.py` | train mô hình → `models/mlp_risk.joblib` |
| 2 | `python code/load_patients_to_sqlite.py` | `data/patients.db` |
| 3 | `python code/build_knowledge_graph.py` | nút + cạnh từ vi_aliases, recommendation_names, rules, complications; fulltext index |
| 4 | `python code/add_thresholds_and_patients.py` | nút Xét nghiệm, Ngưỡng, 4 bệnh nhân mẫu (link_DB) |
| 5 | `python code/check_quotes.py` | kiểm tra câu gốc đúng trang PDF: **177/177 khớp** |
| 6 | `python code/fetch_web_sources.py` rồi `python code/chunk_documents.py` | tải bài web; cắt PDF + web → `chunks.jsonl` (2.776 đoạn) |
| 7 | `python code/load_chunks_to_neo4j.py` | embedding → nút Chunk, cạnh MENTIONS, nút Source + FROM_SOURCE, vector index |
| 8 | `python code/evaluate_retrieval.py` | đo chất lượng tìm đoạn văn (20 câu hỏi) |
| 9 | `python code/export_cypher.py` | xuất KG ra `kb_diabetes.cypher` + `kb_diabetes_chunks.cypher` |

Nạp KG vào một Neo4j khác: `cypher-shell -d kb-diabetes -f data/knowledge/kb_diabetes.cypher`.

`code/name_recommendations.py` đã chạy một lần để LLM đặt tên tiếng Việt cho khuyến nghị (kết quả đã duyệt tay, lưu ở CSV).

## Nhánh ② — DB → mô hình

| Tệp | Việc |
|---|---|
| `code/mlp_risk_model.py` | MLP 6 → 64 → 32 → 16 → 1 (PyTorch), 6 đầu vào (giới, tuổi, BMI, tăng huyết áp, bệnh tim, từng hút thuốc), trọng số lớp cân bằng, chia 72/8/20; có so với mốc Logistic Regression |
| `tools/patient_record_lookup.py` | `get_patient_record(ma_ho_so)`: đọc một hồ sơ từ SQLite |
| `tools/diabetes_risk_predictor.py` | `predict_diabetes_risk(ho_so)`: nhóm nguy cơ + mức ảnh hưởng từng yếu tố |
| `agents/risk.py` | agent Risk: kiểm tra đủ trường, tuổi ≥ 18, rồi gọi công cụ |

Kết quả trên 192.449 người kiểm tra: **ROC-AUC 0,799 · recall 79% · precision 26%** (mốc Logistic Regression: 0,793 · 75% · 27%). Nhóm nguy cơ theo tỷ lệ mắc thật:
thấp (<0,4) 3,3% · trung bình (0,4–0,7) 16,2% · cao (≥0,7) 35,9%.

## Nhánh ① — Đồ thị tri thức `kb-diabetes`

**153 nút tri thức + 38 nút nguồn + 2.776 nút đoạn văn.**

| Loại nút | Số | | Loại cạnh | Số |
|---|---|---|---|---|
| Food (thực phẩm) | 53 | | RECOMMENDED_FOR (nên dùng) | 68 |
| Recommendation (khuyến nghị) | 33 | | LIMIT_FOR (hạn chế) | 40 |
| Exercise (vận động) | 12 | | CONTRAINDICATED_FOR | 16 |
| Complication (biến chứng) | 9 | | MAY_CAUSE (có thể gây) | 12 |
| RiskFactor (yếu tố nguy cơ) | 9 | | CAUTION_WITH · SUBSTITUTE_FOR | 9 · 9 |
| Threshold (ngưỡng) | 9 | | HAS_THRESHOLD · INDICATES | 9 · 9 |
| Disease · Symptom | 8 · 8 | | INCREASES_RISK | 8 |
| Test (xét nghiệm) | 6 | | SYMPTOM_OF · SAME_AS | 3 · 1 |
| Patient (bệnh nhân mẫu) · Drug | 4 · 2 | | HAS_MEASUREMENT · HAS_RISK_FACTOR · HAS_RISK_OF | 7 · 5 · 4 |
| **Chunk** (đoạn văn RAG) | **2.776** | | **MENTIONS** (đoạn → thực thể) | 4.784 |
| **Source** (tài liệu / bài web) | 38 | | **FROM_SOURCE** (đoạn → nguồn) | 2.776 |

- Mỗi cạnh tri thức mang `nguon`, `tai_lieu`, `trang`, `trich_dan` (câu gốc), `ly_do`; `check_quotes.py` mở từng PDF xác nhận câu gốc nằm đúng trang.
- **link_DB**: (Bệnh nhân)-[HAS_MEASUREMENT {gia_tri}]→(Xét nghiệm)-[HAS_THRESHOLD]→(Ngưỡng)-[INDICATES]→(Bệnh / Yếu tố nguy cơ).
- Chỉ mục: unique constraint theo `id` từng loại nút · fulltext `ten_nut` trên `ten`, `ten_khac` · vector `chunk_embedding` (2.560 chiều, cosine).

## RAG (GraphRAG trong Neo4j, không dùng kho vector riêng)

| Bước | Làm gì | Tệp |
|---|---|---|
| A0 Bài web | tải 20 bài, chỉ giữ thân bài (bỏ menu, liên hệ, bài liên quan) | `code/fetch_web_sources.py` |
| A1 Cắt đoạn | ~800 ký tự, cắt ở hết câu, gối đầu ~100 ký tự, không vượt trang; bỏ trang hành chính, mục lục, tài liệu tham khảo | `code/chunk_documents.py` |
| A2–A3 Embedding + nạp | Qwen3-Embedding-4B → nút Chunk + cạnh MENTIONS | `code/load_chunks_to_neo4j.py` |
| B1–B2 Trích xuất + chuẩn hoá từ khoá | dò tên / tên khác trong câu (cụm dài ưu tiên, khớp nguyên từ) | `tim_thuc_the` |
| C1 Đồ thị | đi 1 bước theo cạnh; chỉ giữ cạnh đúng chủ đề câu hỏi khi đủ | `lay_canh` |
| C2 Đoạn văn | vector lấy 20 đoạn → **Qwen3-Reranker-4B** → giữ 5 | `tim_doan_van` |
| C3 Ngưỡng | so chỉ số hồ sơ với nút Ngưỡng | `doi_chieu_nguong` |
| D Gói bằng chứng | đánh số [N] ngưỡng · [G] cạnh · [D] đoạn văn · [R] mô hình | `goi_bang_chung` |

Tất cả Cypher là **mẫu viết sẵn có tham số** (`$ids`, `$v`…); LLM không bao giờ tự viết Cypher.

**Đánh giá tìm đoạn văn** (`code/evaluate_retrieval.py`, 20 câu, đáp án = trang chứa câu gốc của luật; đo trên 2.465 đoạn PDF, trước khi thêm bài web; kết quả dao động ±1–2 câu giữa các lần chạy do API):

| Cấu hình | Đúng top 1 | Đúng top 5 | Thời gian |
|---|---|---|---|
| Embedding 0.6B, không rerank | 10/20 | 15/20 | ~0,6 s |
| Embedding 4B, không rerank | 9/20 | 18/20 | ~0,4 s |
| **Embedding 4B + Rerank 4B (đang dùng)** | **14/20** | **18/20** | ~0,9 s |
| Embedding 8B + Rerank 4B | 14/20 | 18/20 | ~5 s (8B chập chờn) |

## Agent (5 agent ReAct)

Khung chung `agents/react.py`: mỗi vòng LLM nhận *vai trò + dữ liệu + lịch sử (hành động → quan sát)*, trả JSON
`{"danh_gia", "suy_nghi", "hanh_dong", "tham_so"}`; hành động phải nằm trong danh sách hợp lệ của agent (sai thì dùng
hành động mặc định an toàn); tối đa 3 vòng. **Khởi động sẵn**: tool chắc chắn phải chạy được chạy trước, kết quả là quan sát đầu tiên.

| Agent | Tệp | Bộ tool riêng | Vòng ReAct |
|---|---|---|---|
| Supervisor (kiêm Intake) | `agents/supervisor.py` | `tra_ho_so` (SQLite), `kiem_tra_chi_so` (đọc số, đổi đơn vị, bỏ số vô lý, tính BMI) | hiểu tin nhắn → tra hồ sơ / kiểm tra chỉ số → giao việc (kiến thức / cá nhân / nguy cơ / bổ sung) hoặc từ chối; sau Risk: thiếu thông tin thì hỏi lại |
| Knowledge | `agents/knowledge.py` | `tim_thuc_the`, `lay_canh`, `doi_chieu_nguong`, `tim_doan_van` | quan sát đầu = 4 tool song song → đủ bằng chứng chưa? → tìm thêm đoạn văn (truy vấn mới) / lấy thêm cạnh / kết thúc + bỏ bằng chứng lạc đề |
| Risk | `agents/risk.py` | `kiem_tra_ho_so`, `predict_diabetes_risk`, `thu_thay_doi` | quan sát đầu = mô hình → thử kịch bản cải thiện (BMI, hút thuốc) bằng chính mô hình → kết thúc + lưu ý cho Advisor |
| Advisor | `agents/advisor.py` | `viet_tra_loi` (LLM, stream), `tu_kiem_tra` (luật) | lập dàn ý → viết → tự kiểm tra → viết lại nếu chưa đạt; Critic trả về thì chạy lại với góp ý |
| Critic | `agents/critic.py` | `kiem_tra_luat` (3 luật), `tra_cau_goc` | quan sát đầu = 3 luật → LLM đối chiếu từng ý với bằng chứng + hồ sơ → đọc nguyên văn khi nghi ngờ → đạt / trả về Advisor (tối đa 1 lần). Luật thắng LLM |

Giữ chất lượng: con số luôn do code/mô hình tính (LLM không được tự nêu nhóm nguy cơ khác mô hình); Advisor và Critic được xem
hồ sơ người hỏi để không nói sai về họ; LLM không viết Cypher, chỉ chọn tool có sẵn.

Tốc độ: RAG khởi động ngay khi có tin nhắn; Knowledge ‖ Risk chạy song song; suy nghĩ ngắn (≤ 15 từ); mỗi câu thường
**5–8 bước suy nghĩ**, xong trong **~13–30 s** tuỳ tốc độ API (giao diện hiện từng bước live trong lúc chờ).

LLM: `Qwen/Qwen3-Next-80B-A3B-Instruct` (dự phòng `Qwen/Qwen3-235B-A22B-Instruct-2507`), cấu hình ở `tools/llm_client.py`.

## Web (`web/`)

- `server.py` (FastAPI): `/api/chat` stream sự kiện từng dòng JSON (agent nào, hàm gì, tham số gì, mất bao lâu; chữ của Advisor);
  `/api/nguon/trang` cắt trang PDF và **tô vàng câu trích**; `/api/nguon/pdf/...` mở PDF gốc; `/api/kg/lan_can`, `/api/kg/tim` cho chế độ khám phá KG.
- `static/`: chat + form chỉ số (từng bước ReAct của từng agent hiện live trong khung chat); tab **Đồ thị tri thức** (Cytoscape.js, đồ thị câu trả lời mọc dần theo giai đoạn truy xuất, cạnh được trích chạy chấm;
  chế độ khám phá kiểu Neo4j Browser); tab **Nguồn & bằng chứng**; tab **Agent trực tiếp** (sơ đồ kiến trúc sáng theo sự kiện thật, nhãn LLM sáng khi agent đang suy nghĩ; bấm vào agent xem toàn bộ các vòng ReAct);
  nút **Mở rộng** toàn màn hình.

## Giới hạn

- Mô hình chỉ để **sàng lọc** (precision 27%), không chẩn đoán; dữ liệu chủ yếu là người Mỹ.
- KG còn nhỏ (153 nút); cái KG không có thì dựa vào đoạn văn RAG, và câu trả lời nói rõ khi tài liệu không đề cập.
- Câu hỏi được gửi tới API bên ngoài (DeepInfra); không lưu dữ liệu người dùng.
- Không thay thế bác sĩ: không nêu liều thuốc, chỉ số vượt ngưỡng luôn kèm lời khuyên xét nghiệm lại.
