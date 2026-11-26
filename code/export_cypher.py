"""Xuất đồ thị tri thức kb-diabetes trong Neo4j ra file .cypher (nạp lại được ở máy khác).

  data/knowledge/kb_diabetes.cypher         ràng buộc + nút tri thức + cạnh (có nguồn, trang, câu gốc) + fulltext index
  data/knowledge/kb_diabetes_chunks.cypher  đoạn văn (Chunk) + cạnh MENTIONS, KHÔNG kèm vector
                                            (vector tạo lại bằng code/load_chunks_to_neo4j.py)
Nạp lại:  cypher-shell -d kb-diabetes -f data/knowledge/kb_diabetes.cypher
Chạy:     python code/export_cypher.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.neo4j_connection import chay_cypher

THU_MUC = Path(__file__).resolve().parents[1] / "data" / "knowledge"
KHOA = {"Patient": "ma"}  # thuộc tính khoá của từng loại nút (mặc định là id)


def gia_tri(v):
    """Giá trị Python → chữ Cypher."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, list):
        return "[" + ", ".join(gia_tri(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


def ban_do(d):
    return "{" + ", ".join(f"`{k}`: {gia_tri(v)}" for k, v in sorted(d.items())) + "}"


def khoa_cua(loai):
    return KHOA.get(loai, "id")


def xuat_tri_thuc():
    nut = chay_cypher("MATCH (n) WHERE NOT n:Chunk RETURN labels(n)[0] AS loai, properties(n) AS tt ORDER BY loai, tt.id")
    canh = chay_cypher("""MATCH (a)-[r]->(b) WHERE NOT a:Chunk
                          RETURN labels(a)[0] AS la, properties(a) AS ta, type(r) AS kieu, properties(r) AS tr,
                                 labels(b)[0] AS lb, properties(b) AS tb ORDER BY kieu, tr.ma""")
    dong = [f"// kb-diabetes — đồ thị tri thức đái tháo đường (xuất lúc {time.strftime('%Y-%m-%d %H:%M')})",
            f"// {len(nut)} nút, {len(canh)} cạnh. Nguồn: QĐ 5481/QĐ-BYT (2020), ADA Standards of Care 2026.", "",
            "// 1. Ràng buộc: mỗi loại nút không trùng khoá"]
    for loai in sorted({n["loai"] for n in nut}):
        dong.append(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{loai}) REQUIRE n.{khoa_cua(loai)} IS UNIQUE;")
    dong += ["", "// 2. Nút"]
    for n in nut:
        k = khoa_cua(n["loai"])
        dong.append(f"MERGE (n:{n['loai']} {{{k}: {gia_tri(n['tt'][k])}}}) SET n += {ban_do(n['tt'])};")
    dong += ["", "// 3. Cạnh (mỗi cạnh tri thức mang nguồn, tài liệu, trang, câu gốc)"]
    for c in canh:
        ka, kb = khoa_cua(c["la"]), khoa_cua(c["lb"])
        khop = f"{{ma: {gia_tri(c['tr']['ma'])}}}" if "ma" in c["tr"] else ""
        dong.append(f"MATCH (a:{c['la']} {{{ka}: {gia_tri(c['ta'][ka])}}}), (b:{c['lb']} {{{kb}: {gia_tri(c['tb'][kb])}}}) "
                    f"MERGE (a)-[r:{c['kieu']} {khop}]->(b)" + (f" SET r += {ban_do(c['tr'])};" if c["tr"] else ";"))
    nhan = "|".join(sorted({n["loai"] for n in nut} - {"Patient", "Threshold"}))
    dong += ["", "// 4. Fulltext index: tìm nút theo tên và tên khác",
             f"CREATE FULLTEXT INDEX ten_nut IF NOT EXISTS FOR (n:{nhan}) ON EACH [n.ten, n.ten_khac];"]
    (THU_MUC / "kb_diabetes.cypher").write_text("\n".join(dong) + "\n", encoding="utf-8")
    return len(nut), len(canh)


def xuat_doan_van():
    doan = chay_cypher("""MATCH (c:Chunk) RETURN c.id AS id, c.nguon AS nguon, c.tai_lieu AS tai_lieu,
                          c.trang AS trang, c.url AS url, c.noi_dung AS noi_dung ORDER BY c.id""")
    nhac = chay_cypher("MATCH (c:Chunk)-[:MENTIONS|FROM_SOURCE]->(e) RETURN c.id AS c, labels(e)[0] AS le, e.id AS e, "
                       "type(r) AS kieu ORDER BY c, e".replace("-[:", "-[r:"))
    dong = [f"// kb-diabetes — đoạn văn cho RAG: {len(doan)} Chunk, {len(nhac)} cạnh MENTIONS",
            "// Không kèm vector (2.560 số mỗi đoạn); tạo lại bằng: python code/load_chunks_to_neo4j.py",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE;", ""]
    for d in doan:
        dong.append(f"MERGE (c:Chunk {{id: {gia_tri(d['id'])}}}) SET c += {ban_do({k: v for k, v in d.items() if k != 'id'})};")
    dong.append("")
    for m in nhac:
        dong.append(f"MATCH (c:Chunk {{id: {gia_tri(m['c'])}}}), (e:{m['le']} {{id: {gia_tri(m['e'])}}}) MERGE (c)-[:{m['kieu']}]->(e);")
    dong += ["", "// Vector index (cần thuộc tính embedding 2.560 chiều)",
             "CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS FOR (c:Chunk) ON c.embedding "
             "OPTIONS {indexConfig: {`vector.dimensions`: 2560, `vector.similarity_function`: 'cosine'}};"]
    (THU_MUC / "kb_diabetes_chunks.cypher").write_text("\n".join(dong) + "\n", encoding="utf-8")
    return len(doan), len(nhac)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    so_nut, so_canh = xuat_tri_thuc()
    so_doan, so_nhac = xuat_doan_van()
    print(f"kb_diabetes.cypher:        {so_nut} nút, {so_canh} cạnh")
    print(f"kb_diabetes_chunks.cypher: {so_doan} đoạn, {so_nhac} cạnh MENTIONS + FROM_SOURCE")
