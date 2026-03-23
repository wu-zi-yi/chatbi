from dataclasses import dataclass
from typing import Any, Dict, Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from langchain_test_sql.db.doris_client import DorisClient
from langchain_test_sql.llm.qwen_langchain import get_qwen_chat


SQL_SYSTEM = """
你是一个专业的 Doris SQL 助手。根据用户的问题和给定的表结构信息，只生成一条可以在 Doris 中执行的 SQL 语句。

要求：
1. 只输出 SQL，不要输出任何解释或多余文字。
2. SQL 末尾不要加分号。
3. 表名和字段名尽量使用反引号括起来，例如 `table_name`, `column_name`。
"""


EXPLAIN_SYSTEM = """
你是一个数据分析助手。请根据用户的问题、生成的 SQL 以及查询结果，用简洁的中文口语化方式回答用户的问题。
如果结果为空，要说明可能的原因，并给出下一步建议（例如换时间范围/检查字段/确认表是否有数据）。
回答中不要重复完整 SQL，只需给出结论和必要的说明。
"""


def _ensure_schema(schema: Optional[str], db_client: DorisClient) -> str:
    s = (schema or "").strip()
    if s:
        return s
    return db_client.load_schema_text()


def generate_sql(question: str, schema: Optional[str], db_client: DorisClient) -> str:
    schema_text = _ensure_schema(schema, db_client)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SQL_SYSTEM),
            (
                "user",
                "表结构信息：\n{schema}\n\n用户问题：{question}\n\n请直接给出对应的 Doris SQL：",
            ),
        ]
    )

    chain = prompt | get_qwen_chat() | StrOutputParser()
    sql = chain.invoke({"schema": schema_text, "question": question})
    return (sql or "").strip()


def explain_answer(question: str, sql: str, rows_preview: str) -> str:
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", EXPLAIN_SYSTEM),
            (
                "user",
                "用户问题：{question}\n\n生成的 SQL：\n{sql}\n\n查询结果：\n{rows_preview}\n\n请直接对用户回答：",
            ),
        ]
    )
    chain = prompt | get_qwen_chat() | StrOutputParser()
    answer = chain.invoke({"question": question, "sql": sql, "rows_preview": rows_preview})
    return (answer or "").strip()


@dataclass
class Text2SQLResult:
    sql: str
    rows: list
    answer: str

    def to_dict(self) -> Dict[str, Any]:
        return {"sql": self.sql, "rows": self.rows, "answer": self.answer}


def run_text2sql(question: str, schema: Optional[str], db_client: DorisClient) -> Dict[str, Any]:
    sql = generate_sql(question=question, schema=schema, db_client=db_client)
    rows = db_client.query(sql)

    # 预览前 5 行，避免上下文太大
    if rows:
        sample = rows[:5]
        rows_preview = f"部分查询结果示例（最多 5 行）：\n{sample}"
    else:
        rows_preview = "查询结果为空。"

    answer = explain_answer(question=question, sql=sql, rows_preview=rows_preview)
    return Text2SQLResult(sql=sql, rows=rows, answer=answer).to_dict()

