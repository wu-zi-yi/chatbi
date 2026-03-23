import os
import json
from typing import List, Dict, Any
from dataclasses import dataclass
import pymysql

from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate


# =========================================================
# 1. 初始化 LLM（Qwen）
# =========================================================
llm = ChatOpenAI(
    model="qwen-plus-2025-07-28",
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
# 4. Instruction Agent（任务识别 Agent）
# =========================================================
instruction_prompt = PromptTemplate.from_template("""
你是任务拆解专家。

请判断用户问题需要执行哪些任务：

可选任务：
1. generate_sql（生成SQL）
2. draw_chart（生成图表）

只返回 JSON，例如：
{{"tasks": ["generate_sql", "draw_chart"]}}

【用户问题】
{question}
""")

instruction_chain = instruction_prompt | llm


# =========================================================
# 5. SQL Agent（生成SQL）
# =========================================================
sql_prompt = PromptTemplate.from_template("""
你是一个严谨的 Doris SQL 生成器。

【数据库结构（必须严格使用）】
{schema}

【任务】
根据用户问题生成 SQL。

【强制规则（必须100%遵守）】
1. 所有字段名必须从 schema 中逐字复制（禁止改写）
2. 字段名大小写必须完全一致（例如：aaa_BB 不能写成 aaaBB）
3. 不允许使用 schema 中不存在的字段
4. 不允许凭空猜测字段
5. 只允许使用提供的表

【错误处理（非常重要）】
如果你无法确认字段是否存在：
👉 只返回以下内容（不要写SQL）：
ERROR: COLUMN NOT FOUND

【SQL规范】
1. 按天统计必须使用 DATE(字段)
2. 必须包含 GROUP BY
3. 字段必须有别名
4. 结果要可执行（Doris语法）

【输出格式（必须遵守）】
只返回 SQL 或 ERROR
不要解释
不要加注释
不要加 ```sql

【用户问题】
{question}
""")

sql_chain = sql_prompt | llm


# =========================================================
# 6. Echarts Agent（生成图表配置）
# =========================================================
echarts_prompt = PromptTemplate.from_template("""
你是数据可视化专家，请根据数据生成 Echarts option JSON。

【数据】
{data}

要求：
1. 返回标准 Echarts option
2. 自动识别 x轴 和 y轴
3. 不要解释

只返回 JSON
""")

echarts_chain = echarts_prompt | llm




# =========================================================
# 7. Supervisor Agent（调度器）
# =========================================================
class SupervisorAgent:
    """
    核心调度 Agent（不调用LLM）
    负责：
    - 调用 Instruction Agent
    - 控制执行流程
    - 决定是否调用 SQL / Echarts
    """

    def __init__(self, doris: DorisClient):
        self.doris = doris

    def run(self, query: str) -> Dict:

        print("👉 [Supervisor] 开始调度")

        # Step1: 调用 Instruction Agent
        res = instruction_chain.invoke({"question": query})
        print("-------------",res)
        task_json = json.loads(res.content)

        tasks = task_json.get("tasks", [])
        print("👉 识别任务:", tasks)

        result = {
            "sql": None,
            "data": None,
            "chart": None
        }

        # Step2: SQL Agent
        if "generate_sql" in tasks:
            schema = self.doris.load_schema_text()

            sql_res = sql_chain.invoke({
                "schema": schema,
                "question": query
            })

            sql = sql_res.content.strip()
            print("👉 SQL生成:\n", sql)

            result["sql"] = sql

            # 执行SQL
            try:
                data = self.doris.query(sql)
                data = data[:50]
                result["data"] = data
            except Exception as e:
                result["error"] = str(e)
                return result

        # Step3: Echarts Agent
        if "draw_chart" in tasks and result["data"]:
            chart_res = echarts_chain.invoke({
                "data": result["data"]
            })

            try:
                chart = json.loads(chart_res.content)
            except:
                chart = chart_res.content

            result["chart"] = chart

        return result


# =========================================================
# 8. ChatBI 主类（Multi-Agent版）
# =========================================================
class ChatBI:

    def __init__(self):
        self.doris = DorisClient(DorisConfig())
        self.supervisor = SupervisorAgent(self.doris)

    def run(self, query: str) -> str:

        print("👉 用户问题:", query)

        result = self.supervisor.run(query)

        # 输出整理
        output = []

        if result.get("sql"):
            output.append(f"【SQL】\n{result['sql']}")

        if result.get("data"):
            output.append(f"【数据】\n{result['data']}")

        if result.get("chart"):
            output.append(f"【Echarts】\n{result['chart']}")

        if result.get("error"):
            output.append(f"❌ 错误: {result['error']}")

        return "\n\n".join(output)


# =========================================================
# 9. 启动
# =========================================================
if __name__ == "__main__":
    chatbi = ChatBI()

    query = "统计硫化验证信息表每天成型条码数量并画图"

    result = chatbi.run(query)

    print("\n📊 最终输出：\n")
    print(result)