"""RAG, bước A2 + A3: embedding các đoạn văn rồi nạp vào Neo4j.

A2  Embedding: mỗi đoạn → vector 2560 số (Qwen3-Embedding-4B qua DeepInfra)
A3  Nút (:Chunk) + cạnh (Chunk)-[:MENTIONS]->(thực thể có tên xuất hiện trong đoạn)
A4  Vector index trên Chunk.embedding để tìm đoạn gần nghĩa

Chạy:  python code/load_chunks_to_neo4j.py   (sau code/chunk_documents.py)
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.llm_client import EMBEDDING, SO_CHIEU, tao_embedding
from tools.neo4j_connection import chay_cypher

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
LO = 64  # mỗi lần gửi 64 đoạn

cac_doan = [json.loads(dong) for dong in open(THU_MUC / "chunks.jsonl", encoding="utf-8")]

# 1. Ràng buộc id không trùng
chay_cypher("CREATE CONSTRAINT IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE")

# 2. Embedding từng lô rồi ghi nút Chunk
#    Bỏ qua đoạn đã embedding bằng đúng model này (chạy lại không tốn tiền); đổi model thì làm lại.
da_co = {d["id"] for d in chay_cypher(
    "MATCH (c:Chunk) WHERE c.embedding_model = $m RETURN c.id AS id", m=EMBEDDING)}
can_lam = [d for d in cac_doan if d["id"] not in da_co]
if can_lam:
    chay_cypher("DROP INDEX chunk_embedding IF EXISTS")  # index cũ có thể khác số chiều
for dau in range(0, len(can_lam), LO):
    lo = can_lam[dau:dau + LO]
    vectors = tao_embedding([d["noi_dung"] for d in lo])
    for d, v in zip(lo, vectors):
        d["embedding"] = v
    chay_cypher("""UNWIND $lo AS d
                   MERGE (c:Chunk {id: d.id})
                   SET c.nguon = d.nguon, c.tai_lieu = d.tai_lieu, c.trang = d.trang,
                       c.noi_dung = d.noi_dung, c.url = d.url, c.embedding = d.embedding, c.embedding_model = $m""",
                lo=lo, m=EMBEDDING)
    print(f"\rĐã embedding và nạp {min(dau + LO, len(can_lam))}/{len(can_lam)} đoạn mới", end="")
print()

# Nút Nguồn: mỗi tài liệu / bài web một nút, đoạn văn nối về nguồn của nó
chay_cypher("CREATE CONSTRAINT IF NOT EXISTS FOR (s:Source) REQUIRE s.id IS UNIQUE")
nguon = {}
for d in cac_doan:
    nguon.setdefault(d["nguon"], {"id": d["nguon"], "ten": d["tai_lieu"], "url": d.get("url"),
                                  "loai": "web" if d.get("url") else "pdf"})
chay_cypher("""UNWIND $ds AS s MERGE (n:Source {id: s.id}) SET n.ten = s.ten, n.url = s.url, n.loai = s.loai""",
            ds=list(nguon.values()))
chay_cypher("""MATCH (c:Chunk), (s:Source {id: c.nguon}) MERGE (c)-[:FROM_SOURCE]->(s)""")

# Vector index: tìm nhanh đoạn gần nghĩa (đo độ giống bằng cosine)
chay_cypher(f"""CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS FOR (c:Chunk) ON c.embedding
                OPTIONS {{indexConfig: {{`vector.dimensions`: {SO_CHIEU},
                                        `vector.similarity_function`: 'cosine'}}}}""")
chay_cypher("CALL db.awaitIndexes(300)")


# 3. Cạnh MENTIONS: đoạn nào có tên (hoặc tên khác) của thực thể thì nối tới thực thể đó
def cac_cach_goi(ten):
    """'Insulin secretagogues (sulfonylureas, meglitinides)' → Insulin secretagogues, sulfonylureas, meglitinides"""
    ket_qua = set()
    for phan in ten.split("/"):
        trong_ngoac = re.findall(r"\(([^)]*)\)", phan)
        ket_qua.add(re.sub(r"\([^)]*\)", "", phan))
        for nhom in trong_ngoac:
            ket_qua.update(nhom.split(","))
    return {re.sub(r"\s+mellitus\b", "", c, flags=re.I).strip() for c in ket_qua}


def du_ro_nghia(c):
    """Tên một tiếng dễ khớp nhầm khi dò tài liệu ("cá" trong "cá nhân", "đường" trong "đường huyết").
    Chỉ giữ: từ 2 tiếng trở lên, viết tắt in hoa / có chữ số (THA, A1C), hoặc từ tiếng Anh ≥ 4 chữ cái."""
    return (" " in c or c.isupper() or any(k.isdigit() for k in c)
            or (c.isascii() and len(c) >= 4))


thuc_the = chay_cypher("""
    MATCH (n) WHERE NOT n:Chunk AND NOT n:Patient AND NOT n:Threshold
    RETURN elementId(n) AS ma, n.ten AS ten, coalesce(n.ten_khac, []) AS ten_khac,
           CASE WHEN n:Recommendation THEN null ELSE n.ten_en END AS ten_en""")
mau_tim = []
for t in thuc_the:
    ten = set()
    for ten_goc in [t["ten"], t["ten_en"], *t["ten_khac"]]:
        if ten_goc:
            ten |= {c.lower() for c in cac_cach_goi(ten_goc) if du_ro_nghia(c)}
    if not ten:
        continue
    # (?<!\w) ... (?!\w): khớp nguyên từ ("bia" không khớp vào "Colombia")
    mau_tim.append((t["ma"], re.compile(r"(?<!\w)(" + "|".join(map(re.escape, ten)) + r")(?!\w)")))

chay_cypher("MATCH ()-[m:MENTIONS]->() DELETE m")  # xoá cạnh cũ, tạo lại theo quy tắc mới
cap = [{"doan": d["id"], "thuc_the": ma}
       for d in cac_doan for ma, mau in mau_tim if mau.search(d["noi_dung"].lower())]
for dau in range(0, len(cap), 2000):
    chay_cypher("""UNWIND $cap AS p
                   MATCH (c:Chunk {id: p.doan}), (e) WHERE elementId(e) = p.thuc_the
                   MERGE (c)-[:MENTIONS]->(e)""", cap=cap[dau:dau + 2000])

# 4. Kiểm tra
print("Số nút Chunk:", chay_cypher("MATCH (c:Chunk) RETURN count(c) AS n")[0]["n"])
print("Số cạnh MENTIONS:", chay_cypher("MATCH ()-[m:MENTIONS]->() RETURN count(m) AS n")[0]["n"])
print("Thực thể được nhắc nhiều nhất:")
for d in chay_cypher("""MATCH (c:Chunk)-[:MENTIONS]->(e) RETURN e.ten AS ten, count(c) AS so
                        ORDER BY so DESC LIMIT 8"""):
    print(f"  {d['ten']:<45} {d['so']} đoạn")
