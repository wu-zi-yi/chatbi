"""
ChatBI 对话版（LangChain 结构）

分层：
- LLM：langchain_openai.ChatOpenAI（DashScope OpenAI 兼容接口）
- Chain：ChatPromptTemplate | llm | StrOutputParser（+ clean_sql）
- 数据：DorisClient（PyMySQL + information_schema 拉 schema）
- 流程：chatbi_pipeline — 拉 schema → 生成 SQL → 执行 → 返回
"""

import os
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import pymysql
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda


# =========================================================
# 1. LangChain LLM（Qwen / DashScope）
# =========================================================

DEFAULT_MODEL = os.getenv("CHATBI_MODEL", "qwen-plus")

llm = ChatOpenAI(
    model=DEFAULT_MODEL,
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    temperature=0.0,
)


# =========================================================
# 2. Doris 配置与客户端
# =========================================================


@dataclass
class DorisConfig:
    host: str = "192.168.1.221"
    port: int = 9030
    user: str = "root"
    password: str = "1q!1q!"
    database: str = "test"

    @classmethod
    def from_env(cls) -> "DorisConfig":
        return cls(
            host=os.getenv("DORIS_HOST", cls.host),
            port=int(os.getenv("DORIS_PORT", str(cls.port))),
            user=os.getenv("DORIS_USER", cls.user),
            password=os.getenv("DORIS_PASSWORD", cls.password),
            database=os.getenv("DORIS_DB", cls.database),
        )


class DorisClient:
    def __init__(self, cfg: DorisConfig) -> None:
        self._cfg = cfg

    @classmethod
    def from_env(cls) -> "DorisClient":
        return cls(DorisConfig.from_env())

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

    def load_schema_text(self) -> str:
        sql = """
        SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql, (self._cfg.database,))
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
            parts.append(f"表 {table}({', '.join(cols)})")
        return "\n".join(parts)


# =========================================================
# 3. LangChain：Text-to-SQL Chain
# =========================================================


def clean_sql(text: str) -> str:
    """去掉 LLM 可能输出的 markdown 代码块标记。"""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.replace("```sql", "").replace("```SQL", "").replace("```", "").strip()
    return t


SQL_SYSTEM = """你是一个数据分析专家与 Doris SQL 生成器。
只根据用户问题和给定的数据库结构生成可执行 SQL，不要输出解释。"""

sql_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", SQL_SYSTEM),
        (
            "human",
            """请根据用户问题生成 Doris SQL。

【数据库结构】
{schema}

【要求】
1. 只返回 SQL，不要解释
2. 字段名必须来自 schema，大小写与下划线与 schema 严格一致
3. 按天统计时使用 DATE(时间字段)
4. 聚合/分组时结果列要有别名
5. 不要 markdown，不要 ```sql 包裹，输出标准 SQL 文本

【用户问题】
{question}""",
        ),
    ]
)

# LCEL：prompt → 模型 → 解析为字符串 → 清洗
generate_sql_chain = (
    sql_prompt
    | llm
    | StrOutputParser()
    | RunnableLambda(clean_sql)
)


def generate_sql(user_query: str, schema_text: str) -> str:
    """自然语言 → SQL（LangChain chain.invoke）。"""
    return generate_sql_chain.invoke({"question": user_query, "schema": schema_text})


# =========================================================
# 4. 主流程（ChatBI）
# =========================================================


def chatbi_pipeline(user_query: str, doris: Optional[DorisClient] = None) -> Dict[str, Any]:
    """
    完整流程：用户输入 → 拉 schema → LangChain 生成 SQL → Doris 执行 → 返回。
    """
    doris = doris or DorisClient.from_env()

    print("👉 用户问题：", user_query)

    schema_text = doris.load_schema_text()
    sql = generate_sql(user_query, schema_text)
    print("👉 生成SQL：\n", sql)

    try:
        result = doris.query(sql)
    except Exception as e:
        print("❌ SQL执行失败")
        return {"error": str(e), "sql": sql}

    return {"sql": sql, "data": result}


# =========================================================
# 5. 入口
# =========================================================

if __name__ == "__main__":
    query = "硫化验证信息表中每天成型条码的数量是多少，按照硫化时间区分"

    res = chatbi_pipeline(query)

    print("\n👉 最终结果：")
    print(res)

    if res.get("data"):
        for row in sorted(res["data"], key=lambda x: list(x.values())[0]):
            values = list(row.values())
            print(f"{values[0]}\t{values[1]}")
