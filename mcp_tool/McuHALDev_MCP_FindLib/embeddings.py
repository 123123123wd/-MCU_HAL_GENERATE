# -*- coding: utf-8 -*-
"""
本地向量化层：寄存器字典(fields.csv) → sqlite-vec 向量库。

用途：MCP1 的"语义查字典"。CSV 是精确匹配，这里是模糊检索：
  "配置推挽复用输出" → 命中 MODE[1:0]=10（复用功能推挽输出模式）

模型：BAAI/bge-small-zh-v1.5（ModelScope 本地缓存，离线 CPU 推理）
存储：<out>/vector.db (sqlite-vec)
"""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import sqlite_vec

# 本地模型目录（ModelScope 已下载，自动探测用户目录；可用 MCU_EMBED_MODEL_DIR 覆盖）
_MODEL_REL = (r"\.cache\modelscope\models"
              r"\BAAI--bge-small-zh-v1.5\snapshots\master")
import os as _os
import sys as _sys

def _find_model_dir() -> str:
    """自动探测 ModelScope 模型缓存路径（多候选，取第一个存在的）。"""
    env = _os.environ.get("MCU_EMBED_MODEL_DIR")
    if env:
        return env
    rel = (r".cache\modelscope\models"
           r"\BAAI--bge-small-zh-v1.5\snapshots\master")
    candidates = []
    for var in ("USERPROFILE", "HOME", "HOMEDRIVE"):
        base = _os.environ.get(var)
        if not base:
            continue
        if var == "HOMEDRIVE":
            base += "\\"
        candidates.append(_os.path.join(base, rel))
    # 兜底：常见用户目录
    candidates += [
        r"C:\Users\21981" + "\\" + rel,
        r"C:\Users\Administrator" + "\\" + rel,
        r"C:\Users\wxw" + "\\" + rel,
    ]
    for c in candidates:
        if _os.path.exists(c):
            return c
    return candidates[0] if candidates else ""

DEFAULT_MODEL_DIR = _find_model_dir()

# sqlite-vec 支持的维度上限检查
VEC_DIM = 512


class LocalVectorStore:
    """寄存器字段向量库（sqlite-vec）。"""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._model = None

    # ------------------------------------------------------------------
    # 初始化 / 建表
    # ------------------------------------------------------------------
    def init(self) -> None:
        self._conn = sqlite3.connect(self.db_path)
        self._conn.enable_load_extension(True)
        sqlite_vec.load(self._conn)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS fields_emb (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                register TEXT,
                field TEXT,
                bits TEXT,
                enum TEXT,
                description TEXT,
                role TEXT,
                embedding BLOB
            )
        """)
        self._conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS fields_vec USING vec0(
                id INTEGER PRIMARY KEY,
                embedding FLOAT[%d]
            )
        """ % VEC_DIM)
        self._conn.commit()

    # ------------------------------------------------------------------
    # 模型
    # ------------------------------------------------------------------
    def _get_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(DEFAULT_MODEL_DIR)
        return self._model

    @staticmethod
    def _vec_bytes(vec) -> bytes:
        import numpy as np
        return np.asarray(vec, dtype="float32").tobytes()

    # ------------------------------------------------------------------
    # 构建索引：从 fields.csv 逐行编码入库
    # ------------------------------------------------------------------
    def build_from_fields_csv(self, fields_csv: str | Path) -> dict:
        self.init()
        model = self._get_model()
        rows = []
        texts = []
        with open(fields_csv, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for r in reader:
                rows.append({
                    "register": r["register"],
                    "field": r["field"],
                    "bits": r["bits"],
                    "enum": r["enum"],
                    "description": r["description"],
                    "role": r.get("role", "config"),
                })
                # 语义文本：字段名 + 枚举含义（去重登记号）
                enum_clean = r["enum"].replace("=", "为").replace(";", "；")
                role = r.get("role", "config")
                texts.append(
                    f"{r['register']} {r['field']} [{role}] "
                    f"{r['description']} {enum_clean}"
                )

        # 清空旧数据
        self._conn.execute("DELETE FROM fields_emb")
        self._conn.execute("DELETE FROM fields_vec")
        self._conn.commit()

        # 批量编码（CPU，一次 64 条）
        import numpy as np
        batch = 64
        count = 0
        for i in range(0, len(rows), batch):
            chunk_texts = texts[i:i + batch]
            chunk_rows = rows[i:i + batch]
            vecs = model.encode(chunk_texts, normalize_embeddings=True)
            for row, vec in zip(chunk_rows, vecs):
                self._conn.execute(
                    "INSERT INTO fields_emb"
                    "(register,field,bits,enum,description,role,embedding)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (row["register"], row["field"], row["bits"],
                     row["enum"], row["description"], row["role"],
                     self._vec_bytes(vec)),
                )
                eid = self._conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                self._conn.execute(
                    "INSERT INTO fields_vec(id,embedding) VALUES (?,?)",
                    (eid, self._vec_bytes(vec)),
                )
                count += 1
        self._conn.commit()
        return {"indexed": count, "db": self.db_path, "dim": VEC_DIM}

    # ------------------------------------------------------------------
    # 语义检索：top-k
    # ------------------------------------------------------------------
    def search(self, query: str, top_k: int = 5) -> list[dict]:
        model = self._get_model()
        qvec = model.encode([query], normalize_embeddings=True)[0]
        qb = self._vec_bytes(qvec)
        rows = self._conn.execute(
            "SELECT id, distance FROM fields_vec"
            " WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
            (qb, top_k),
        ).fetchall()
        results = []
        for eid, dist in rows:
            meta = self._conn.execute(
                "SELECT register,field,bits,enum,description,role"
                " FROM fields_emb WHERE id=?", (eid,)
            ).fetchone()
            if meta:
                results.append({
                    "register": meta[0],
                    "field": meta[1],
                    "bits": meta[2],
                    "enum": meta[3],
                    "description": meta[4],
                    "role": meta[5],
                    "score": 1.0 - float(dist),
                })
        return results

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# CLI / 便捷入口
# ---------------------------------------------------------------------------

def build_vector_db(fields_csv: str | Path, db_path: str | Path) -> dict:
    """构建向量库（幂等：重复构建会清空重建）。"""
    store = LocalVectorStore(db_path)
    result = store.build_from_fields_csv(fields_csv)
    store.close()
    return result


def semantic_search(db_path: str | Path, query: str, top_k: int = 5) -> list[dict]:
    store = LocalVectorStore(db_path)
    store.init()
    results = store.search(query, top_k)
    store.close()
    return results


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="寄存器字段本地向量化")
    ap.add_argument("--build", nargs=2, metavar=("FIELDS_CSV", "DB"),
                    help="构建向量库")
    ap.add_argument("--search", nargs=2, metavar=("DB", "QUERY"),
                    help="语义检索")
    ap.add_argument("--topk", type=int, default=5)
    args = ap.parse_args()

    if args.build:
        r = build_vector_db(args.build[0], args.build[1])
        print(json.dumps(r, ensure_ascii=False))
    elif args.search:
        for hit in semantic_search(args.search[0], args.search[1], args.topk):
            print(f"[{hit['score']:.3f}] {hit['register']} {hit['field']}"
                  f" bits={hit['bits']} | {hit['enum']}")
    else:
        ap.print_help()
