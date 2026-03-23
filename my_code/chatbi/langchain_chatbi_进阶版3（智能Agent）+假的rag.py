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
    model="glm-5",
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
# ⭐ 新增：简单RAG（txt版）
# =========================================================
class SimpleRAG:

    def __init__(self, path="knowledge.txt"):
        self.path = path
        self.knowledge = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return ""
        with open(self.path, "r", encoding="utf-8") as f:
            return f.read()

    def retrieve(self, query: str) -> str:
        # 简化版：直接返回全部知识
        return self.knowledge[:2000]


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
你是一个严格的 Doris SQL 生成器。

【业务知识（优先参考）】
{knowledge}

【数据库结构（必须严格使用）】
{schema}

【任务】
根据用户问题生成 SQL。

================ 强制规则（必须100%遵守） ================

【字段规则】
1. 所有字段名必须从 schema 中逐字复制（禁止改写）
2. 字段名大小写必须完全一致
3. 不允许使用 schema 中不存在的字段
4. 不允许凭空猜测字段
5. 只允许使用提供的表

【SQL规范】
1. 按天统计必须使用 DATE(字段)
2. 必须包含 GROUP BY
3. 字段必须有别名
4. 结果必须是可执行的 Doris SQL
5. 字段命名必须完全一致（包括大小写和下划线）

【输出格式（最重要）】
1. 只允许输出“纯SQL文本”
2. 禁止出现 ``` 或 ```sql
3. 禁止出现 markdown
4. 禁止任何解释说明
5. 第一行必须以 SELECT 开头
6. 最后一行必须以分号结束 ;

========================================================

【错误处理（必须遵守）】
如果无法确认字段是否存在：
只返回：
ERROR: COLUMN NOT FOUND

========================================================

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
# 7、SQL 修复 Agent
# =========================================================
sql_fix_prompt = PromptTemplate.from_template("""
你是一个 SQL 修复专家（Doris）。

【原SQL】
{sql}

【报错信息】
{error}

【数据库结构】
{schema}

请修复 SQL，要求：
1. 只返回SQL
2. 修复字段错误 / 表错误 / 语法错误
3. 保持原始业务逻辑

只返回 SQL，不要解释
""")

sql_fix_chain = sql_fix_prompt | llm

# =========================================================
# 8、 数据解读 Agent（给用户看的）
# =========================================================
summary_prompt = PromptTemplate.from_template("""
你是一个数据分析师，请根据数据生成简洁结论。

【数据】
{data}

要求：
1. 用中文描述趋势
2. 说明最大值、最小值
3. 一句话总结

不要解释过程
""")

summary_chain = summary_prompt | llm

# =========================================================
# ⭐ 新增：Supervisor 智能决策 Agent（只负责规划）
# =========================================================
supervisor_prompt = PromptTemplate.from_template("""
你是一个数据分析调度专家（Supervisor Agent）。

请根据用户问题，决定执行步骤。

可用步骤：
1. generate_sql
2. run_sql
3. fix_sql
4. summarize
5. draw_chart

请返回执行计划，例如：
{{
  "steps": ["generate_sql", "run_sql", "summarize", "draw_chart"]
}}

只返回 JSON

【用户问题】
{query}
""")

supervisor_chain = supervisor_prompt | llm

# =========================================================
# ⭐ 新增：数据格式化模块（表格展示）
# =========================================================
def format_table(data: List[Dict]) -> str:
    if not data:
        return "无数据"

    headers = list(data[0].keys())
    lines = ["\t".join(headers)]

    for row in data:
        lines.append("\t".join([str(row[h]) for h in headers]))

    return "\n".join(lines)

# =========================================================
# ⭐ 新增：SQL清洗 + 校验（放在 save_echarts_html 下方）
# =========================================================
def clean_sql(text: str) -> str:
    text = text.strip()

    if text.startswith("```"):
        text = text.replace("```sql", "").replace("```", "").strip()

    return text


def validate_sql(sql: str, schema: str) -> bool:
    import re

    sql_upper = sql.upper()
    schema_upper = schema.upper()

    match = re.search(r"SELECT\s+(.*?)\s+FROM", sql_upper, re.S)
    if not match:
        return True

    fields = match.group(1)
    field_list = [f.strip() for f in fields.split(",")]

    for f in field_list:
        f_clean = re.sub(r"\(.*?\)", "", f)
        f_clean = f_clean.split(" AS ")[0].strip()

        if f_clean and f_clean not in schema_upper:
            return False

    return True

# =========================================================
# ⭐ 新增：Echarts HTML生成
# =========================================================
def save_echarts_html(option: dict, filename="chart.html"):
    import os
    import json

    os.makedirs("Echarts/Echarts", exist_ok=True)

    html = f"""
    <html>
    <head>
        <meta charset="utf-8">
        <script src="https://cdn.jsdelivr.net/npm/echarts/dist/echarts.min.js"></script>
    </head>
    <body>
        <div id="main" style="width:1000px;height:600px;"></div>
        <script>
            var chart = echarts.init(document.getElementById('main'));
            var option = {json.dumps(option, ensure_ascii=False)};
            chart.setOption(option);
        </script>
    </body>
    </html>
    """

    path = os.path.join("Echarts/Echarts", filename)

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    return path
# =========================================================
# 7. Supervisor Agent（调度器）
# =========================================================

class SupervisorAgent:
    """
    智能调度 Agent（改进版：防重复 + 自动结束）
    """

    def __init__(self, doris: DorisClient, rag=None):
        self.doris = doris
        self.rag = rag

    def think_and_act(self, query, schema, state):
        """
        Agent思考函数（增强版：加入状态约束）
        """

        prompt = f"""
你是一个数据分析智能体，请根据当前情况决定下一步行动。

【用户问题】
{query}

【数据库结构】
{schema}

【当前状态】
SQL: {state.get("sql")}
是否已有数据: {bool(state.get("data"))}
是否已有错误: {state.get("error")}
是否已有图表: {bool(state.get("chart"))}
是否已有分析: {bool(state.get("summary"))}

【可选动作】
1. generate_sql（当没有SQL时）
2. run_sql（有SQL但没有数据时）
3. fix_sql（SQL执行报错时）
4. summarize（有数据但没有分析时）
5. draw_chart（有数据但没有图表时）
6. finish（当任务完成时）

【强规则（必须遵守）】
- 如果已经有 chart，不允许再执行 draw_chart
- 如果已经有 summary，不允许再执行 summarize
- 如果已经有 data 且 chart 和 summary 都有，必须选择 finish
- 不允许重复执行已经完成的步骤

请返回 JSON：
{{
  "thought": "你的思考",
  "action": "一个动作"
}}

⚠️ 只返回 JSON，不要解释
"""

        res = llm.invoke(prompt)

        try:
            return json.loads(res.content)
        except:
            import re
            match = re.search(r'\{.*\}', res.content, re.S)
            if match:
                return json.loads(match.group())

            return {"action": "finish", "thought": "解析失败，结束"}

    def run(self, query: str) -> Dict:

        print("🧠 [Supervisor] 智能决策中...")

        result = {
            "sql": None,
            "data": None,
            "chart": None,
            "summary": None,
            "error": None
        }

        schema = self.doris.load_schema_text()
        current_sql = None

        # ===============================
        # Agent循环执行（增强版）
        # ===============================
        fix_count = 0
        for i in range(10):

            print(f"\n🔁 第{i+1}轮")

            # ✅ 工程级强制终止（防模型犯蠢）
            if result.get("data") and result.get("chart") and result.get("summary"):
                print("🏁 已完成所有步骤，自动结束")
                break

            decision = self.think_and_act(query, schema, result)

            thought = decision.get("thought")
            action = decision.get("action")

            print(f"🧠 思考: {thought}")
            print(f"⚡ 行动: {action}")

            # ===== 1. 生成SQL =====
            if action == "generate_sql":

                if result.get("sql"):
                    print("⚠️ 已有SQL，跳过")
                    continue

                knowledge = self.rag.retrieve(query) if self.rag else ""
                print("📚 RAG知识:\n", knowledge)

                sql_res = sql_chain.invoke({
                    "schema": schema,
                    "question": query,
                    "knowledge": knowledge
                })

                current_sql = clean_sql(sql_res.content)
                print("👉 SQL生成:\n", current_sql)
                if not validate_sql(current_sql, schema):
                    print("❌ SQL字段校验失败，进入修复流程")
                    result["error"] = "字段不存在"
                    continue
                result["sql"] = current_sql

                print("👉 SQL生成:\n", current_sql)

            # ===== 2. 执行SQL =====
            elif action == "run_sql":

                if not current_sql:
                    print("❌ 没有SQL，跳过执行")
                    continue

                if result.get("data"):
                    print("⚠️ 已有数据，跳过")
                    continue

                try:
                    data = self.doris.query(current_sql)
                    result["data"] = data[:50]
                    result["error"] = None

                    print("✅ SQL执行成功")


                except Exception as e:

                    result["error"] = str(e)

                    print("❌ SQL执行失败:", str(e))

                    # ⭐ 立即修复SQL

                    fix_res = sql_fix_chain.invoke({

                        "sql": current_sql,

                        "error": str(e),

                        "schema": schema

                    })

                    current_sql = clean_sql(fix_res.content)

                    result["sql"] = current_sql

                    print("🛠️ 自动修复SQL:\n", current_sql)

                    fix_count += 1

                    if fix_count > 3:
                        print("❌ 修复超过3次，终止")

                        break

                    continue

            # ===== 3. 修复SQL =====
            elif action == "fix_sql":

                if not result.get("error"):
                    print("⚠️ 没有错误，不需要修复")
                    continue

                fix_res = sql_fix_chain.invoke({
                    "sql": current_sql,
                    "error": result.get("error"),
                    "schema": schema
                })

                current_sql = fix_res.content.strip()
                result["sql"] = current_sql

                print("🛠️ 修复后SQL:\n", current_sql)

            # ===== 4. 数据总结 =====
            elif action == "summarize":

                if not result.get("data"):
                    print("⚠️ 没有数据，无法分析")
                    continue

                if result.get("summary"):
                    print("⚠️ 已生成分析，跳过")
                    continue

                data_str = json.dumps(
                    result["data"][:20],
                    ensure_ascii=False,
                    default=str
                )

                summary_res = summary_chain.invoke({
                    "data": data_str
                })

                result["summary"] = summary_res.content

                print("📝 已生成分析")

            # ===== 5. 画图 =====
            elif action == "draw_chart":

                if not result.get("data"):
                    print("⚠️ 没有数据，无法画图")
                    continue

                if result.get("chart"):
                    print("⚠️ 已生成图表，跳过")
                    continue

                chart_res = echarts_chain.invoke({
                    "data": result["data"]
                })

                try:
                    chart = json.loads(chart_res.content)
                except:
                    chart = chart_res.content

                result["chart"] = chart

                if isinstance(chart, dict):
                    path = save_echarts_html(chart)
                    result["chart_path"] = path

                print("📊 图表生成完成")

            # ===== 6. 结束 =====
            elif action == "finish":
                print("🏁 模型判断完成")
                break

            # ===== 7. 未知动作 =====
            else:
                print("⚠️ 未知action，强制结束")
                break

        return result


# =========================================================
# 8. ChatBI 主类（Multi-Agent版）
# =========================================================
class ChatBI:

    def __init__(self):
        self.doris = DorisClient(DorisConfig())

        # ⭐ 新增
        self.rag = SimpleRAG()

        # ⭐ 传入 Supervisor
        self.supervisor = SupervisorAgent(self.doris, self.rag)

    def run(self, query: str) -> str:

        print("👉 用户问题:", query)

        result = self.supervisor.run(query)

        # 输出整理
        output = []

        if result.get("sql"):
            output.append(f"【SQL】\n{result['sql']}")

        if result.get("summary"):
            output.append(f"【分析】\n{result['summary']}")

        if result.get("data"):
            table = format_table(result["data"])
            output.append(f"【数据】\n{table}")
        if result.get("chart_path"):
            output.append(f"【图表】\n已生成：{result['chart_path']}（浏览器打开）")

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