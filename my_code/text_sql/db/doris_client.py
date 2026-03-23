import os
from dataclasses import dataclass
from typing import Any, Dict, List

import pymysql


@dataclass
class DorisConfig:
    host: str = "192.168.1.221"
    port: int = 9030
    user: str = "root"
    password: str = "1q!1q!"
    database: str = "test"


class DorisClient:
    def __init__(self, cfg: DorisConfig) -> None:
        self._cfg = cfg

    @classmethod
    def from_env(cls) -> "DorisClient":
        cfg = DorisConfig(
            host=os.getenv("DORIS_HOST", "192.168.1.221"),
            port=int(os.getenv("DORIS_PORT", "9030")),
            user=os.getenv("DORIS_USER", "root"),
            password=os.getenv("DORIS_PASSWORD", "1q!1q!"),
            database=os.getenv("DORIS_DB", "test"),
        )
        return cls(cfg)

    def _connect(self):
        return pymysql.connect(
            host=self._cfg.host,
            port=self._cfg.port,
            user=self._cfg.user,
            password=self._cfg.password,
            database=self._cfg.database,
            cursorclass=pymysql.cursors.DictCursor,
        )

    def query(self, sql: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()
        finally:
            conn.close()
        return list(rows)

    def load_schema_text(self, database: str | None = None) -> str:
        """
        从 information_schema 中读取当前库的所有表和字段信息，
        组装成适合给大模型看的简要表结构描述。
        """
        db_name = database or self._cfg.database
        sql = """
        SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql, (db_name,))
                rows = cursor.fetchall()
        finally:
            conn.close()

        tables: Dict[str, List[str]] = {}
        for row in rows:
            table = row["TABLE_NAME"]
            col = row["COLUMN_NAME"]
            dtype = row.get("DATA_TYPE") or ""
            tables.setdefault(table, []).append(f"{col} {dtype}")

        parts: List[str] = []
        for table, cols in tables.items():
            cols_str = ", ".join(cols)
            parts.append(f"表 {table}({cols_str})")

        return "\n".join(parts)

