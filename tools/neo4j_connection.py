"""Kết nối tới Neo4j (database kb-diabetes). Thông tin đăng nhập đọc từ tệp .env."""
import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

# Đọc .env ở thư mục project
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DATABASE = os.getenv("NEO4J_DATABASE")
driver = GraphDatabase.driver(os.getenv("NEO4J_URI"),
                              auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")))


def chay_cypher(cau_lenh, **tham_so):
    """Chạy một câu Cypher, trả về danh sách kết quả (mỗi dòng là một dict)."""
    ket_qua, _, _ = driver.execute_query(cau_lenh, tham_so, database_=DATABASE)
    return [dong.data() for dong in ket_qua]
