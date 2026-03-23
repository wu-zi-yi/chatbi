import os
from typing import List, Dict, Any
from dataclasses import dataclass
import pymysql

from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate


# =========================================================
# 1. 初始化 LLM（Qwen）
# =========================================================
llm = ChatOpenAI(
    model="qwen-plus",
    openai_api_key=os.getenv("DASHSCOPE_API_KEY"),
    openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


# =========================================================
# 2. Doris 配置
# =========================================================
@dataclass
class DorisConfig:
    host: str = "192.168.1.221"
    port: int = 9030
    user: str = "root"
    password: str = "1q!1q!"
    database: str = "test"


# =========================================================
# 3. Doris 客户端
# =========================================================
class DorisClient:
    def __init__(self, cfg: DorisConfig):
        self.cfg = cfg

    def _connect(self):
        return pymysql.connect(
            host=self.cfg.host,
            port=self.cfg.port,
            user=self.cfg.user,
            password=self.cfg.password,
            database=self.cfg.database,
            cursorclass=pymysql.cursors.DictCursor,
        )

    def query(self, sql: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                data = cursor.fetchall()
        finally:
            conn.close()
        return list(data)

    def load_schema_text(self) -> str:
        """
        获取数据库 schema（用于喂给 LLM）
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
                cursor.execute(sql, (self.cfg.database,))
                rows = cursor.fetchall()
        finally:
            conn.close()

        tables = {}
        for row in rows:
            table = row["TABLE_NAME"]
            col = row["COLUMN_NAME"]
            dtype = row.get("DATA_TYPE", "")
            tables.setdefault(table, []).append(f"{col} {dtype}")

        result = []
        for table, cols in tables.items():
            result.append(f"表 {table}({', '.join(cols)})")

        return "\n".join(result)


# =========================================================
# 4. SQL生成 Prompt
# =========================================================
sql_prompt = PromptTemplate.from_template("""
你是一个数据分析专家，请生成 Doris SQL。

【数据库结构】
{schema}

【要求】
1. 只返回SQL，不要解释
2. 字段必须存在
3. 按天统计使用 DATE()
4. 合理命名别名

【问题】
{question}
""")


# =========================================================
# 5. 结果美化 Prompt（关键）
# =========================================================
result_prompt = PromptTemplate.from_template("""
你是数据分析师，请把数据整理成易读格式。

【问题】
{question}

【SQL】
{sql}

【数据】
{data}

要求：
1. 用表格展示（不要JSON）
2. 中文说明
3. 清晰易读
""")


# =========================================================
# 6. Chain（LCEL）
# =========================================================
sql_chain = sql_prompt | llm
result_chain = result_prompt | llm


# =========================================================
# 7. ChatBI 主逻辑
# =========================================================
class ChatBI:

    def __init__(self):
        self.doris = DorisClient(DorisConfig())

    def run(self, query: str) -> str:

        print("👉 用户问题:", query)

        # Step1: schema
        schema = self.doris.load_schema_text()

        # Step2: 生成 SQL
        sql_res = sql_chain.invoke({
            "schema": schema,
            "question": query
        })

        sql = sql_res.content.strip()
        print("\n👉 生成SQL:\n", sql)

        # Step3: 执行 SQL
        try:
            data = self.doris.query(sql)
        except Exception as e:
            return f"❌ SQL执行失败: {str(e)}\nSQL: {sql}"

        # ⚠️ 防止数据过大
        data = data[:50]

        # Step4: LLM 美化结果（核心）
        final_res = result_chain.invoke({
            "question": query,
            "sql": sql,
            "data": data
        })

        return final_res.content


# =========================================================
# 8. 启动
# =========================================================
if __name__ == "__main__":
    chatbi = ChatBI()

    query = "硫化验证信息表中每天成型条码数量"

    result = chatbi.run(query)

    print("\n📊 最终输出：\n")
    print(result)