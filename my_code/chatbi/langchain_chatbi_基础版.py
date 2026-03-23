import os
from typing import List, Dict, Any
from dataclasses import dataclass

import pymysql

# ✅ LangChain 新版导入（注意这里）
from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate


# =========================================================
# 1. 初始化 LLM（Qwen 通过 OpenAI 兼容接口）
# =========================================================
llm = ChatOpenAI(
    model="qwen-plus-2025-07-28",
    openai_api_key=os.getenv("DASHSCOPE_API_KEY"),
    openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


# =========================================================
# 2. Doris 数据库配置
# =========================================================
@dataclass
class DorisConfig:
    host: str = "192.168.1.221"
    port: int = 9030
    user: str = "root"
    password: str = "1q!1q!"
    database: str = "test"


# =========================================================
# 3. Doris客户端（负责SQL执行 + schema获取）
# =========================================================
class DorisClient:
    def __init__(self, cfg: DorisConfig) -> None:
        self._cfg = cfg

    def _connect(self):
        """
        创建数据库连接
        """
        return pymysql.connect(
            host=self._cfg.host,
            port=self._cfg.port,
            user=self._cfg.user,
            password=self._cfg.password,
            database=self._cfg.database,
            cursorclass=pymysql.cursors.DictCursor,  # 返回 dict 格式
        )

    def query(self, sql: str) -> List[Dict[str, Any]]:
        """
        执行 SQL 并返回结果
        """
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()
        finally:
            conn.close()

        return list(rows)

    def load_schema_text(self) -> str:
        """
        从 information_schema 读取所有表结构
        👉 这是你当前“伪RAG”的核心
        """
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

        # 👉 整理为：表 xxx(col1, col2...)
        tables = {}
        for row in rows:
            table = row["TABLE_NAME"]
            col = row["COLUMN_NAME"]
            dtype = row.get("DATA_TYPE", "")
            tables.setdefault(table, []).append(f"{col} {dtype}")

        parts = []
        for table, cols in tables.items():
            parts.append(f"表 {table}({', '.join(cols)})")

        return "\n".join(parts)


# =========================================================
# 4. Prompt 模板（SQL生成）
# =========================================================
sql_prompt = PromptTemplate.from_template("""
你是一个数据分析专家，请根据用户问题生成 Doris SQL。

【数据库结构】
{schema}

【要求】
1. 只返回SQL，不要解释
2. 字段必须来自schema
3. 按天统计使用 DATE(时间字段)
4. 必须使用合理的字段别名
5. 禁止使用不存在的表

【输出格式（必须遵守）】
只返回 SQL 或 ERROR
不要解释
不要加注释
不要加 ```sql

【用户问题】
{question}
""")


# =========================================================
# 5. 构建 Chain（新版 LangChain 核心）
# =========================================================
# 👉 LCEL写法（替代 LLMChain）
sql_chain = sql_prompt | llm


# =========================================================
# 6. ChatBI 主流程（最小闭环）
# =========================================================
class ChatBI:
    def __init__(self):
        self.doris = DorisClient(DorisConfig())

    def run(self, query: str) -> Dict[str, Any]:
        """
        核心流程：
        用户输入 → schema → LLM生成SQL → 执行 → 返回
        """

        print("👉 用户问题:", query)

        # ======================
        # Step 1：获取 schema（RAG）
        # ======================
        schema = self.doris.load_schema_text()

        # ======================
        # Step 2：生成 SQL（LLM）
        # ======================
        result = sql_chain.invoke({
            "schema": schema,
            "question": query
        })

        # 👉 LangChain 返回的是 AIMessage 对象
        sql = result.content.strip()

        print("👉 生成SQL:\n", sql)

        # ======================
        # Step 3：执行 SQL
        # ======================
        try:
            data = self.doris.query(sql)
        except Exception as e:
            print("❌ SQL执行失败")
            return {
                "error": str(e),
                "sql": sql
            }

        # ======================
        # Step 4：返回结果
        # ======================
        return {
            "sql": sql,
            "data": data
        }


# =========================================================
# 7. 程序入口（测试）
# =========================================================
if __name__ == "__main__":
    chatbi = ChatBI()

    query = "硫化验证信息表中每天成型条码的数量是多少，按照硫化时间区分"

    res = chatbi.run(query)

    print("\n👉 最终结果：")
    print(res)