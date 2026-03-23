from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from text_sql.db.doris_client import DorisClient


SYSTEM_PROMPT = """
你是一个专业的 Doris SQL 助手。根据用户的问题和给定的表结构信息，只生成一条可以在 Doris 中执行的 SQL 语句。

要求：
1. 只输出 SQL，不要输出任何解释或多余文字。
2. SQL 末尾不要加分号。
3. 表名和字段名尽量使用反引号括起来，例如 `table_name`, `column_name`。
4. 如果用户没给出表结构，就基于当前数据库中真实存在的表结构信息生成 SQL。
"""


def build_schema_from_db(db_client: DorisClient) -> str:
    """
    从 Doris 自动加载当前库的表结构，供大模型参考。
    """
    return db_client.load_schema_text()


def generate_sql_for_question(
    question: str,
    schema: Optional[str],
    chat_fn: Callable[[list, str], str],
    model: str = "qwen-plus",
    db_client: Optional[DorisClient] = None,
) -> str:
    final_schema = (schema or "").strip()
    if not final_schema and db_client is not None:
        final_schema = build_schema_from_db(db_client)

    prompt_user = f"表结构信息：\n{final_schema}\n\n用户问题：{question}\n\n请直接给出对应的 Doris SQL："
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt_user},
    ]
    sql = chat_fn(messages, model=model)
    return sql.strip()


@dataclass
class Text2SQLResult:
    sql: str
    rows: list

    def to_dict(self) -> Dict[str, Any]:
        return {"sql": self.sql, "rows": self.rows}


def run_text2sql(
    question: str,
    schema: Optional[str],
    chat_fn: Callable[[list, str], str],
    db_client: DorisClient,
    model: str = "qwen-plus",
) -> Dict[str, Any]:
    sql = generate_sql_for_question(
        question=question,
        schema=schema,
        chat_fn=chat_fn,
        model=model,
        db_client=db_client,
    )
    rows = db_client.query(sql)
    return Text2SQLResult(sql=sql, rows=rows).to_dict()

